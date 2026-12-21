"""El scraping usa los scripts reales; acá se reemplaza solo la red (requests.get)."""
import time

import pytest

from pagina_sistemas import html

LISTADO = """<main><article class="post"><a href="/carrera/licenciatura-en-sistemas">Licenciatura en Sistemas</a></article>
<article class="post"><a href="/carrera/tecnicatura-universitaria-en-informatica">Tecnicatura Universitaria en Informática</a></article></main>"""


class Resp:
    def __init__(self, texto: str):
        self.text = texto
        self.content = texto.encode()

    def raise_for_status(self):
        pass


@pytest.fixture
def red_falsa(monkeypatch):
    import requests

    def get(url, *a, **k):
        if url.endswith("/carreras"):
            return Resp(LISTADO)
        if "licenciatura-en-sistemas" in url:
            return Resp(html())
        raise requests.exceptions.ConnectionError(f"sin red en tests: {url}")

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setenv("DELAY_BETWEEN_CAREERS", "0")


def esperar(cliente, tipo, segundos=20):
    fin = time.time() + segundos
    while time.time() < fin:
        e = cliente.get("/scraping/estado").json().get(tipo, {})
        if e.get("estado") in ("ok", "error"):
            return e
        time.sleep(0.2)
    raise AssertionError("el scraping no terminó")


def test_scraping_carreras_con_los_scripts(cliente, red_falsa):
    r = cliente.post("/scraping/carreras", json={"filtro": "sistemas",
                                                 "url_carreras": "https://www.ungs.edu.ar/carreras"})
    assert r.status_code == 202
    e = esperar(cliente, "carreras")
    assert e["estado"] == "ok", e
    assert "37 materias, 2 itinerarios" in e["log"]       # salida del propio script
    assert cliente.get("/carreras/licenciatura-en-sistemas").json()["titulo"] == "Licenciado/a en Sistemas"


def test_scraping_periodo_sin_pdf_informa_error(cliente, red_falsa):
    cliente.post("/scraping/periodo", json={"url_periodo": "https://www.ungs.edu.ar/oferta"})
    e = esperar(cliente, "periodo")
    assert e["estado"] == "error" and "url_pdf" in e["mensaje"]


def test_inferir_periodo():
    from api.scraping import inferir_periodo
    assert inferir_periodo("https://x/wp-content/uploads/2026/07/Oferta-Academica-2-2026-v03.pdf") == (2026, 2)
    assert inferir_periodo("Oferta Académica - Primer Semestre 2027") == (2027, 1)
