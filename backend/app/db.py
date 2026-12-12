"""Conexión a PostgreSQL (con pgvector) y creación del esquema."""

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

DIMENSIONES = 384

ESQUEMA = f"""
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documentos (
    id          BIGSERIAL PRIMARY KEY,
    sesion      TEXT,                        -- NULL = documento de ejemplo, visible para todos
    titulo      TEXT NOT NULL,
    archivo     TEXT NOT NULL,
    paginas     INT  NOT NULL,
    huella      TEXT NOT NULL,               -- SHA-256 del PDF, para no cargarlo dos veces
    creado_en   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS documentos_sesion ON documentos (sesion);
CREATE UNIQUE INDEX IF NOT EXISTS documentos_ejemplo_unicos ON documentos (huella) WHERE sesion IS NULL;

CREATE TABLE IF NOT EXISTS fragmentos (
    id           BIGSERIAL PRIMARY KEY,
    documento_id BIGINT NOT NULL REFERENCES documentos (id) ON DELETE CASCADE,
    pagina       INT    NOT NULL,
    orden        INT    NOT NULL,
    texto        TEXT   NOT NULL,
    embedding    vector({DIMENSIONES}) NOT NULL,
    tsv          tsvector GENERATED ALWAYS AS (to_tsvector('spanish', texto)) STORED
);
CREATE INDEX IF NOT EXISTS fragmentos_documento ON fragmentos (documento_id);
CREATE INDEX IF NOT EXISTS fragmentos_tsv ON fragmentos USING gin (tsv);
CREATE INDEX IF NOT EXISTS fragmentos_embedding ON fragmentos USING hnsw (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS ajustes_guardados (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS uso_diario (
    dia       DATE NOT NULL DEFAULT current_date,
    clave     TEXT NOT NULL,                 -- hash de la IP, o '*' para el total
    preguntas INT  NOT NULL DEFAULT 0,
    PRIMARY KEY (dia, clave)
);
"""


def _configurar(conexion: psycopg.Connection) -> None:
    register_vector(conexion)


class BaseDeDatos:
    def __init__(self, url: str):
        # La extensión debe existir antes de registrar el tipo vector en las conexiones
        with psycopg.connect(url, autocommit=True) as conexion:
            conexion.execute("CREATE EXTENSION IF NOT EXISTS vector")
        self._pool = ConnectionPool(
            url,
            min_size=1,
            max_size=5,
            configure=_configurar,
            # Comprueba la conexión antes de usarla: Neon cierra las inactivas al suspenderse
            check=ConnectionPool.check_connection,
            kwargs={"row_factory": dict_row},
            open=True,
        )
        with self.conexion() as conexion:
            conexion.execute(ESQUEMA)

    @contextmanager
    def conexion(self) -> Iterator[psycopg.Connection]:
        """Conexión con una transacción: se confirma al salir o se deshace si hay un error."""
        with self._pool.connection() as conexion:
            yield conexion

    def cerrar(self) -> None:
        self._pool.close()
