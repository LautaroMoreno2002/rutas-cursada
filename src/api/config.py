"""Configuración de la API, leída del .env (mismas variables que usan los scripts)."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

SRC = Path(__file__).resolve().parents[1]          # .../src
RAIZ = SRC.parent
load_dotenv(RAIZ / ".env")
load_dotenv(SRC / ".env")


def _ruta(variable: str, defecto: str) -> Path:
    """Los scripts usan rutas relativas (ej. 'data/carreras.json') que se
    resuelven desde src/. La API hace lo mismo, sin importar desde dónde se ejecute."""
    valor = Path(os.getenv(variable) or defecto)
    return valor if valor.is_absolute() else SRC / valor


DATA_DIR = _ruta("DATA_DIR", "data")

# Archivos que generan los scripts de src/scrapper
CARRERAS_JSON = _ruta("CARRERAS_FILENAME", "data/carreras.json")
PERIODO_JSON = _ruta("PERIODO_CON_MATERIAS_FILENAME", "data/periodo_con_materias.json")

# Archivos propios de la API (datos que se guardan)
PERIODO_META_JSON = DATA_DIR / "periodo_meta.json"
USUARIOS_DIR = DATA_DIR / "usuarios"
RESENAS_JSON = DATA_DIR / "resenas.json"
SCRAPING_ESTADO_JSON = DATA_DIR / "scraping_estado.json"

SCRAPPER_DIR = SRC / "scrapper"

# Token para los endpoints de administración (scraping). Si no está definido, esos
# endpoints responden 503: así nunca quedan abiertos por olvido.
def admin_token() -> str:
    return os.getenv("ADMIN_TOKEN", "")
