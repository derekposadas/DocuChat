import json

import anthropic
import httpx

from app.asistente import Mensaje, Traductor, construir_mensajes
from tests.conftest import REGLAMENTO, crear_pdf


def eventos_sse(respuesta) -> list[tuple[str, dict]]:
    eventos = []
    for bloque in respuesta.text.strip().split("\n\n"):
        lineas = dict(linea.split(": ", 1) for linea in bloque.split("\n"))
        eventos.append((lineas["event"], json.loads(lineas["data"])))
    return eventos


def preparar(cliente):
    cliente.post("/api/documentos", files={"archivo": ("reglamento.pdf", crear_pdf(REGLAMENTO), "application/pdf")})


def test_responde_en_streaming_con_fuentes_y_citas(cliente, ia):
    preparar(cliente)
    respuesta = cliente.post("/api/preguntar", json={"pregunta": "¿Cuánto cuesta una pista?"})
    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/event-stream")
    eventos = eventos_sse(respuesta)

    tipo, fuentes = eventos[0]
    assert tipo == "fuentes"
    assert {f["pagina"] for f in fuentes} == {1, 2, 3}
    assert fuentes[0].keys() == {"documento_id", "titulo", "pagina", "texto"}
    assert [t for t, _ in eventos].count("cita") == 2
    assert eventos[-1] == ("fin", {"motivo": "end_turn", "tokens_entrada": 100, "tokens_salida": 20})
    texto = "".join(d["texto"] for t, d in eventos if t == "texto")
    assert texto.startswith("Según los documentos, ")


def test_las_preguntas_de_seguimiento_buscan_tambien_con_la_anterior(cliente, ia):
    preparar(cliente)
    cliente.post(
        "/api/preguntar",
        json={
            "pregunta": "¿Y el horario?",
            "historial": [
                {"rol": "usuario", "texto": "¿Cuánto cuesta una pista?"},
                {"rol": "asistente", "texto": "Veinte euros."},
            ],
        },
    )
    pregunta, historial, resultados = ia.llamadas[0]
    assert pregunta == "¿Y el horario?"
    assert historial == [Mensaje("usuario", "¿Cuánto cuesta una pista?"), Mensaje("asistente", "Veinte euros.")]
    assert resultados


def test_sin_documentos_de_la_sesion_solo_ve_los_ejemplos(cliente, ia):
    cliente.post("/api/preguntar", json={"pregunta": "¿Cuánto cuesta una pista?"})
    assert ia.llamadas[0][2] == []


def test_valida_la_pregunta(cliente):
    assert cliente.post("/api/preguntar", json={"pregunta": ""}).status_code == 422
    assert cliente.post("/api/preguntar", json={"pregunta": "x" * 1001}).status_code == 422


def test_limita_las_preguntas_por_visitante(cliente):
    for _ in range(3):
        assert cliente.post("/api/preguntar", json={"pregunta": "hola"}).status_code == 200
    respuesta = cliente.post("/api/preguntar", json={"pregunta": "hola"})
    assert respuesta.status_code == 429
    assert "3 preguntas de hoy" in respuesta.json()["detail"]


def test_limita_las_preguntas_totales_del_dia(cliente, db):
    from app.limites import TOTAL

    with db.conexion() as conexion:
        conexion.execute("INSERT INTO uso_diario (clave, preguntas) VALUES (%s, 5)", (TOTAL,))
    respuesta = cliente.post("/api/preguntar", json={"pregunta": "hola"})
    assert respuesta.status_code == 429
    assert "máximo de preguntas de hoy" in respuesta.json()["detail"]


def test_un_error_de_la_api_no_gasta_la_pregunta(cliente, ia, db):
    peticion = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    ia.error = anthropic.AuthenticationError(
        "clave no válida", response=httpx.Response(401, request=peticion), body=None
    )
    eventos = eventos_sse(cliente.post("/api/preguntar", json={"pregunta": "hola"}))
    assert eventos[-1] == (
        "error",
        {"mensaje": "El servidor no tiene configurada una clave válida de la API de Claude."},
    )
    with db.conexion() as conexion:
        assert {f["preguntas"] for f in conexion.execute("SELECT preguntas FROM uso_diario")} == {0}


def test_construye_la_peticion_con_bloques_search_result(db):
    from app.busqueda import Resultado

    resultados = [Resultado(1, 7, "Reglamento", 2, "Primera frase. Segunda frase.", 0.5)]
    mensajes = construir_mensajes(
        "¿Y cancelar?", [Mensaje("usuario", "Hola"), Mensaje("asistente", "¡Hola!")], resultados
    )
    assert [m["role"] for m in mensajes] == ["user", "assistant", "user"]
    bloque, pregunta = mensajes[-1]["content"]
    assert bloque == {
        "type": "search_result",
        "source": "documento:7#pagina=2",
        "title": "Reglamento (pág. 2)",
        "content": [{"type": "text", "text": "Primera frase."}, {"type": "text", "text": "Segunda frase."}],
        "citations": {"enabled": True},
    }
    assert pregunta == {"type": "text", "text": "¿Y cancelar?"}


def test_traduce_los_eventos_del_stream_y_agrupa_las_citas_al_final_del_bloque():
    from types import SimpleNamespace as N

    def delta(**kw):
        return N(type="content_block_delta", delta=N(**kw))

    cita = N(type="search_result_location", search_result_index=1, cited_text="Veinte euros.")
    traductor = Traductor()
    eventos = [
        N(type="content_block_start"),
        delta(type="thinking_delta", thinking=""),
        delta(type="text_delta", text="Cuesta "),
        delta(type="citations_delta", citation=cita),
        delta(type="citations_delta", citation=cita),
        delta(type="text_delta", text="20 €."),
        N(type="content_block_stop"),
        N(type="content_block_stop"),
    ]
    traducidos = [t for e in eventos for t in traductor.traducir(e)]
    assert [type(t).__name__ for t in traducidos] == ["Texto", "Texto", "Cita"]
    assert traducidos[2].fuente == 1
