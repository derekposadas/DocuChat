import pytest

from app.pdf import PdfNoValido, dividir_frases, fragmentar, leer_paginas
from tests.conftest import REGLAMENTO, crear_pdf


def test_lee_el_texto_y_el_titulo_de_cada_pagina():
    titulo, paginas = leer_paginas(crear_pdf(REGLAMENTO, titulo="Reglamento"), max_paginas=10)
    assert titulo == "Reglamento"
    assert len(paginas) == 3
    assert "siete días de antelación" in paginas[0]
    assert "once de la noche" in paginas[2]


def test_rechaza_archivos_que_no_son_pdf():
    with pytest.raises(PdfNoValido, match="no es un PDF"):
        leer_paginas(b"esto no es un pdf", max_paginas=10)


def test_rechaza_pdfs_demasiado_largos():
    with pytest.raises(PdfNoValido, match="máximo es 2"):
        leer_paginas(crear_pdf(REGLAMENTO), max_paginas=2)


def test_rechaza_pdfs_sin_texto():
    with pytest.raises(PdfNoValido, match="escaneado"):
        leer_paginas(crear_pdf(["", ""]), max_paginas=10)


def test_los_fragmentos_guardan_su_pagina_y_no_superan_el_tamano():
    texto_largo = " ".join(f"Esta es la frase número {i} del documento de prueba." for i in range(200))
    fragmentos = fragmentar(["Página corta con una sola frase de ejemplo.", texto_largo])
    assert fragmentos[0].pagina == 1
    assert {f.pagina for f in fragmentos[1:]} == {2}
    assert len(fragmentos) > 5
    assert all(len(f.texto) <= 1300 for f in fragmentos)
    assert [f.orden for f in fragmentos] == list(range(len(fragmentos)))
    # Los fragmentos consecutivos se solapan para no perder el contexto entre ellos
    ultima_frase = fragmentos[1].texto.split(". ")[-1]
    assert ultima_frase in fragmentos[2].texto


def test_divide_en_frases_y_corta_las_muy_largas():
    frases = dividir_frases("Primera frase. ¿Segunda? Sí: tercera.\nCuarta línea " + "palabra " * 100)
    assert frases[:4] == ["Primera frase.", "¿Segunda?", "Sí:", "tercera."]
    assert all(len(f) <= 400 for f in frases)
