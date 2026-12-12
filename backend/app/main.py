"""API de DocuChat (FastAPI)."""

import json
import logging
import secrets
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import anthropic
import httpx
from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import documentos, limites
from .asistente import Cita, ClienteClaude, ClienteDePrueba, ClienteIA, Fin, Mensaje, Texto
from .busqueda import buscar
from .config import Ajustes, ajustes
from .db import BaseDeDatos
from .embeddings import Embeddings, crear_embeddings
from .gemini import ClienteGemini, ErrorGemini
from .pdf import PdfNoValido

log = logging.getLogger("docuchat")
COOKIE_SESION = "docuchat_sesion"


class MensajeEntrada(BaseModel):
    rol: Literal["usuario", "asistente"]
    texto: str = Field(max_length=8000)


class Pregunta(BaseModel):
    pregunta: str = Field(min_length=1, max_length=1000)
    historial: list[MensajeEntrada] = Field(default_factory=list, max_length=12)
    documentos: list[int] | None = Field(default=None, max_length=50)


def crear_app(
    config: Ajustes | None = None,
    db: BaseDeDatos | None = None,
    embeddings: Embeddings | None = None,
    ia: ClienteIA | None = None,
) -> FastAPI:
    config = config or ajustes()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    estado: dict = {"ejemplos_listos": False}

    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI):
        nonlocal db, embeddings, ia
        propia = db is None  # solo se cierra al terminar si la ha abierto la aplicación
        db = db or BaseDeDatos(config.database_url)
        embeddings = embeddings or crear_embeddings(config.embeddings, config.modelo_embeddings)
        ia = ia or crear_ia(config)
        documentos.borrar_caducados(db, config.horas_documentos_sesion)

        # Los ejemplos se cargan en segundo plano: el modelo de embeddings tarda en arrancar
        def cargar() -> None:
            try:
                cargados = documentos.cargar_ejemplos(db, embeddings, config.carpeta_ejemplos)
                log.info("Documentos de ejemplo listos (%d nuevos)", cargados)
            except Exception:
                log.exception("No se han podido cargar los documentos de ejemplo")
            estado["ejemplos_listos"] = True

        threading.Thread(target=cargar, daemon=True).start()
        yield
        if propia:
            db.cerrar()

    app = FastAPI(title="DocuChat", lifespan=ciclo_de_vida, docs_url="/api/docs", openapi_url="/api/openapi.json")

    def sesion(response: Response, docuchat_sesion: Annotated[str | None, Cookie()] = None) -> str:
        """Identificador anónimo del visitante, guardado en una cookie. Sus PDFs solo los ve él."""
        if docuchat_sesion and 20 <= len(docuchat_sesion) <= 64:
            return docuchat_sesion
        nueva = secrets.token_urlsafe(24)
        # En producción (HTTPS) la cookie también funciona si la página se abre dentro de un
        # iframe, como en Hugging Face Spaces: SameSite=None + Partitioned (CHIPS)
        segura = config.cookie_segura
        response.set_cookie(
            COOKIE_SESION,
            nueva,
            max_age=config.horas_documentos_sesion * 3600,
            httponly=True,
            samesite="none" if segura else "lax",
            secure=segura,
            partitioned=segura,
        )
        return nueva

    Sesion = Annotated[str, Depends(sesion)]

    @app.get("/api/estado")
    def ver_estado() -> dict:
        return {
            "ok": True,
            "ejemplos_listos": estado["ejemplos_listos"],
            "proveedor": config.ia,
            "modelo": {"gemini": config.modelo_gemini, "claude": config.modelo_claude}.get(config.ia, "sin IA"),
            "limites": {
                "preguntas_por_dia": config.preguntas_por_ip_dia,
                "documentos": config.max_documentos_sesion,
                "mb_por_pdf": config.max_mb_pdf,
                "paginas_por_pdf": config.max_paginas_pdf,
                "horas": config.horas_documentos_sesion,
            },
        }

    @app.get("/api/documentos")
    def listar_documentos(id_sesion: Sesion) -> list[dict]:
        return documentos.listar(db, id_sesion)

    @app.post("/api/documentos", status_code=201)
    async def subir_documento(archivo: UploadFile, id_sesion: Sesion) -> dict:
        nombre = archivo.filename or "documento.pdf"
        if not nombre.lower().endswith(".pdf"):
            raise HTTPException(415, "Solo se admiten archivos PDF")
        maximo = config.max_mb_pdf * 1024 * 1024
        contenido = await archivo.read(maximo + 1)
        if len(contenido) > maximo:
            raise HTTPException(413, f"El PDF supera el máximo de {config.max_mb_pdf} MB")
        await run_in_threadpool(documentos.borrar_caducados, db, config.horas_documentos_sesion)
        if await run_in_threadpool(documentos.contar_de_sesion, db, id_sesion) >= config.max_documentos_sesion:
            raise HTTPException(
                409,
                f"Puedes subir como máximo {config.max_documentos_sesion} documentos. Borra alguno para subir otro.",
            )
        try:
            return await run_in_threadpool(
                documentos.guardar_pdf, db, embeddings, contenido, nombre, id_sesion, config.max_paginas_pdf
            )
        except PdfNoValido as e:
            raise HTTPException(422, str(e)) from e

    @app.delete("/api/documentos/{documento_id}", status_code=204)
    def borrar_documento(documento_id: int, id_sesion: Sesion) -> None:
        if not documentos.borrar(db, documento_id, id_sesion):
            raise HTTPException(404, "Documento no encontrado")

    @app.post("/api/preguntar")
    async def preguntar(
        datos: Pregunta, request: Request, docuchat_sesion: Annotated[str | None, Cookie()] = None
    ) -> StreamingResponse:
        ip = request.client.host if request.client else "desconocida"
        error = await run_in_threadpool(
            limites.consumir_pregunta, db, ip, config.preguntas_por_ip_dia, config.preguntas_totales_dia
        )
        if error:
            raise HTTPException(429, error)

        # Para preguntas de seguimiento ("¿y cuánto cuesta?") se busca también con la anterior
        anteriores = [m.texto for m in datos.historial if m.rol == "usuario"][-1:]
        resultados = await run_in_threadpool(
            buscar,
            db,
            embeddings,
            " ".join([*anteriores, datos.pregunta]),
            docuchat_sesion,
            datos.documentos,
            config.fragmentos_por_pregunta,
        )
        historial = [Mensaje(m.rol, m.texto) for m in datos.historial]

        async def eventos() -> AsyncIterator[str]:
            yield sse(
                "fuentes",
                [
                    {"documento_id": r.documento_id, "titulo": r.titulo, "pagina": r.pagina, "texto": r.texto}
                    for r in resultados
                ],
            )
            try:
                async for evento in ia.responder(datos.pregunta, historial, resultados):
                    match evento:
                        case Texto(texto):
                            yield sse("texto", {"texto": texto})
                        case Cita(fuente, texto_citado):
                            yield sse("cita", {"fuente": fuente, "texto": texto_citado})
                        case Fin(motivo, entrada, salida):
                            if motivo == "refusal":
                                yield sse("error", {"mensaje": "No puedo responder a esa pregunta."})
                            yield sse("fin", {"motivo": motivo, "tokens_entrada": entrada, "tokens_salida": salida})
            except Exception as e:
                await run_in_threadpool(limites.devolver_pregunta, db, ip)
                yield sse("error", {"mensaje": mensaje_error(e)})

        return StreamingResponse(
            eventos(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
        )

    # Frontend compilado (en producción va en la misma imagen Docker)
    if (config.carpeta_frontend / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=config.carpeta_frontend / "assets"), name="assets")

        @app.get("/{ruta:path}", include_in_schema=False)
        def frontend(ruta: str) -> FileResponse:
            fichero = (config.carpeta_frontend / ruta).resolve()
            if ruta and fichero.is_file() and fichero.is_relative_to(config.carpeta_frontend.resolve()):
                return FileResponse(fichero)
            return FileResponse(config.carpeta_frontend / "index.html")

    return app


def crear_ia(config: Ajustes) -> ClienteIA:
    if config.ia == "gemini":
        return ClienteGemini(config.gemini_api_key, config.modelo_gemini, config.max_tokens)
    if config.ia == "claude":
        return ClienteClaude(config.modelo_claude, config.esfuerzo, config.max_tokens)
    if config.ia == "prueba":
        return ClienteDePrueba()
    raise ValueError(f"IA desconocida: {config.ia} (usa gemini, claude o prueba)")


def sse(evento: str, datos: object) -> str:
    return f"event: {evento}\ndata: {json.dumps(datos, ensure_ascii=False)}\n\n"


def mensaje_error(e: Exception) -> str:
    log.error("Error al generar la respuesta: %r", e)
    if isinstance(e, anthropic.AuthenticationError):
        return "El servidor no tiene configurada una clave válida de la API de Claude."
    if isinstance(e, anthropic.RateLimitError):
        return "La API de Claude está recibiendo demasiadas peticiones. Prueba otra vez en un minuto."
    if isinstance(e, anthropic.APIConnectionError):
        return "No se ha podido conectar con la API de Claude. Prueba otra vez."
    if isinstance(e, anthropic.APIStatusError):
        return "La API de Claude ha devuelto un error. Prueba otra vez en unos minutos."
    if isinstance(e, ErrorGemini):
        if e.estado == 429:
            return "La demo ha agotado por ahora las peticiones gratuitas de la API de Gemini. Prueba más tarde."
        if e.estado in (400, 401, 403):
            return "El servidor no tiene configurada una clave válida de la API de Gemini."
        return "La API de Gemini ha devuelto un error. Prueba otra vez en unos minutos."
    if isinstance(e, httpx.TransportError):
        return "No se ha podido conectar con la API de Gemini. Prueba otra vez."
    return "Error inesperado al generar la respuesta."
