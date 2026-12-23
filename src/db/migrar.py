"""Pone al día las bases creadas con una versión anterior. Se llama sola al conectar (ver db.py) y no pierde datos."""
from __future__ import annotations

from sqlalchemy import Engine, delete, insert, inspect, select, text

from api import config
from db import tablas as t


def actualizar(motor: Engine) -> None:
    with motor.connect().execution_options(escribe=True) as con, con.begin():
        ver = inspect(con)
        columnas = {x: {c["name"] for c in ver.get_columns(x)} for x in ver.get_table_names()}
        if "admin" not in columnas.get("usuario", {"admin"}):
            con.execute(text("ALTER TABLE usuario ADD COLUMN admin BOOLEAN"))
        if "periodo_id" not in columnas.get("actividad", {"periodo_id"}):
            _separar_por_periodo(con, columnas)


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
    t.metadata.create_all(con)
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
