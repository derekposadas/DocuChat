"""Embeddings: convierten un texto en un vector para buscar por significado."""

import hashlib
import re
import threading
from typing import Protocol

import numpy as np

from .db import DIMENSIONES


class Embeddings(Protocol):
    def documentos(self, textos: list[str]) -> list[np.ndarray]: ...
    def consulta(self, texto: str) -> np.ndarray: ...


class EmbeddingsLocales:
    """Modelo multilingüe ejecutado en el propio servidor con FastEmbed (ONNX, sin GPU).
    Se carga la primera vez que se usa, porque tarda unos segundos."""

    def __init__(self, modelo: str):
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


def crear_embeddings(tipo: str, modelo: str) -> Embeddings:
    if tipo == "hash":
        return EmbeddingsHash()
    if tipo == "fastembed":
        return EmbeddingsLocales(modelo)
    raise ValueError(f"Tipo de embeddings desconocido: {tipo}")
