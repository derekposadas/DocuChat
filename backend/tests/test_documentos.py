from tests.conftest import REGLAMENTO, crear_pdf


def subir(cliente, contenido: bytes, nombre="reglamento.pdf"):
    return cliente.post("/api/documentos", files={"archivo": (nombre, contenido, "application/pdf")})


def test_sube_un_pdf_y_lo_lista_solo_en_su_sesion(cliente, config, db, ia):
    respuesta = subir(cliente, crear_pdf(REGLAMENTO))
    assert respuesta.status_code == 201
    documento = respuesta.json()
    assert documento["titulo"] == "reglamento"
    assert documento["paginas"] == 3
    assert documento["ejemplo"] is False
    assert [d["id"] for d in cliente.get("/api/documentos").json()] == [documento["id"]]

    # Otro visitante (sin la cookie) no lo ve
    from fastapi.testclient import TestClient

    from app.embeddings import EmbeddingsHash
    from app.main import crear_app

    with TestClient(crear_app(config, db=db, embeddings=EmbeddingsHash(), ia=ia)) as otro:
        assert otro.get("/api/documentos").json() == []
        assert otro.delete(f"/api/documentos/{documento['id']}").status_code == 404


def test_valida_el_archivo(cliente):
    assert subir(cliente, b"hola", "notas.txt").status_code == 415
    respuesta = subir(cliente, b"no es un pdf")
    assert respuesta.status_code == 422
    assert respuesta.json()["detail"] == "El archivo no es un PDF válido"
    assert subir(cliente, crear_pdf(["texto de relleno para ocupar páginas"] * 6)).status_code == 422
    assert subir(cliente, b"%PDF-" + b"0" * (1024 * 1024 + 10)).status_code == 413


def test_limita_los_documentos_por_sesion(cliente):
    assert subir(cliente, crear_pdf(REGLAMENTO)).status_code == 201
    assert subir(cliente, crear_pdf(REGLAMENTO[:2])).status_code == 201
    respuesta = subir(cliente, crear_pdf(REGLAMENTO[:1]))
    assert respuesta.status_code == 409
    assert "como máximo 2 documentos" in respuesta.json()["detail"]


def test_borra_un_documento_y_sus_fragmentos(cliente, db):
    documento = subir(cliente, crear_pdf(REGLAMENTO)).json()
    assert cliente.delete(f"/api/documentos/{documento['id']}").status_code == 204
    assert cliente.get("/api/documentos").json() == []
    with db.conexion() as conexion:
        assert conexion.execute("SELECT count(*) AS n FROM fragmentos").fetchone()["n"] == 0


def test_borra_los_documentos_subidos_hace_mas_de_un_dia(cliente, db):
    subir(cliente, crear_pdf(REGLAMENTO))
    with db.conexion() as conexion:
        conexion.execute("UPDATE documentos SET creado_en = now() - interval '25 hours'")
    subir(cliente, crear_pdf(REGLAMENTO[:1]))  # cada subida limpia los caducados
    assert [d["paginas"] for d in cliente.get("/api/documentos").json()] == [1]


def test_carga_los_ejemplos_al_arrancar_una_sola_vez(config, db, ia):
    import time

    from fastapi.testclient import TestClient

    from app.embeddings import EmbeddingsHash
    from app.main import crear_app

    (config.carpeta_ejemplos / "Reglamento_del_club.pdf").write_bytes(crear_pdf(REGLAMENTO))
    for _ in range(2):  # dos arranques: el segundo no lo duplica
        with TestClient(crear_app(config, db=db, embeddings=EmbeddingsHash(), ia=ia)) as c:
            for _ in range(50):
                if c.get("/api/estado").json()["ejemplos_listos"]:
                    break
                time.sleep(0.1)
            documentos = c.get("/api/documentos").json()
    assert [(d["titulo"], d["ejemplo"]) for d in documentos] == [("Reglamento del club", True)]
