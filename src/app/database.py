from sqlalchemy import create_engine, event, inspect
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import config


class Base(DeclarativeBase):
    pass


def crear_engine(url: str | None = None):
    url = url or config.DATABASE_URL
    if url.startswith("sqlite"):
        engine = create_engine(url, connect_args={"check_same_thread": False})

        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _):  # SQLite no valida FKs por defecto
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

        return engine
    # Postgres (Supabase / Neon): pool chico, el plan gratuito limita las conexiones.
    # pool_pre_ping recupera las conexiones que el pooler cerró por inactividad.
    return create_engine(url, pool_pre_ping=True, pool_size=3, max_overflow=4, pool_recycle=300)


engine = crear_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def preparar_base(eng=None):
    """SQLite: crea las tablas desde los modelos. Postgres: verifica que existan
    (se crean con los scripts SQL: python src/db/db.py)."""
    from . import models  # noqa: F401  (registra los modelos)

    eng = eng or engine
    if eng.dialect.name == "sqlite":
        Base.metadata.create_all(eng)
        return
    faltan = {t for t in Base.metadata.tables} - set(inspect(eng).get_table_names(schema="public"))
    if faltan:
        raise RuntimeError(
            f"Faltan tablas en la base ({', '.join(sorted(faltan))}). "
            "Crealas con: python src/db/db.py   (o --local si no es Supabase)"
        )
