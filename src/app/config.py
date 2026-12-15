"""Configuración de la API, leída del .env de la raíz del proyecto (el mismo que usan
los scrapers y src/db/db.py)."""
import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

SRC_DIR = Path(__file__).resolve().parent.parent
RAIZ_PROYECTO = SRC_DIR.parent
load_dotenv(RAIZ_PROYECTO / ".env")

DATA_DIR = Path(os.getenv("DATA_DIR", RAIZ_PROYECTO / "data"))


def _database_url() -> str:
    """
    1. DATABASE_URL (Supabase, Neon, Render...): postgresql://usuario:clave@host:5432/postgres
    2. Variables sueltas DB_HOST, DB_USER, DB_PASSWORD, DB_NAME, DB_PORT (Postgres local)
    3. Nada configurado: SQLite en data/rutas_cursada.db (modo demo, sin instalar nada)
    """
    url = os.getenv("DATABASE_URL", "").strip()
    if url:
        # Algunos proveedores dan "postgres://"; SQLAlchemy necesita el driver explícito
        for prefijo in ("postgres://", "postgresql://"):
            if url.startswith(prefijo):
                return "postgresql+psycopg2://" + url[len(prefijo):]
        return url
    host = os.getenv("DB_HOST", "").strip()
    if host:
        user = quote_plus(os.getenv("DB_USER", "postgres"))
        pwd = quote_plus(os.getenv("DB_PASSWORD", ""))
        port = os.getenv("DB_PORT", "5432")
        name = os.getenv("DB_NAME", "postgres")
        return f"postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{name}"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{DATA_DIR / 'rutas_cursada.db'}"


DATABASE_URL = _database_url()
ES_SQLITE = DATABASE_URL.startswith("sqlite")
JWT_SECRET = os.getenv("JWT_SECRET", "cambiar-este-secreto-en-produccion")
JWT_EXP_HORAS = int(os.getenv("JWT_EXP_HORAS", "72"))
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
CORS_ORIGINS = [
    o if o.startswith("http") else f"https://{o}"  # admite "rutas-cursada.onrender.com" sin https://
    for o in (x.strip().rstrip("/") for x in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","))
    if o
]
