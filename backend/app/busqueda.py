"""Búsqueda híbrida: por significado (embeddings + pgvector) y por palabras (búsqueda de
texto completo de PostgreSQL), combinadas con Reciprocal Rank Fusion."""

from dataclasses import dataclass

from .db import BaseDeDatos
from .embeddings import Embeddings

# Cada lista aporta 1 / (K + posición): premia lo que sale arriba en las dos búsquedas
K_RRF = 60
CANDIDATOS = 30

CONSULTA = """
WITH visibles AS (
    SELECT f.id, f.embedding, f.tsv
    FROM fragmentos f JOIN documentos d ON d.id = f.documento_id
    WHERE (d.sesion IS NULL OR d.sesion = %(sesion)s)
      AND (%(documentos)s::bigint[] IS NULL OR d.id = ANY(%(documentos)s::bigint[]))
),
semantica AS (
    SELECT id, row_number() OVER (ORDER BY embedding <=> %(vector)s) AS posicion
    FROM visibles
    ORDER BY embedding <=> %(vector)s
    LIMIT %(candidatos)s
),
consulta AS (
    -- Las palabras de la pregunta unidas con OR: basta con que el fragmento contenga alguna
    SELECT to_tsquery('spanish', replace(plainto_tsquery('spanish', %(texto)s)::text, '&', '|')) AS q
),
palabras AS (
    SELECT v.id, row_number() OVER (ORDER BY ts_rank_cd(v.tsv, c.q) DESC) AS posicion
    FROM visibles v, consulta c
    WHERE v.tsv @@ c.q
    ORDER BY ts_rank_cd(v.tsv, c.q) DESC
    LIMIT %(candidatos)s
),
fusion AS (
    SELECT id, sum(1.0 / (%(k)s + posicion)) AS puntuacion
    FROM (SELECT * FROM semantica UNION ALL SELECT * FROM palabras) t
    GROUP BY id
)
SELECT f.id, f.documento_id, d.titulo, f.pagina, f.texto, fu.puntuacion
FROM fusion fu
JOIN fragmentos f ON f.id = fu.id
JOIN documentos d ON d.id = f.documento_id
ORDER BY fu.puntuacion DESC, f.id
LIMIT %(limite)s
"""


@dataclass(frozen=True)
class Resultado:
    fragmento_id: int
    documento_id: int
    titulo: str
    pagina: int
    texto: str
    puntuacion: float


def buscar(
    db: BaseDeDatos,
    embeddings: Embeddings,
    texto: str,
    sesion: str | None,
    documentos: list[int] | None = None,
    limite: int = 8,
) -> list[Resultado]:
    vector = embeddings.consulta(texto)
    with db.conexion() as conexion:
        filas = conexion.execute(
            CONSULTA,
            {
                "sesion": sesion,
                "documentos": documentos or None,
                "vector": vector,
                "texto": texto,
                "candidatos": CANDIDATOS,
                "k": K_RRF,
                "limite": limite,
            },
        ).fetchall()
    resultados = [
        Resultado(f["id"], f["documento_id"], f["titulo"], f["pagina"], f["texto"], float(f["puntuacion"]))
        for f in filas
    ]
    # Se presentan en el orden del documento, que se lee mejor que el orden de puntuación
    return sorted(resultados, key=lambda r: (r.documento_id, r.pagina, r.fragmento_id))
