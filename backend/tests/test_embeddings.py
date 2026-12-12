import json

import httpx
import numpy as np

from app import embeddings as modulo
from app.documentos import comprobar_modelo_embeddings, guardar_pdf, listar
from app.embeddings import EmbeddingsGemini, EmbeddingsHash
from tests.conftest import REGLAMENTO, crear_pdf


def cliente_falso(peticiones: list, respuestas: list[httpx.Response] | None = None) -> httpx.Client:
    def manejar(peticion: httpx.Request) -> httpx.Response:
        peticiones.append(peticion)
        if respuestas:
            return respuestas.pop(0)
        cuerpo = json.loads(peticion.content)
        if peticion.url.path.endswith(":batchEmbedContents"):
            return httpx.Response(
                200, json={"embeddings": [{"values": [3.0, 4.0] + [0.0] * 382} for _ in cuerpo["requests"]]}
            )
        return httpx.Response(200, json={"embedding": {"values": [0.0, 2.0] + [0.0] * 382}})

    return httpx.Client(transport=httpx.MockTransport(manejar))


def test_pide_los_embeddings_en_lotes_de_100_y_los_normaliza():
    peticiones: list = []
    gemini = EmbeddingsGemini("clave", "gemini-embedding-001", cliente_falso(peticiones))
    vectores = gemini.documentos([f"texto {i}" for i in range(150)])

    assert len(vectores) == 150
    assert np.allclose(vectores[0][:2], [0.6, 0.8])
    assert [len(json.loads(p.content)["requests"]) for p in peticiones] == [100, 50]
    primera = json.loads(peticiones[0].content)["requests"][0]
    assert primera == {
        "model": "models/gemini-embedding-001",
        "content": {"parts": [{"text": "texto 0"}]},
        "taskType": "RETRIEVAL_DOCUMENT",
        "outputDimensionality": 384,
    }
    assert peticiones[0].headers["x-goog-api-key"] == "clave"


def test_la_consulta_usa_el_tipo_de_tarea_de_busqueda():
    peticiones: list = []
    vector = EmbeddingsGemini("clave", "gemini-embedding-001", cliente_falso(peticiones)).consulta("¿precio?")
    assert np.allclose(vector[:2], [0.0, 1.0])
    assert peticiones[0].url.path == "/v1beta/models/gemini-embedding-001:embedContent"
    assert json.loads(peticiones[0].content)["taskType"] == "RETRIEVAL_QUERY"


def test_reintenta_cuando_se_supera_el_limite_por_minuto(monkeypatch):
    esperas: list = []
    monkeypatch.setattr(modulo.time, "sleep", esperas.append)
    peticiones: list = []
    respuestas = [httpx.Response(429), httpx.Response(429)]
    gemini = EmbeddingsGemini("clave", "gemini-embedding-001", cliente_falso(peticiones, respuestas))
    gemini.consulta("hola")
    assert len(peticiones) == 3
    assert esperas == [5, 10]


def test_si_cambia_el_modelo_se_borran_los_documentos(db):
    assert comprobar_modelo_embeddings(db, "hash") is False  # primera vez: solo lo apunta
    guardar_pdf(db, EmbeddingsHash(), crear_pdf(REGLAMENTO), "reglamento.pdf", None, 10)
    assert comprobar_modelo_embeddings(db, "hash") is False
    assert len(listar(db, None)) == 1
    assert comprobar_modelo_embeddings(db, "gemini:gemini-embedding-001:384") is True
    assert listar(db, None) == []


def test_los_documentos_de_una_version_sin_registro_tambien_se_borran(db):
    guardar_pdf(db, EmbeddingsHash(), crear_pdf(REGLAMENTO), "reglamento.pdf", None, 10)
    assert comprobar_modelo_embeddings(db, "gemini:gemini-embedding-001:384") is True
    assert listar(db, None) == []
