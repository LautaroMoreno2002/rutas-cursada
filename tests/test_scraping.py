"""El scraping usa los scripts reales; acá se reemplaza solo la red (requests.get) y,
para el período, la lectura del PDF (no hay un PDF real en los tests)."""
import time

import pytest

from pagina_sistemas import filas_oferta, html

TOKEN = "token-de-prueba"
H = {"X-Admin-Token": TOKEN}
LISTADO = """<main><article class="post"><a href="/carrera/licenciatura-en-sistemas">Licenciatura en Sistemas</a></article>
<article class="post"><a href="/carrera/tecnicatura-universitaria-en-informatica">Tecnicatura Universitaria en Informática</a></article></main>"""
PDF_URL = "https://www.ungs.edu.ar/wp-content/uploads/2026/07/Oferta-Academica-2-2026-v03.pdf"


class Resp:
    def __init__(self, contenido):
        self.content = contenido if isinstance(contenido, bytes) else contenido.encode()
        self.text = self.content.decode(errors="ignore")

    def raise_for_status(self):
        pass


@pytest.fixture
def red_falsa(monkeypatch):
    """Respuestas de la UNGS. `estado["pagina"]` y `estado["pdf"]` se pueden cambiar en cada test."""
    import requests

    estado = {"pagina": html(), "pdf": b"%PDF-1.4 version 1", "filas": filas_oferta()}

    def get(url, *a, **k):
        if url.endswith("/carreras"):
            return Resp(LISTADO)
        if "licenciatura-en-sistemas" in url:
            return Resp(estado["pagina"])
        if url.endswith(".pdf"):
            return Resp(estado["pdf"])
        raise requests.exceptions.ConnectionError(f"sin red en tests: {url}")

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setenv("DELAY_BETWEEN_CAREERS", "0")
    monkeypatch.setenv("ADMIN_TOKEN", TOKEN)

    # convertir_pdf_a_xlsx() lee el PDF con pdfplumber: se reemplaza por las filas de prueba
    from api import scraping
    original = scraping.cargar_script

    def cargar(nombre):
        mod = original(nombre)
        if nombre == "extractor-periodo":
            import pandas as pd
            mod.convertir_pdf_a_xlsx = lambda _ruta: pd.DataFrame(estado["filas"]).to_excel(
                mod.PERIODO_EXCEL_FILENAME, index=False)
        return mod

    monkeypatch.setattr(scraping, "cargar_script", cargar)
    return estado


def guardado():
    """Lo que hay en la base: (carreras, oferta)."""
    from api import datos
    return datos.carreras(), datos.oferta()


def esperar(cliente, tipo, segundos=20):
    time.sleep(0.1)
    fin = time.time() + segundos
    while time.time() < fin:
        e = cliente.get("/scraping/estado", headers=H).json().get(tipo, {})
        if e.get("estado") in ("ok", "error"):
            return e
        time.sleep(0.1)
    raise AssertionError("el scraping no terminó")


# ------------------------------------------------------------------ #
# Token
# ------------------------------------------------------------------ #
def test_sin_admin_token_configurado_queda_deshabilitado(cliente, monkeypatch):
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    r = cliente.post("/scraping/carreras", headers=H)
    assert r.status_code == 503 and "ADMIN_TOKEN" in r.json()["detail"]


def test_token_incorrecto_o_faltante(cliente, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", TOKEN)
    assert cliente.post("/scraping/carreras").status_code == 401
    assert cliente.post("/scraping/periodo", headers={"X-Admin-Token": "otro"}).status_code == 401
    assert cliente.get("/scraping/estado").status_code == 200   # consultar el estado es libre


# ------------------------------------------------------------------ #
# Carreras
# ------------------------------------------------------------------ #
def test_scraping_carreras_con_los_scripts(cliente, red_falsa):
    r = cliente.post("/scraping/carreras", headers=H, json={"filtro": "sistemas",
                                                            "url_carreras": "https://www.ungs.edu.ar/carreras"})
    assert r.status_code == 202
    e = esperar(cliente, "carreras")
    assert e["estado"] == "ok", e
    assert "37 materias, 2 itinerarios" in e["log"]       # salida del propio script
    assert "log" not in cliente.get("/scraping/estado").json()["carreras"]      # sin el token no se muestra
    assert cliente.get("/carreras/licenciatura-en-sistemas").json()["titulo"] == "Licenciado/a en Sistemas"


def test_carreras_sin_plan_no_pisan_los_datos(cliente, red_falsa):
    antes = guardado()[0]
    red_falsa["pagina"] = "<html><body>Sitio en mantenimiento</body></html>"
    cliente.post("/scraping/carreras", headers=H, json={"filtro": "sistemas",
                                                        "url_carreras": "https://www.ungs.edu.ar/carreras"})
    e = esperar(cliente, "carreras")
    assert e["estado"] == "error" and "no se modificó" in e["mensaje"]
    assert guardado()[0] == antes
    assert len(cliente.get("/carreras/licenciatura-en-sistemas/materias").json()) == 37


# ------------------------------------------------------------------ #
# Período
# ------------------------------------------------------------------ #
def test_periodo_completo_y_pdf_sin_cambios(cliente, red_falsa):
    r = cliente.post("/scraping/periodo", headers=H, json={"url_pdf": PDF_URL})
    assert r.status_code == 202
    e = esperar(cliente, "periodo")
    assert e["estado"] == "ok", e
    meta = cliente.get("/oferta/periodo").json()
    assert (meta["anio"], meta["semestre"]) == (2026, 2) and len(meta["sha256"]) == 64
    assert cliente.get("/oferta", params={"q": "programacion iii"}).json()

    # mismo PDF: no se reprocesa
    cliente.post("/scraping/periodo", headers=H, json={"url_pdf": PDF_URL})
    e = esperar(cliente, "periodo")
    assert e["estado"] == "ok" and "no cambió" in e["mensaje"]


def test_periodo_vacio_o_incompleto_no_pisa_la_oferta(cliente, red_falsa):
    antes = len(guardado()[1])

    red_falsa["pdf"] = b"%PDF-1.4 version 2"
    red_falsa["filas"] = filas_oferta()[:3]           # solo encabezados: 0 actividades
    cliente.post("/scraping/periodo", headers=H, json={"url_pdf": PDF_URL})
    e = esperar(cliente, "periodo")
    assert e["estado"] == "error" and "se conserva" in e["mensaje"]

    red_falsa["pdf"] = b"%PDF-1.4 version 3"
    red_falsa["filas"] = filas_oferta()[:6]           # muy pocas actividades
    cliente.post("/scraping/periodo", headers=H, json={"url_pdf": PDF_URL})
    e = esperar(cliente, "periodo")
    assert e["estado"] == "error" and "incompleta" in e["mensaje"]
    assert len(guardado()[1]) == antes

    # con forzar=true se acepta igual
    cliente.post("/scraping/periodo", headers=H, json={"url_pdf": PDF_URL, "forzar": True})
    e = esperar(cliente, "periodo")
    assert e["estado"] == "ok", e
    assert len(guardado()[1]) < antes

    # se deja la oferta completa para el resto de los tests
    red_falsa["pdf"], red_falsa["filas"] = b"%PDF-1.4 version 4", filas_oferta()
    cliente.post("/scraping/periodo", headers=H, json={"url_pdf": PDF_URL, "forzar": True})
    assert esperar(cliente, "periodo")["estado"] == "ok"


def test_importar_un_periodo_anterior_no_cambia_el_vigente(cliente, red_falsa, otros_periodos):
    antes = cliente.get("/oferta/periodo").json()
    anterior = PDF_URL.replace("Academica-2-2026", "Academica-1-2026")
    cliente.post("/scraping/periodo", headers=H, json={"url_pdf": anterior})
    e = esperar(cliente, "periodo")
    assert e["estado"] == "ok" and "del 1° semestre 2026" in e["mensaje"] and "vigente es el 2° semestre 2026" in e["mensaje"]
    assert cliente.get("/oferta/periodo").json() == antes
    assert [(p["id"], p["vigente"]) for p in cliente.get("/oferta/periodos").json()] == [("2026-2", True), ("2026-1", False)]
    assert cliente.get("/oferta", params={"periodo": "2026-1"}).json()


def test_pdf_sin_el_periodo_en_el_nombre(cliente, red_falsa, otros_periodos):
    otra = PDF_URL.replace("Academica-2-2026", "de-cursos")
    cliente.post("/scraping/periodo", headers=H, json={"url_pdf": otra})
    e = esperar(cliente, "periodo")
    assert e["estado"] == "error" and "indicá el año y el semestre" in e["mensaje"]
    cliente.post("/scraping/periodo", headers=H, json={"url_pdf": otra, "anio": 2025, "semestre": 2})
    assert esperar(cliente, "periodo")["estado"] == "ok"
    assert "2025-2" in [p["id"] for p in cliente.get("/oferta/periodos").json()]


def test_importacion_cortada_por_un_reinicio(cliente, red_falsa):
    from api import scraping
    scraping._guardar_estado("periodo", estado="en_curso", mensaje=None)
    e = cliente.get("/scraping/estado").json()["periodo"]
    assert e["estado"] == "error" and "reinició" in e["mensaje"]


def test_periodo_sin_pdf_informa_error(cliente, red_falsa):
    cliente.post("/scraping/periodo", headers=H, json={"url_periodo": "https://www.ungs.edu.ar/oferta"})
    e = esperar(cliente, "periodo")
    assert e["estado"] == "error" and "url_pdf" in e["mensaje"]


def test_inferir_periodo():
    from api.scraping import inferir_periodo
    assert inferir_periodo(PDF_URL) == (2026, 2)
    assert inferir_periodo("Oferta Académica - Primer Semestre 2027") == (2027, 1)


def test_un_json_nuevo_se_carga_y_el_mismo_no_pisa_la_base(cliente, admin):
    """Correr un script a mano (o un git pull) cambia el archivo. Si es el mismo, queda lo que haya en la base."""
    import json

    from api import config, datos
    original = config.PERIODO_JSON.read_text(encoding="utf-8")
    try:
        config.PERIODO_JSON.write_text(json.dumps(json.loads(original)[:3]), encoding="utf-8")
        datos.preparar()
        datos._memoria["revisado"] = 0.0
        assert len(cliente.get("/oferta").json()) <= 3
    finally:
        config.PERIODO_JSON.write_text(original, encoding="utf-8")
        datos.preparar()
        datos._memoria["revisado"] = 0.0
    completa = len(cliente.get("/oferta").json())
    assert completa > 3
    with datos.cambiar() as con:
        datos.guardar_oferta(con, json.loads(original)[:5], {"anio": 2026, "semestre": 2})
    datos._vistos.clear()           # como si se reiniciara
    datos.preparar()
    assert len(cliente.get("/oferta").json()) < completa
    with datos.cambiar() as con:
        datos.guardar_oferta(con, json.loads(original), {"anio": 2026, "semestre": 2})
