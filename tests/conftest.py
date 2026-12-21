"""Los tests usan una carpeta de datos temporal generada con los propios scripts
(tests/fixtures/generar_datos_ejemplo.py), así nunca tocan src/data."""
import os
import sys
import tempfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
DATOS = Path(tempfile.mkdtemp(prefix="rutas-test-"))

# Antes de importar la API: config lee estas variables al cargarse
os.environ["DATA_DIR"] = str(DATOS)
os.environ["CARRERAS_FILENAME"] = str(DATOS / "carreras.json")
os.environ["PERIODO_CON_MATERIAS_FILENAME"] = str(DATOS / "periodo_con_materias.json")
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "tests" / "fixtures"))

from generar_datos_ejemplo import generar  # noqa: E402

generar(DATOS)


@pytest.fixture(scope="session")
def cliente():
    from fastapi.testclient import TestClient

    from api.main import app
    return TestClient(app)


@pytest.fixture(scope="session")
def datos_dir():
    return DATOS


PENDIENTES_LAUTARO = [
    "Proyecto Profesional II", "Bases de Datos II", "Informática y Sociedad", "Ingeniería de Software II",
    "Probabilidad y Estadística", "Sistemas Operativos y Redes II", "Práctica Profesional Supervisada",
    "Taller de Tesina de Licenciatura", "Gestión de Proyectos", "Modelado y Optimización",
]


@pytest.fixture(scope="session")
def aprobadas_lautaro(cliente):
    mats = cliente.get("/carreras/licenciatura-en-sistemas/materias").json()
    return [m["id"] for m in mats if m["nombre"] not in PENDIENTES_LAUTARO]
