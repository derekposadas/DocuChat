from app.busqueda import buscar
from app.documentos import guardar_pdf
from app.embeddings import EmbeddingsHash
from tests.conftest import REGLAMENTO, crear_pdf

OTRO = ["Receta de tortilla de patatas. Se necesitan huevos, patatas, aceite de oliva y sal."]


def test_encuentra_la_pagina_que_responde_a_la_pregunta(db):
    embeddings = EmbeddingsHash()
    guardar_pdf(db, embeddings, crear_pdf(REGLAMENTO), "reglamento.pdf", None, 10)
    guardar_pdf(db, embeddings, crear_pdf(OTRO), "receta.pdf", None, 10)

    resultados = buscar(db, embeddings, "¿Hasta cuándo puedo cancelar una reserva?", None, limite=2)
    assert resultados[0].pagina == 2 or resultados[1].pagina == 2
    assert all(r.titulo == "reglamento" for r in resultados)


def test_solo_busca_en_los_documentos_visibles_para_la_sesion(db):
    embeddings = EmbeddingsHash()
    ajeno = guardar_pdf(db, embeddings, crear_pdf(OTRO), "receta.pdf", "sesion-de-otra-persona", 10)
    propio = guardar_pdf(db, embeddings, crear_pdf(OTRO), "mi_receta.pdf", "mi-sesion", 10)

    titulos = {r.titulo for r in buscar(db, embeddings, "tortilla de patatas", "mi-sesion")}
    assert titulos == {"mi receta"}
    assert buscar(db, embeddings, "tortilla", None) == []
    assert buscar(db, embeddings, "tortilla", "mi-sesion", documentos=[ajeno["id"]]) == []
    assert len(buscar(db, embeddings, "tortilla", "mi-sesion", documentos=[propio["id"]])) == 1


def test_la_busqueda_por_palabras_encuentra_terminos_exactos(db):
    embeddings = EmbeddingsHash()
    guardar_pdf(db, embeddings, crear_pdf(REGLAMENTO + OTRO), "todo.pdf", None, 10)
    # "precio" solo aparece en la primera página; la búsqueda de texto completo de PostgreSQL
    # reconoce "precios" como la misma palabra (raíz en español)
    resultados = buscar(db, embeddings, "precios", None, limite=1)
    assert resultados[0].pagina == 1
