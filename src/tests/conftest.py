"""Los tests corren contra:
  * PostgreSQL, si se define TEST_DATABASE_URL (se crea el esquema con los scripts de
    src/db/sql/, igual que en Supabase). ⚠️ Esa base se BORRA: usá una de prueba.
  * SQLite en una carpeta temporal, si no (tablas creadas desde los modelos).
"""
import os
import sys
import tempfile
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent
_TMP = tempfile.mkdtemp(prefix="rutas_test_")
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{_TMP}/test.db"
os.environ["DATA_DIR"] = _TMP
os.environ["ADMIN_TOKEN"] = "secreto-admin"
os.environ["JWT_SECRET"] = "clave-de-prueba-suficientemente-larga-123"
sys.path.insert(0, str(SRC))

from sqlalchemy import text  # noqa: E402

from app.cli import DEMO  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.services.importador import cargar_json, importar_carreras, importar_oferta  # noqa: E402

ES_POSTGRES = engine.dialect.name == "postgresql"
SCRIPTS = ["00_borrar_todo.sql", "01_tablas.sql", "02_claves.sql", "03_indices.sql", "05_alumnos.sql"]


@pytest.fixture(scope="session", autouse=True)
def esquema():
    if ES_POSTGRES:
        with engine.begin() as conn:
            for nombre in SCRIPTS:
                conn.exec_driver_sql((SRC / "db" / "sql" / nombre).read_text(encoding="utf-8"))
    yield


@pytest.fixture()
def db():
    if ES_POSTGRES:
        tablas = ", ".join(f"public.{t}" for t in Base.metadata.tables)
        with engine.begin() as conn:
            conn.execute(text(f"TRUNCATE {tablas} RESTART IDENTITY CASCADE"))
    else:
        from app import models  # noqa: F401
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture()
def db_demo(db):
    importar_carreras(db, cargar_json(DEMO / "carreras.json"))
    for f in sorted(DEMO.glob("periodo_*.json")):
        importar_oferta(db, cargar_json(f))
    return db


@pytest.fixture()
def tmp_dir():
    return Path(tempfile.mkdtemp(dir=_TMP))
