"""Configuración de la aplicación, leída de variables de entorno."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Ajustes(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://postgres:postgres@localhost:5432/docuchat"

    # Modelo que redacta las respuestas:
    #   "gemini"  API de Google Gemini, con plan gratuito (clave en GEMINI_API_KEY)
    #   "claude"  API de Claude, de pago por uso (clave en ANTHROPIC_API_KEY)
    #   "prueba"  sin IA: copia las frases encontradas, para desarrollar sin clave
    ia: str = "gemini"
    gemini_api_key: str = ""
    modelo_gemini: str = "gemini-flash-latest"
    modelo_claude: str = "claude-opus-5-5"
    esfuerzo: str = "low"  # solo Claude: low | medium | high | xhigh | max
    max_tokens: int = 8000

    # Embeddings:
    #   "gemini"     API de Gemini (gratis, misma clave); no ocupa memoria en el servidor
    #   "fastembed"  modelo multilingüe ejecutado en el propio servidor (necesita ~1 GB de RAM)
    #   "hash"       sin modelo ni red, para los tests
    embeddings: str = "gemini"
    modelo_embeddings_gemini: str = "gemini-embedding-001"
    modelo_embeddings_local: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

    # Búsqueda
    fragmentos_por_pregunta: int = 8

    # Límites de la demo pública, para controlar el coste
    preguntas_por_ip_dia: int = 20
    preguntas_totales_dia: int = 150
    max_documentos_sesion: int = 3
    max_mb_pdf: int = 10
    max_paginas_pdf: int = 80
    horas_documentos_sesion: int = 24

    # Documentos de ejemplo que se cargan al arrancar
    carpeta_ejemplos: Path = Path(__file__).resolve().parent.parent / "datos"
    # Carpeta con el frontend compilado (si existe, se sirve en /)
    carpeta_frontend: Path = Path(__file__).resolve().parent.parent / "static"

    cookie_segura: bool = False


@lru_cache
def ajustes() -> Ajustes:
    return Ajustes()
