"""
Conexión a la base de datos.

La base se elige con una sola variable, DATABASE_URL (en el .env o en el panel del hosting):

    (vacía)                                              SQLite: un archivo, src/data/rutas.db. No hay que instalar nada
    mysql://usuario:clave@localhost:3306/rutas_cursada   MySQL / MariaDB
    postgresql://usuario:clave@servidor/base             PostgreSQL (Neon, Render, Supabase...)

Las tablas se crean solas la primera vez que se usa. Desde la raíz del repo:

    python src/db/db.py                  muestra qué base se usa y cuántas filas tiene cada tabla
    python src/db/db.py copiar <url>     copia todo a otra base vacía (para mudarse de un lugar a otro)

Uso:
    with db.leer() as con:      con.execute(select(...))
    with db.escribir() as con:  con.execute(insert(...))      # guarda todo al salir, o nada si hay un error
"""
from __future__ import annotations

import os
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

if __name__ == "__main__":      # python src/db/db.py
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import Engine, create_engine, event, func, insert, inspect, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DatabaseError, NoSuchTableError

from api import config
from db import migrar
from db.tablas import metadata

DRIVERS = {"mysql": "mysql+pymysql", "mariadb": "mysql+pymysql", "postgres": "postgresql+psycopg", "postgresql": "postgresql+psycopg"}

_motor: Engine | None = None
_lock = threading.Lock()


def url_base():
    texto = os.getenv("DATABASE_URL", "").strip()
    if not texto:
        if os.getenv("VERCEL"):
            raise RuntimeError("Falta DATABASE_URL: en Vercel no se pueden guardar archivos, hace falta una base PostgreSQL o MySQL")
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        return make_url(f"sqlite:///{(config.DATA_DIR / 'rutas.db').as_posix()}")
    url = make_url(texto)
    return url.set(drivername=DRIVERS.get(url.drivername, url.drivername))


def conectar(url) -> Engine:
    """Conecta y deja las tablas al día."""
    url = make_url(url)
    tipo = url.get_backend_name()
    if tipo == "sqlite":
        motor = create_engine(url, connect_args={"timeout": 30})

        @event.listens_for(motor, "connect")
        def _preparar(con, _):
            con.isolation_level = None      # las transacciones las abre _empezar
            con.execute("PRAGMA foreign_keys = ON")
            con.execute("PRAGMA journal_mode = WAL")

        @event.listens_for(motor, "begin")
        def _empezar(con):
            # Al escribir se reserva la base desde el principio: dos cambios a la vez no se pisan
            con.exec_driver_sql("BEGIN IMMEDIATE" if con.get_execution_options().get("escribe") else "BEGIN")
    else:
        # Pocas conexiones: alcanzan, y los planes gratis y los servidores chicos tienen un máximo bajo.
        # prepare_threshold: así funciona también con las direcciones "pooler" de Neon y Supabase
        opciones = {"prepare_threshold": None} if tipo == "postgresql" else {"charset": "utf8mb4"}
        motor = create_engine(url, connect_args=opciones, pool_size=3, max_overflow=4, pool_pre_ping=True, pool_recycle=280,
                              isolation_level="READ COMMITTED")
        motor.connect().close()         # si no se puede conectar, el error es este
    for quedan in range(9, -1, -1):
        try:
            migrar.actualizar(motor)
            metadata.create_all(motor)
            break
        except (DatabaseError, NoSuchTableError):      # otro proceso las está creando a la vez: enseguida van a estar
            if not quedan:
                raise
            time.sleep(0.3)
    return motor


def motor() -> Engine:
    global _motor
    if _motor is None:
        with _lock:
            if _motor is None:
                _motor = conectar(url_base())
    return _motor


@contextmanager
def leer(foto: bool = False):
    """Con `foto`, todas las consultas ven la base tal como estaba en la primera (SQLite siempre es así)."""
    with motor().connect() as con:
        if foto and con.dialect.name != "sqlite":
            con = con.execution_options(isolation_level="REPEATABLE READ")
        yield con


@contextmanager
def escribir():
    with motor().connect().execution_options(escribe=True) as con, con.begin():
        yield con


def copiar(destino: str) -> None:
    """Pasa todas las tablas a otra base, que tiene que estar vacía."""
    url = make_url(destino)
    nuevo = conectar(url.set(drivername=DRIVERS.get(url.drivername, url.drivername)))
    with leer() as origen, nuevo.begin() as con:
        if any(con.execute(select(func.count()).select_from(t)).scalar() for t in metadata.sorted_tables):
            sys.exit("La base de destino ya tiene datos: no se copió nada")
        for t in metadata.sorted_tables:
            filas = [dict(f) for f in origen.execute(select(t)).mappings()]
            for i in range(0, len(filas), 500):
                con.execute(insert(t), filas[i:i + 500])
            print(f"  {t.name:<16} {len(filas)}")


def resumen() -> None:
    from api import datos
    datos.preparar()
    print(f"Base: {motor().url.render_as_string(hide_password=True)}")
    with leer() as con:
        for t in inspect(motor()).get_table_names():
            if t in metadata.tables:
                print(f"  {t:<16} {con.execute(select(func.count()).select_from(metadata.tables[t])).scalar()}")


if __name__ == "__main__":
    from db import db       # el mismo módulo que usa la API, con una sola conexión
    if sys.argv[1:2] == ["copiar"] and len(sys.argv) == 3:
        db.copiar(sys.argv[2])
    elif len(sys.argv) == 1:
        db.resumen()
    else:
        sys.exit(__doc__)
