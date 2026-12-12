"""Configuración de los tests: base de datos PostgreSQL de pruebas, embeddings sin modelo
y un cliente de IA falso que no llama a la API (no gasta nada)."""

import os
from collections.abc import AsyncIterator

import psycopg
import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF

from app.asistente import Cita, Fin, Mensaje, Texto
from app.busqueda import Resultado
from app.config import Ajustes
from app.db import BaseDeDatos
from app.embeddings import EmbeddingsHash
from app.main import crear_app

URL_SERVIDOR = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5433/postgres")
NOMBRE_BD = "docuchat_test"
URL_TESTS = URL_SERVIDOR.rsplit("/", 1)[0] + f"/{NOMBRE_BD}"


@pytest.fixture(scope="session")
def db() -> BaseDeDatos:
    with psycopg.connect(URL_SERVIDOR, autocommit=True) as conexion:
        conexion.execute(f"DROP DATABASE IF EXISTS {NOMBRE_BD} WITH (FORCE)")
        conexion.execute(f"CREATE DATABASE {NOMBRE_BD}")
    base = BaseDeDatos(URL_TESTS)
    yield base
    base.cerrar()


@pytest.fixture(autouse=True)
def vaciar(db: BaseDeDatos):
    with db.conexion() as conexion:
        conexion.execute("TRUNCATE documentos, fragmentos, uso_diario, ajustes_guardados RESTART IDENTITY CASCADE")


class IAFalsa:
    """Responde citando las dos primeras fuentes y guarda lo que recibió."""

    def __init__(self):
        self.llamadas: list[tuple[str, list[Mensaje], list[Resultado]]] = []
        self.error: Exception | None = None

    async def responder(self, pregunta, historial, resultados) -> AsyncIterator:
        self.llamadas.append((pregunta, historial, resultados))
        if self.error:
            raise self.error
        yield Texto("Según los documentos, ")
        for indice, resultado in enumerate(resultados[:2]):
            yield Texto(resultado.texto[:40])
            yield Cita(indice, resultado.texto[:40])
        yield Fin("end_turn", 100, 20)


@pytest.fixture
def ia() -> IAFalsa:
    return IAFalsa()


@pytest.fixture
def config(tmp_path) -> Ajustes:
    return Ajustes(
        database_url=URL_TESTS,
        embeddings="hash",
        carpeta_ejemplos=tmp_path,
        carpeta_frontend=tmp_path / "sin-frontend",
        preguntas_por_ip_dia=3,
        preguntas_totales_dia=5,
        max_documentos_sesion=2,
        max_mb_pdf=1,
        max_paginas_pdf=5,
    )


@pytest.fixture
def cliente(config, db, ia) -> TestClient:
    app = crear_app(config, db=db, embeddings=EmbeddingsHash(), ia=ia)
    with TestClient(app) as c:
        yield c


def crear_pdf(paginas: list[str], titulo: str | None = None) -> bytes:
    pdf = FPDF()
    if titulo:
        pdf.set_title(titulo)
    pdf.set_font("Helvetica", size=11)
    for texto in paginas:
        pdf.add_page()
        pdf.multi_cell(0, 6, texto)
    return bytes(pdf.output())


REGLAMENTO = [
    "Reglamento del club. Las pistas se pueden reservar con siete días de antelación. "
    "Cada reserva dura noventa minutos. El precio por pista es de veinte euros.",
    "Cancelaciones. Una reserva se puede cancelar sin coste hasta veinticuatro horas antes. "
    "Después de ese plazo se cobra el importe completo.",
    "Horario. El club abre de lunes a domingo de ocho de la mañana a once de la noche.",
]
