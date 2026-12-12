import asyncio
import json

import httpx
import pytest

from app.asistente import Cita, Fin, Mensaje, Texto
from app.busqueda import Resultado
from app.gemini import ClienteGemini, ErrorGemini, ExtractorDeCitas, construir_contenido

RESULTADOS = [
    Resultado(1, 7, "Reglamento", 1, "El precio por pista es de veinte euros.", 0.5),
    Resultado(2, 7, "Reglamento", 2, "Se puede cancelar hasta 24 horas antes.", 0.4),
]


def extraer(trozos: list[str], total: int = 2) -> list:
    extractor = ExtractorDeCitas(total)
    eventos = [e for t in trozos for e in extractor.anadir(t)] + extractor.terminar()
    # Une los textos seguidos para comparar más fácilmente
    unidos: list = []
    for e in eventos:
        if isinstance(e, Texto) and unidos and isinstance(unidos[-1], Texto):
            unidos[-1] = Texto(unidos[-1].texto + e.texto)
        else:
            unidos.append(e)
    return unidos


def test_convierte_las_marcas_en_citas():
    assert extraer(["Cuesta 20 € [1]. Se cancela 24 h antes [2][1]."]) == [
        Texto("Cuesta 20 €"),
        Cita(0, ""),
        Texto(". Se cancela 24 h antes"),
        Cita(1, ""),
        Cita(0, ""),
        Texto("."),
    ]


def test_las_marcas_partidas_entre_trozos_se_reconocen():
    assert extraer(["Cuesta 20 € [", "1", "]. Fin [1, ", "2]"]) == [
        Texto("Cuesta 20 €"),
        Cita(0, ""),
        Texto(". Fin"),
        Cita(0, ""),
        Cita(1, ""),
    ]


def test_los_corchetes_que_no_son_citas_se_dejan_como_texto():
    assert extraer(["En [2024] había [3] pistas y una lista [a]."]) == [
        Texto("En [2024] había [3] pistas y una lista [a]."),
    ]


def test_construye_el_contenido_con_los_fragmentos_numerados():
    contenido = construir_contenido(
        "¿Y cancelar?",
        [Mensaje("asistente", "Hola"), Mensaje("usuario", "¿Precio?"), Mensaje("asistente", "20 €")],
        RESULTADOS,
    )
    assert [c["role"] for c in contenido] == ["user", "model", "user"]
    texto = contenido[-1]["parts"][0]["text"]
    assert texto.startswith("Resultados de búsqueda:\n\n[1] Reglamento (pág. 1)\nEl precio por pista")
    assert "[2] Reglamento (pág. 2)" in texto
    assert texto.endswith("Pregunta: ¿Y cancelar?")


def sse(*fragmentos: dict) -> bytes:
    return "".join(f"data: {json.dumps(f)}\r\n\r\n" for f in fragmentos).encode()


def responder(transporte) -> list:
    cliente = ClienteGemini("clave-falsa", "gemini-flash-latest", 1000, httpx.AsyncClient(transport=transporte))

    async def recoger():
        return [e async for e in cliente.responder("¿Precio?", [], RESULTADOS)]

    return asyncio.run(recoger())


def test_responde_en_streaming_ignorando_el_razonamiento():
    peticiones = []

    def manejar(peticion: httpx.Request) -> httpx.Response:
        peticiones.append(peticion)
        return httpx.Response(
            200,
            content=sse(
                {"candidates": [{"content": {"parts": [{"text": "Pensando…", "thought": True}]}}]},
                {"candidates": [{"content": {"parts": [{"text": "Cuesta 20 € ["}]}}]},
                {
                    "candidates": [{"content": {"parts": [{"text": "1]."}]}, "finishReason": "STOP"}],
                    "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 9},
                },
            ),
        )

    eventos = responder(httpx.MockTransport(manejar))
    assert eventos == [Texto("Cuesta 20 €"), Cita(0, ""), Texto("."), Fin("end_turn", 120, 9)]
    peticion = peticiones[0]
    assert peticion.url.path == "/v1beta/models/gemini-flash-latest:streamGenerateContent"
    assert peticion.headers["x-goog-api-key"] == "clave-falsa"
    cuerpo = json.loads(peticion.content)
    assert "Cita las fuentes" in cuerpo["systemInstruction"]["parts"][0]["text"]
    assert cuerpo["generationConfig"] == {"maxOutputTokens": 1000}


def test_los_bloqueos_de_seguridad_se_tratan_como_rechazo():
    transporte = httpx.MockTransport(
        lambda p: httpx.Response(200, content=sse({"candidates": [{"finishReason": "SAFETY"}]}))
    )
    assert responder(transporte)[-1] == Fin("refusal", 0, 0)


def test_los_errores_de_la_api_se_lanzan_con_su_estado():
    transporte = httpx.MockTransport(lambda p: httpx.Response(429, json={"error": {"message": "Quota exceeded"}}))
    with pytest.raises(ErrorGemini) as error:
        responder(transporte)
    assert error.value.estado == 429


def test_mensaje_para_el_limite_gratuito(cliente, ia):
    ia.error = ErrorGemini(429, "Quota exceeded")
    respuesta = cliente.post("/api/preguntar", json={"pregunta": "hola"})
    assert "peticiones gratuitas de la API de Gemini" in respuesta.text
