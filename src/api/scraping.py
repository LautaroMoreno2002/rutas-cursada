"""
Ejecuta los scripts de src/scrapper desde la API, en segundo plano.

No se reescriben los scripts: se importan (tienen guiones en el nombre, por eso
se cargan con importlib) y se llaman sus funciones:

  extractor-carreras.py  -> scrapear_carreras(), scrapear_carrera()
  extractor-periodo.py   -> extraer_periodo(), descargar_pdf(), convertir_pdf_a_xlsx()
  leer-periodo.py        -> leer_periodo()

La salida (print) de cada script se guarda en el estado del trabajo, que se
consulta con GET /scraping/estado.
"""
from __future__ import annotations

import importlib.util
import io
import json
import re
import sys
import tempfile
import threading
import traceback
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

from api import config, datos
from api.normalizacion import clave
from db import db

_en_curso: dict[str, threading.Thread] = {}
_lock = threading.Lock()


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def cargar_script(nombre: str):
    """Importa src/scrapper/<nombre>.py como módulo."""
    ruta = config.SCRAPPER_DIR / f"{nombre}.py"
    spec = importlib.util.spec_from_file_location(nombre.replace("-", "_"), ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


# ------------------------------------------------------------------ #
# Salida de los scripts -> log del trabajo
# ------------------------------------------------------------------ #
class _StdoutPorHilo(io.TextIOBase):
    """Redirige lo que imprime el hilo de scraping a su buffer y deja intacto el resto."""

    def __init__(self, original):
        self.original = original
        self.buffers: dict[int, io.StringIO] = {}

    def write(self, s):
        buf = self.buffers.get(threading.get_ident())
        return (buf or self.original).write(s)

    def flush(self):
        self.original.flush()


_stdout = _StdoutPorHilo(sys.stdout)


def _guardar_estado(tipo: str, **campos):
    with db.escribir() as con:
        datos.guardar_dato(con, f"scraping:{tipo}", {**datos.leer_dato(f"scraping:{tipo}", {}, con), **campos})


def estado() -> dict:
    with _lock:
        vivos = {tipo for tipo, hilo in _en_curso.items() if hilo.is_alive()}
    est = {tipo: e for tipo in ("carreras", "periodo") if (e := datos.leer_dato(f"scraping:{tipo}"))}
    for tipo, hilo in list(_en_curso.items()):
        if hilo.is_alive() and tipo in est:
            buf = _stdout.buffers.get(hilo.ident)
            if buf:
                est[tipo]["log"] = buf.getvalue()[-6000:]
    for tipo, e in est.items():
        if e["estado"] == "en_curso" and tipo not in vivos:
            e.update(estado="error", mensaje="Se cortó porque el servidor se reinició. Probá de nuevo")
    return est


def lanzar(tipo: str, funcion, *args) -> bool:
    """Corre `funcion` en un hilo. Devuelve False si ya hay uno del mismo tipo."""
    with _lock:
        hilo = _en_curso.get(tipo)
        if hilo and hilo.is_alive():
            return False
        if sys.stdout is not _stdout:
            _stdout.original = sys.stdout
            sys.stdout = _stdout

        def correr():
            buf = io.StringIO()
            _stdout.buffers[threading.get_ident()] = buf
            try:
                mensaje = funcion(*args)
                _guardar_estado(tipo, estado="ok", fin=_ahora(), mensaje=mensaje, log=buf.getvalue()[-6000:])
            except BaseException as e:  # incluye sys.exit() de los scripts
                detalle = str(e) if isinstance(e, ValueError) else f"{type(e).__name__}: {e}"
                _guardar_estado(tipo, estado="error", fin=_ahora(), mensaje=detalle,
                                log=(buf.getvalue() + "\n" + traceback.format_exc())[-6000:])
            finally:
                _stdout.buffers.pop(threading.get_ident(), None)

        _guardar_estado(tipo, estado="en_curso", inicio=_ahora(), fin=None, mensaje=None, log="")
        hilo = threading.Thread(target=correr, name=f"scraping-{tipo}", daemon=True)
        _en_curso[tipo] = hilo
        hilo.start()
        return True


# ------------------------------------------------------------------ #
# Trabajos
# ------------------------------------------------------------------ #
def trabajo_carreras(filtro: str | None = None, url_carreras: str | None = None) -> str:
    mod = cargar_script("extractor-carreras")
    url = url_carreras or mod.URL_CARRERAS
    if not url:
        raise ValueError("Falta URL_CARRERAS en el .env (o pasala en el pedido)")
    if not mod.URL_BASE:
        mod.URL_BASE = url
    listado = mod.scrapear_carreras(url)
    if filtro:
        f = clave(filtro)
        listado = [c for c in listado if f in clave(c["carrera"]) or f in clave(c["url_plan_estudios"])]
    if not listado:
        raise ValueError(f"No se encontraron carreras{f' para {filtro!r}' if filtro else ''}")
    nuevas = mod.scrapear_carrera(listado)

    # No se pisan datos buenos: una carrera que vino con error o sin plan de estudios
    # conserva la versión anterior (si la había).
    def valida(c):
        return bool(c.get("plan_estudios")) and not str(c.get("titulo_oficial", "")).lower().startswith("error")

    buenas = [c for c in nuevas if valida(c)]
    fallidas = [c.get("carrera", "?") for c in nuevas if not valida(c)]
    if not buenas:
        raise ValueError(f"Ninguna carrera trajo plan de estudios ({len(nuevas)} intentadas): "
                         "no se modificó nada. ¿Cambió el HTML de la UNGS?")
    with datos.cambiar() as con:
        datos.guardar_carreras(con, buenas)
        datos.guardar_carreras(con, nuevas, solo_si_falta=True)     # las fallidas, solo si no había nada antes
    msg = f"{len(buenas)} carrera(s) actualizadas; {len(datos.carreras())} en total"
    if fallidas:
        msg += f". Sin cambios por error en: {', '.join(fallidas)}"
    return msg


_DESCARTE_PDF = ("mesa", "examen", "intensiv", "verano", "invierno")


def buscar_pdf_semestral(url_pagina: str) -> str | None:
    """Alternativa a extraer_periodo(): busca un PDF de oferta que no sea intensivo ni mesas."""
    import requests
    from bs4 import BeautifulSoup

    try:
        html = requests.get(url_pagina, timeout=15).text
    except requests.exceptions.RequestException as e:
        print(f"No se pudo leer {url_pagina}: {e}")
        return None
    soup = BeautifulSoup(html, "html.parser")
    candidatos = []
    for a in soup.find_all("a", href=re.compile(r"\.pdf($|\?)", re.I)):
        url = urljoin(url_pagina, a["href"])
        nombre = clave(url.rsplit("/", 1)[-1].replace("-", " "))
        if "oferta" in nombre and not any(p in nombre for p in _DESCARTE_PDF):
            candidatos.append(url)
    return sorted(candidatos, key=lambda u: inferir_periodo(u), reverse=True)[0] if candidatos else None


def inferir_periodo(texto: str) -> tuple[int, int]:
    """'Oferta-Academica-2-2026-v03.pdf' -> (2026, 2)."""
    t = clave(texto.replace("-", " ").replace("_", " "))
    m = re.search(r"(primer|segundo|1|2)\s*(?:er|do)?\s*semestre\s*(?:de\s*)?(\d{4})", t)
    if m:
        return int(m.group(2)), 1 if m.group(1) in ("primer", "1") else 2
    m = re.search(r"academica\s+([12])\s+(\d{4})", t)
    return (int(m.group(2)), int(m.group(1))) if m else (0, 0)


def _sha256(ruta) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 16), b""):
            h.update(bloque)
    return h.hexdigest()


# Si la oferta nueva trae menos de esta fracción de actividades que la anterior, se
# considera sospechosa (PDF incompleto o mal leído) y no se reemplaza, salvo forzar=True.
MINIMO_RELATIVO = 0.5
PAGINA_UNGS = "https://www.ungs.edu.ar/estudiar-en-la-ungs/inscripciones/oferta-academica-mesas-de-examen"


def trabajo_periodo(url_pdf: str | None = None, url_periodo: str | None = None,
                    anio: int | None = None, semestre: int | None = None, forzar: bool = False) -> str:
    with tempfile.TemporaryDirectory(prefix="oferta-") as carpeta:      # los archivos intermedios no se guardan
        return _procesar_periodo(Path(carpeta), url_pdf, url_periodo, anio, semestre, forzar)


def _procesar_periodo(carpeta: Path, url_pdf, url_periodo, anio, semestre, forzar) -> str:
    try:
        ext = cargar_script("extractor-periodo")
        lector = cargar_script("leer-periodo")
    except ModuleNotFoundError as e:
        raise ValueError(f"Falta {e.name}: para leer el PDF hay que instalar requirements-dev.txt") from e
    pdf, xlsx, temporal = carpeta / "periodo.pdf", carpeta / "periodo.xlsx", carpeta / "oferta.json"
    ext.PERIODO_EXCEL_FILENAME = lector.PERIODO_EXCEL_FILENAME = str(xlsx)
    lector.PERIODO_CON_MATERIAS_FILENAME = str(temporal)

    if not url_pdf:
        pagina = url_periodo or ext.URL_PERIODO or PAGINA_UNGS
        url_pdf = ext.extraer_periodo(pagina) or buscar_pdf_semestral(pagina)
        if not url_pdf:
            raise ValueError("No se encontró el PDF de la oferta en la página de la UNGS: indicá su dirección (url_pdf)")
    a, s = inferir_periodo(url_pdf)
    anio, semestre = anio or a, semestre or s
    if not anio or not semestre:
        raise ValueError("El nombre del PDF no dice de qué período es: indicá el año y el semestre")
    print(f"📄 Usando {url_pdf}")
    ext.descargar_pdf(url_pdf, str(pdf))
    if not pdf.exists() or pdf.stat().st_size == 0:
        raise ValueError(f"No se pudo descargar el PDF: {url_pdf}")

    # se compara con lo que ya había de ese período; si es nuevo, con el vigente
    guardado = next((p for p in datos.periodos() if p["id"] == datos.id_periodo(anio, semestre)), {})
    huella, anteriores = _sha256(pdf), len(datos.oferta(guardado.get("id")))
    if not forzar and anteriores and huella == guardado.get("sha256"):
        return "El PDF no cambió desde la última vez: no se reprocesó (usá forzar=true para hacerlo igual)"

    ext.convertir_pdf_a_xlsx(str(pdf))
    lector.leer_periodo()
    nuevas = json.loads(temporal.read_text(encoding="utf-8")) if temporal.exists() else []
    if not nuevas:
        raise ValueError("El PDF no produjo ninguna actividad: se conserva la oferta anterior")
    if not forzar and len(nuevas) < MINIMO_RELATIVO * anteriores:
        raise ValueError(f"La oferta nueva tiene {len(nuevas)} actividades contra {anteriores} de la "
                         "anterior: parece incompleta y no se reemplazó (usá forzar=true si es correcta)")

    with datos.cambiar() as con:
        n = datos.guardar_oferta(con, nuevas, {"anio": anio, "semestre": semestre, "url_pdf": url_pdf, "sha256": huella,
                                               "actualizado_en": _ahora()})
    vigente = datos.periodo_actual()
    return (f"{n} actividades guardadas del {semestre}° semestre {anio}. "
            f"El período vigente es el {vigente['semestre']}° semestre {vigente['anio']}.")
