"""Crea las tablas y pone al día las de una versión anterior, sin perder datos. Se llama sola al conectar (ver db.py)."""
from __future__ import annotations

from sqlalchemy import Engine, delete, insert, inspect, select, text

from api import config
from db import tablas as t

USUARIO_NUEVAS = {"admin": "BOOLEAN", "desactivado": "BOOLEAN", "clave_temporal": "BOOLEAN", "ultimo_ingreso": "VARCHAR(40)"}

# Si arrancan varios procesos a la vez, uno actualiza y los demás esperan (SQLite ya lo hace solo).
# PostgreSQL lo suelta al terminar la transacción. MySQL no: ahí cada cambio de tablas la termina
_NOMBRE = "LEFT(CONCAT('tablas ', DATABASE()), 64)"
_ESPERAR = {"mysql": f"SELECT GET_LOCK({_NOMBRE}, 60)", "postgresql": "SELECT pg_advisory_xact_lock(20262)"}


def actualizar(motor: Engine) -> None:
    base = motor.dialect.name
    with motor.connect().execution_options(escribe=True) as con:
        try:
            with con.begin():
                if base in _ESPERAR:
                    con.execute(text(_ESPERAR[base]))
                _al_dia(con)
        finally:
            if base == "mysql":
                con.execute(text(f"SELECT RELEASE_LOCK({_NOMBRE})"))


def _al_dia(con) -> None:
    ver = inspect(con)
    columnas = {x: {c["name"] for c in ver.get_columns(x)} for x in ver.get_table_names()}
    for nombre, tipo in USUARIO_NUEVAS.items():
        if nombre not in columnas.get("usuario", USUARIO_NUEVAS):
            con.execute(text(f"ALTER TABLE usuario ADD COLUMN {nombre} {tipo}"))
    if "periodo_id" not in columnas.get("actividad", {"periodo_id"}):
        _separar_por_periodo(con, columnas)
    t.metadata.create_all(con)


def _separar_por_periodo(con, existen) -> None:
    """Había lugar para una sola oferta, y el período estaba aparte, en `dato`. Rehace sus tablas con el período adentro."""
    tablas = [x for x in (t.actividad, t.comision, t.horario) if x.name in existen]
    filas = {x: [dict(f) for f in con.execute(select(*(c for c in x.c if c.name != "periodo_id"))).mappings()] for x in tablas}
    guardados = {f["clave"]: f["valor"] for f in con.execute(select(t.dato)).mappings()}
    archivos = [{"clave": k, "valor": guardados[k]} for r in (config.PERIODO_JSON, config.PERIODO_META_JSON)
                if (k := f"archivo:{r.name}") in guardados]

    # MySQL no puede deshacer un DROP. Si se cortara acá, sin estas filas la oferta se vuelve a cargar de los JSON
    con.execute(delete(t.dato).where(t.dato.c.clave.in_(["periodo", *(a["clave"] for a in archivos)])))
    for x in reversed(tablas):
        x.drop(con)
    t.metadata.create_all(con)          # con el período
    if not filas[t.actividad]:
        return
    from api.datos import id_periodo, periodo_deducido
    meta = guardados.get("periodo") or {}
    if not meta.get("anio") or not meta.get("semestre"):
        meta = {**meta, **periodo_deducido()}
    pid = id_periodo(meta["anio"], meta["semestre"])
    con.execute(insert(t.periodo).values(id=pid, vigente=True, **{k: meta.get(k) for k in (
        "anio", "semestre", "url_pdf", "sha256", "actualizado_en")}))
    for x in tablas:
        nuevas = [{**f, "periodo_id": pid} if "periodo_id" in x.c else f for f in filas[x]]
        for i in range(0, len(nuevas), 500):
            con.execute(insert(x), nuevas[i:i + 500])
    if archivos:
        con.execute(insert(t.dato), archivos)
