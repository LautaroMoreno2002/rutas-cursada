"""
Crea la base de datos de rutas-cursada en PostgreSQL (Supabase).

Uso (desde cualquier carpeta):
    python src/db/db.py            # crea todo: 01 → 05
    python src/db/db.py --reset    # borra todo y lo vuelve a crear
    python src/db/db.py --local    # sin 04_seguridad.sql (Postgres local, sin Supabase)

Conexión (en el .env de la raíz del proyecto):
    DATABASE_URL=postgresql://postgres.xxxx:CONTRASEÑA@aws-0-sa-east-1.pooler.supabase.com:5432/postgres
o, si no está DATABASE_URL, las variables sueltas:
    DB_HOST, DB_NAME, DB_USER, DB_PASSWORD, DB_PORT
"""

import argparse
import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

CARPETA_SQL = Path(__file__).resolve().parent / "sql"
RAIZ_PROYECTO = Path(__file__).resolve().parents[2]

SCRIPT_RESET = "00_borrar_todo.sql"
SCRIPTS = ["01_tablas.sql", "02_claves.sql", "03_indices.sql", "04_seguridad.sql", "05_alumnos.sql"]
SCRIPT_SOLO_SUPABASE = "04_seguridad.sql"

load_dotenv(RAIZ_PROYECTO / ".env")


def get_db_connection():
    url = os.getenv("DATABASE_URL")
    if url:
        # SQLAlchemy usa "postgresql+psycopg2://"; psycopg2 solo entiende "postgresql://"
        return psycopg2.connect(url.replace("postgresql+psycopg2://", "postgresql://", 1))
    return psycopg2.connect(
        host=os.getenv("DB_HOST"),
        dbname=os.getenv("DB_NAME", "postgres"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        port=os.getenv("DB_PORT", "5432"),
    )


def ejecutar_scripts(nombres):
    """
    Ejecuta los scripts en orden dentro de UNA transacción:
    si alguno falla, no queda nada a medio crear.
    """
    conn = get_db_connection()
    try:
        with conn:  # commit si todo sale bien, rollback si hay error
            with conn.cursor() as cur:
                for nombre in nombres:
                    print(f"▶ {nombre}")
                    cur.execute((CARPETA_SQL / nombre).read_text(encoding="utf-8"))
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Crea la base de datos de rutas-cursada.")
    parser.add_argument("--reset", action="store_true",
                        help="borra todas las tablas antes de crearlas (se pierden los datos)")
    parser.add_argument("--local", action="store_true",
                        help="no ejecuta 04_seguridad.sql (los roles anon/authenticated son de Supabase)")
    args = parser.parse_args()

    scripts = [s for s in SCRIPTS if not (args.local and s == SCRIPT_SOLO_SUPABASE)]
    if args.reset:
        scripts.insert(0, SCRIPT_RESET)

    try:
        ejecutar_scripts(scripts)
    except psycopg2.Error as e:
        sys.exit(f"❌ Error al crear la base (no se aplicó ningún cambio):\n{e}")

    print("✅ Base de datos creada correctamente")


if __name__ == "__main__":
    main()
