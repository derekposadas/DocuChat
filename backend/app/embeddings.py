"""Embeddings: convierten un texto en un vector para buscar por significado."""

import hashlib
import logging
import re
import threading
import time
from typing import Protocol

import httpx
import numpy as np

from .db import DIMENSIONES

log = logging.getLogger(__name__)


class Embeddings(Protocol):
    nombre: str  # identifica el modelo: si cambia, hay que recalcular los vectores guardados

    def documentos(self, textos: list[str]) -> list[np.ndarray]: ...
    def consulta(self, texto: str) -> np.ndarray: ...


class EmbeddingsLocales:
    """Modelo multilingüe ejecutado en el propio servidor con FastEmbed (ONNX, sin GPU).
    Se carga la primera vez que se usa, porque tarda unos segundos."""

    def __init__(self, modelo: str):
        self.nombre = f"fastembed:{modelo}"
        self._nombre = modelo
        self._modelo = None
        self._cerrojo = threading.Lock()

    def _cargar(self):
        with self._cerrojo:
            if self._modelo is None:
                from fastembed import TextEmbedding

                self._modelo = TextEmbedding(self._nombre)
        return self._modelo

    def documentos(self, textos: list[str]) -> list[np.ndarray]:
        return list(self._cargar().embed(textos, batch_size=32))

    def consulta(self, texto: str) -> np.ndarray:
        return next(iter(self._cargar().query_embed(texto)))


class EmbeddingsHash:
    """Bolsa de palabras con hashing: sin modelo ni red. Sirve para los tests y para
    probar la aplicación en local sin descargar nada; busca peor que el modelo real."""

    nombre = "hash"

    def documentos(self, textos: list[str]) -> list[np.ndarray]:
        return [self.consulta(t) for t in textos]

    def consulta(self, texto: str) -> np.ndarray:
        vector = np.zeros(DIMENSIONES, dtype=np.float32)
        for palabra in re.findall(r"\w+", texto.lower()):
            raiz = palabra[:6]  # raíz aproximada: "reservas" y "reservar" cuentan igual
            indice = int.from_bytes(hashlib.blake2b(raiz.encode(), digest_size=4).digest(), "big")
            vector[indice % DIMENSIONES] += 1.0
        norma = np.linalg.norm(vector)
        return vector / norma if norma else vector


class EmbeddingsGemini:
    """Embeddings de la API de Gemini (plan gratuito). No consumen memoria en el servidor,
    así que la aplicación cabe en los planes gratuitos más pequeños (512 MB)."""

    URL = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:{metodo}"
    LOTE = 100  # máximo de textos por petición

    def __init__(self, clave: str, modelo: str, cliente: httpx.Client | None = None):
        self.nombre = f"gemini:{modelo}:{DIMENSIONES}"
        self._clave = clave
        self._modelo = modelo
        self._cliente = cliente or httpx.Client(timeout=60.0)

    def documentos(self, textos: list[str]) -> list[np.ndarray]:
        vectores: list[np.ndarray] = []
        for inicio in range(0, len(textos), self.LOTE):
            peticiones = [self._peticion(t, "RETRIEVAL_DOCUMENT") for t in textos[inicio : inicio + self.LOTE]]
            datos = self._llamar("batchEmbedContents", {"requests": peticiones})
            vectores.extend(normalizar(e["values"]) for e in datos["embeddings"])
        return vectores

    def consulta(self, texto: str) -> np.ndarray:
        datos = self._llamar("embedContent", self._peticion(texto, "RETRIEVAL_QUERY"))
        return normalizar(datos["embedding"]["values"])

    def _peticion(self, texto: str, tarea: str) -> dict:
        return {
            "model": f"models/{self._modelo}",
            "content": {"parts": [{"text": texto}]},
            "taskType": tarea,
            # El modelo permite vectores más cortos que los suyos (Matryoshka); 384 basta aquí
            "outputDimensionality": DIMENSIONES,
        }

    def _llamar(self, metodo: str, cuerpo: dict) -> dict:
        url = self.URL.format(modelo=self._modelo, metodo=metodo)
        for intento in range(4):
            respuesta = self._cliente.post(url, json=cuerpo, headers={"x-goog-api-key": self._clave})
            # El plan gratuito limita las peticiones por minuto: se espera y se reintenta
            if respuesta.status_code == 429 and intento < 3:
                log.warning("Límite de la API de embeddings; reintento en %d s", 5 * (intento + 1))
                time.sleep(5 * (intento + 1))
                continue
            respuesta.raise_for_status()
            return respuesta.json()
        raise RuntimeError("inalcanzable")


def normalizar(valores: list[float]) -> np.ndarray:
    # Los vectores recortados no vienen normalizados
    vector = np.asarray(valores, dtype=np.float32)
    norma = np.linalg.norm(vector)
    return vector / norma if norma else vector


def crear_embeddings(tipo: str, modelo_local: str, modelo_gemini: str, clave_gemini: str) -> Embeddings:
    if tipo == "gemini":
        return EmbeddingsGemini(clave_gemini, modelo_gemini)
    if tipo == "hash":
        return EmbeddingsHash()
    if tipo == "fastembed":
        return EmbeddingsLocales(modelo_local)
    raise ValueError(f"Tipo de embeddings desconocido: {tipo}")
