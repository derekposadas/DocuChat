"""Alta, consulta y borrado de documentos."""

import hashlib
import logging
from pathlib import Path

from .db import BaseDeDatos
from .embeddings import Embeddings
from .pdf import fragmentar, leer_paginas

log = logging.getLogger(__name__)


def guardar_pdf(
    db: BaseDeDatos, embeddings: Embeddings, contenido: bytes, archivo: str, sesion: str | None, max_paginas: int
) -> dict:
    """Lee el PDF, lo divide en fragmentos, calcula sus embeddings y lo guarda todo.
    `sesion=None` lo guarda como documento de ejemplo, visible para todos."""
    titulo, paginas = leer_paginas(contenido, max_paginas)
    fragmentos = fragmentar(paginas)
    vectores = embeddings.documentos([f.texto for f in fragmentos])
    titulo = titulo or Path(archivo).stem.replace("_", " ").replace("-", " ").strip() or "Documento"
    huella = hashlib.sha256(contenido).hexdigest()

    with db.conexion() as conexion:
        documento = conexion.execute(
            """INSERT INTO documentos (sesion, titulo, archivo, paginas, huella)
               VALUES (%s, %s, %s, %s, %s)
               RETURNING id, titulo, archivo, paginas, sesion IS NULL AS ejemplo""",
            (sesion, titulo[:200], archivo[:200], len(paginas), huella),
        ).fetchone()
        with conexion.cursor() as cursor:
            cursor.executemany(
                """INSERT INTO fragmentos (documento_id, pagina, orden, texto, embedding)
                   VALUES (%s, %s, %s, %s, %s)""",
                [(documento["id"], f.pagina, f.orden, f.texto, v) for f, v in zip(fragmentos, vectores, strict=True)],
            )
    log.info("Documento %s guardado: %d páginas, %d fragmentos", archivo, len(paginas), len(fragmentos))
    return documento


def listar(db: BaseDeDatos, sesion: str | None) -> list[dict]:
    with db.conexion() as conexion:
        return conexion.execute(
            """SELECT id, titulo, archivo, paginas, sesion IS NULL AS ejemplo
               FROM documentos WHERE sesion IS NULL OR sesion = %s
               ORDER BY sesion IS NOT NULL, titulo""",
            (sesion,),
        ).fetchall()


def contar_de_sesion(db: BaseDeDatos, sesion: str) -> int:
    with db.conexion() as conexion:
        return conexion.execute("SELECT count(*) AS n FROM documentos WHERE sesion = %s", (sesion,)).fetchone()["n"]


def borrar(db: BaseDeDatos, documento_id: int, sesion: str) -> bool:
    """Borra un documento de la sesión. Los de ejemplo no se pueden borrar."""
    with db.conexion() as conexion:
        return (
            conexion.execute("DELETE FROM documentos WHERE id = %s AND sesion = %s", (documento_id, sesion)).rowcount
            > 0
        )


def borrar_caducados(db: BaseDeDatos, horas: int) -> int:
    with db.conexion() as conexion:
        borrados = conexion.execute(
            "DELETE FROM documentos WHERE sesion IS NOT NULL AND creado_en < now() - make_interval(hours => %s)",
            (horas,),
        ).rowcount
    if borrados:
        log.info("Borrados %d documentos subidos hace más de %d horas", borrados, horas)
    return borrados


def comprobar_modelo_embeddings(db: BaseDeDatos, nombre: str) -> bool:
    """Los vectores de modelos distintos no se pueden comparar. Si el modelo ha cambiado
    desde la última vez, se borran los documentos (los de ejemplo se vuelven a cargar)."""
    with db.conexion() as conexion:
        fila = conexion.execute("SELECT valor FROM ajustes_guardados WHERE clave = 'embeddings'").fetchone()
        if fila and fila["valor"] == nombre:
            return False
        # Sin registro pero con documentos: vienen de una versión anterior, de modelo desconocido
        hay_documentos = conexion.execute("SELECT EXISTS (SELECT 1 FROM documentos) AS hay").fetchone()["hay"]
        if fila or hay_documentos:
            anterior = fila["valor"] if fila else "desconocido"
            log.warning("El modelo de embeddings ha cambiado (%s → %s): se borran los documentos", anterior, nombre)
            conexion.execute("DELETE FROM documentos")
        conexion.execute(
            """INSERT INTO ajustes_guardados (clave, valor) VALUES ('embeddings', %s)
               ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor""",
            (nombre,),
        )
    return bool(fila) or hay_documentos


def cargar_ejemplos(db: BaseDeDatos, embeddings: Embeddings, carpeta: Path) -> int:
    """Carga los PDF de la carpeta de ejemplos que aún no estén en la base de datos."""
    with db.conexion() as conexion:
        existentes = {f["huella"] for f in conexion.execute("SELECT huella FROM documentos WHERE sesion IS NULL")}
    cargados = 0
    for ruta in sorted(carpeta.glob("*.pdf")):
        contenido = ruta.read_bytes()
        if hashlib.sha256(contenido).hexdigest() in existentes:
            continue
        guardar_pdf(db, embeddings, contenido, ruta.name, None, max_paginas=500)
        cargados += 1
    return cargados
