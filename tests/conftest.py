"""Los tests usan una carpeta de datos temporal generada con los propios scripts
(tests/fixtures/generar_datos_ejemplo.py), así nunca tocan src/data.

Usan SQLite. Para probar con otra base (se borra todo lo que tenga):
    TEST_DATABASE_URL=mysql://usuario:clave@localhost/pruebas python -m pytest"""
import os
import sys
import tempfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
DATOS = Path(tempfile.mkdtemp(prefix="rutas-test-"))

# Antes de importar la API: config lee estas variables al cargarse
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "")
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
    from db import db
    from db.tablas import metadata
    metadata.drop_all(db.motor())
    metadata.create_all(db.motor())
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin(monkeypatch):
    """Header de administración, con el token configurado."""
    monkeypatch.setenv("ADMIN_TOKEN", "token-de-prueba")
    return {"X-Admin-Token": "token-de-prueba"}


@pytest.fixture
def otros_periodos(cliente):
    """guardar(anio, semestre, crudas=None): guarda la oferta de otro período, por defecto la misma. Al final se borran."""
    import json

    from sqlalchemy import delete

    from api import datos
    from db import tablas as t

    def guardar(anio, semestre, crudas=None):
        with datos.cambiar() as con:
            datos.guardar_oferta(con, crudas or json.loads((DATOS / "periodo_con_materias.json").read_text(encoding="utf-8")),
                                 {"anio": anio, "semestre": semestre})

    yield guardar
    with datos.cambiar() as con:
        con.execute(delete(t.periodo).where(t.periodo.c.id != "2026-2"))
        assert datos.poner_vigente(con, "2026-2")


PENDIENTES_LAUTARO = [
    "Proyecto Profesional II", "Bases de Datos II", "Informática y Sociedad", "Ingeniería de Software II",
    "Probabilidad y Estadística", "Sistemas Operativos y Redes II", "Práctica Profesional Supervisada",
    "Taller de Tesina de Licenciatura", "Gestión de Proyectos", "Modelado y Optimización",
]


@pytest.fixture(scope="session")
def aprobadas_lautaro(cliente):
    mats = cliente.get("/carreras/licenciatura-en-sistemas/materias").json()
    return [m["id"] for m in mats if m["nombre"] not in PENDIENTES_LAUTARO]
