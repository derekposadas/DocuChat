"""Lectura de PDFs y división del texto en fragmentos."""

import io
import re
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PdfReadError


class PdfNoValido(ValueError):
    """El archivo no se puede usar: no es un PDF, está cifrado, es demasiado largo o no tiene texto."""


@dataclass(frozen=True)
class Fragmento:
    pagina: int  # empieza en 1
    orden: int
    texto: str


def leer_paginas(contenido: bytes, max_paginas: int) -> tuple[str | None, list[str]]:
    """Devuelve el título de los metadatos (si lo hay) y el texto de cada página."""
    try:
        lector = PdfReader(io.BytesIO(contenido))
        if lector.is_encrypted:
            raise PdfNoValido("El PDF está protegido con contraseña")
        if len(lector.pages) > max_paginas:
            raise PdfNoValido(f"El PDF tiene {len(lector.pages)} páginas; el máximo es {max_paginas}")
        paginas = [limpiar(pagina.extract_text() or "") for pagina in lector.pages]
        titulo = (lector.metadata.title or "").strip() if lector.metadata else ""
    except PdfReadError as e:
        raise PdfNoValido("El archivo no es un PDF válido") from e
    if sum(len(p) for p in paginas) < 50:
        raise PdfNoValido("El PDF no tiene texto seleccionable (¿es un documento escaneado?)")
    return titulo or None, paginas


def limpiar(texto: str) -> str:
    texto = texto.replace("\x00", "")
    texto = re.sub(r"-\n(?=[a-záéíóúñ])", "", texto)  # palabras cortadas con guion al final de línea
    # Saltos de línea del maquetado en mitad de una frase: se unen con un espacio
    texto = re.sub(r"(?<![.!?:;\n])\n(?=[a-záéíóúüñ0-9(«\"])", " ", texto)
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


def fragmentar(paginas: list[str], tamano: int = 1200, solape: int = 200) -> list[Fragmento]:
    """Divide cada página en fragmentos de unos `tamano` caracteres que se solapan un poco,
    cortando por párrafos o frases para no partir ideas por la mitad."""
    fragmentos: list[Fragmento] = []
    for numero, texto in enumerate(paginas, start=1):
        for trozo in _trocear(texto, tamano, solape):
            fragmentos.append(Fragmento(numero, len(fragmentos), trozo))
    return fragmentos


def _trocear(texto: str, tamano: int, solape: int) -> list[str]:
    frases = dividir_frases(texto)
    trozos: list[str] = []
    actual: list[str] = []
    for frase in frases:
        if actual and len(" ".join(actual)) + len(frase) > tamano:
            trozos.append(" ".join(actual))
            # Solape: se repiten las últimas frases del trozo anterior
            cola: list[str] = []
            while actual and len(" ".join(cola)) < solape:
                cola.insert(0, actual.pop())
            actual = cola if len(" ".join(cola)) < tamano / 2 else []
        actual.append(frase)
    if actual:
        trozos.append(" ".join(actual))
    return [t for t in trozos if len(t) >= 20]


def dividir_frases(texto: str, maximo: int = 400) -> list[str]:
    """Separa el texto en frases (y las muy largas en trozos de `maximo` caracteres)."""
    partes = re.split(r"(?<=[.!?:;])\s+|\n+", texto)
    frases: list[str] = []
    for parte in (p.strip() for p in partes):
        while len(parte) > maximo:
            corte = parte.rfind(" ", 0, maximo)
            corte = corte if corte > maximo // 2 else maximo
            frases.append(parte[:corte].strip())
            parte = parte[corte:].strip()
        if parte:
            frases.append(parte)
    return frases
