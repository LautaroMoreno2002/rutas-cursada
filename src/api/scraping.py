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
import os
import re
import sys
import threading
import traceback
from datetime import datetime, timezone
from urllib.parse import urljoin

from api import almacen, config
from api.datos import id_carrera
from api.normalizacion import clave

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
    def aplicar(estado):
        estado = estado or {}
        estado[tipo] = {**estado.get(tipo, {}), **campos}
        return estado
    almacen.actualizar(config.SCRAPING_ESTADO_JSON, aplicar, defecto={})


def estado() -> dict:
    est = almacen.leer(config.SCRAPING_ESTADO_JSON, {}) or {}
    for tipo, hilo in list(_en_curso.items()):
        if hilo.is_alive() and tipo in est:
            buf = _stdout.buffers.get(hilo.ident)
            if buf:
                est[tipo]["log"] = buf.getvalue()[-6000:]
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
            _guardar_estado(tipo, estado="en_curso", inicio=_ahora(), fin=None, mensaje=None, log="")
            try:
                mensaje = funcion(*args)
                _guardar_estado(tipo, estado="ok", fin=_ahora(), mensaje=mensaje, log=buf.getvalue()[-6000:])
            except BaseException as e:  # incluye sys.exit() de los scripts
                detalle = f"{type(e).__name__}: {e}"
                _guardar_estado(tipo, estado="error", fin=_ahora(), mensaje=detalle,
                                log=(buf.getvalue() + "\n" + traceback.format_exc())[-6000:])
            finally:
                _stdout.buffers.pop(threading.get_ident(), None)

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
                         "no se modificó carreras.json. ¿Cambió el HTML de la UNGS?")

    def combinar(actuales):
        por_id = {id_carrera(c): c for c in (actuales or [])}
        for c in buenas:
            por_id[id_carrera(c)] = c
        for c in nuevas:  # las fallidas solo se agregan si no había nada antes
            por_id.setdefault(id_carrera(c), c)
        return list(por_id.values())

    total = almacen.actualizar(config.CARRERAS_JSON, combinar, defecto=[])
    msg = f"{len(buenas)} carrera(s) actualizadas; {len(total)} en total en {config.CARRERAS_JSON.name}"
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


def trabajo_periodo(url_pdf: str | None = None, url_periodo: str | None = None,
                    anio: int | None = None, semestre: int | None = None, forzar: bool = False) -> str:
    ext = cargar_script("extractor-periodo")
    lector = cargar_script("leer-periodo")
    pdf = config.DATA_DIR / "periodo.pdf"
    xlsx = config.DATA_DIR / "periodo.xlsx"
    temporal = config.DATA_DIR / "periodo_con_materias.nuevo.json"
    # Rutas absolutas para que los scripts escriban en src/data aunque la API corra desde otra carpeta.
    # leer-periodo.py escribe primero en un temporal: periodo_con_materias.json solo se
    # reemplaza si el resultado es válido.
    ext.PERIODO_EXCEL_FILENAME = lector.PERIODO_EXCEL_FILENAME = str(xlsx)
    lector.PERIODO_CON_MATERIAS_FILENAME = str(temporal)

    if not url_pdf:
        pagina = url_periodo or ext.URL_PERIODO
        if not pagina:
            raise ValueError("Falta URL_PERIODO en el .env (o pasá url_pdf en el pedido)")
        url_pdf = ext.extraer_periodo(pagina) or buscar_pdf_semestral(pagina)
        if not url_pdf:
            raise ValueError("No se encontró el PDF de la oferta en la página. Pasalo con url_pdf.")
    print(f"📄 Usando {url_pdf}")
    os.makedirs(config.DATA_DIR, exist_ok=True)
    ext.descargar_pdf(url_pdf, str(pdf))
    if not pdf.exists() or pdf.stat().st_size == 0:
        raise ValueError(f"No se pudo descargar el PDF: {url_pdf}")

    meta_anterior = almacen.leer(config.PERIODO_META_JSON, {}) or {}
    huella = _sha256(pdf)
    if not forzar and huella == meta_anterior.get("sha256") and config.PERIODO_JSON.exists():
        return "El PDF no cambió desde la última vez: no se reprocesó (usá forzar=true para hacerlo igual)"

    ext.convertir_pdf_a_xlsx(str(pdf))
    if temporal.exists():
        temporal.unlink()
    lector.leer_periodo()
    nuevas = almacen.leer(temporal, []) or []
    anteriores = almacen.leer(config.PERIODO_JSON, []) or []
    try:
        if not nuevas:
            raise ValueError("El PDF no produjo ninguna actividad: se conserva la oferta anterior")
        if not forzar and anteriores and len(nuevas) < MINIMO_RELATIVO * len(anteriores):
            raise ValueError(f"La oferta nueva tiene {len(nuevas)} actividades contra {len(anteriores)} de la "
                             "anterior: parece incompleta y no se reemplazó (usá forzar=true si es correcta)")
        os.replace(temporal, config.PERIODO_JSON)
    finally:
        if temporal.exists():
            temporal.unlink()

    a, s = inferir_periodo(url_pdf)
    meta = {"anio": anio or a or None, "semestre": semestre or s or None, "url_pdf": url_pdf,
            "sha256": huella, "actualizado_en": _ahora()}
    almacen.escribir(config.PERIODO_META_JSON, meta)
    return f"{len(nuevas)} actividades guardadas en {config.PERIODO_JSON.name} (período {meta['anio']}-{meta['semestre']})"
