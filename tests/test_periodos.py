"""Varios períodos guardados y uno solo vigente. Quién los administra."""
import json
from itertools import count

import pytest
from sqlalchemy import create_engine, insert, inspect, select, text
from sqlalchemy.exc import IntegrityError

from conftest import DATOS
from db import db, migrar, tablas as t

SISTEMAS = "licenciatura-en-sistemas"
C = f"/carreras/{SISTEMAS}"
_n = count()


def crudas(horario=None):
    """La oferta de ejemplo. Con `horario`, todas las clases a esa hora."""
    res = json.loads((DATOS / "periodo_con_materias.json").read_text(encoding="utf-8"))
    for d in (d for a in res for c in a["comisiones"] for d in c["dias"] if horario):
        d["horario"] = horario
    return res


def vigentes(cliente):
    return [p["id"] for p in cliente.get("/oferta/periodos").json() if p["vigente"]]


@pytest.fixture
def cuenta(cliente):
    datos = {"nombre": "Ana", "email": f"periodos{next(_n)}@example.com", "clave": "clave-de-ana", "carreras": [SISTEMAS], "admin": True}
    r = cliente.post("/auth/registro", json=datos)
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}, datos["email"]


# ------------------------------------------------------------------ #
# Cuál es el vigente
# ------------------------------------------------------------------ #
def test_uno_anterior_se_guarda_y_uno_posterior_pasa_a_ser_el_vigente(cliente, otros_periodos):
    antes = cliente.get("/oferta").json()
    otros_periodos(2025, 2, crudas("08:00 a 09:59"))
    assert vigentes(cliente) == ["2026-2"] and cliente.get("/oferta").json() == antes
    otros_periodos(2027, 1, crudas()[:5])
    assert vigentes(cliente) == ["2027-1"] and len(cliente.get("/oferta").json()) < len(antes)
    assert cliente.get("/oferta", params={"periodo": "2026-2"}).json() == antes            # el que era vigente queda guardado
    assert [p["id"] for p in cliente.get("/oferta/periodos").json()] == ["2027-1", "2026-2", "2025-2"]
    otros_periodos(2026, 2, crudas())                                                      # corregir uno viejo no lo hace vigente
    assert vigentes(cliente) == ["2027-1"]


def test_la_base_no_admite_dos_vigentes(cliente, otros_periodos):
    otros_periodos(2025, 2)
    with pytest.raises(IntegrityError), db.escribir() as con:
        con.execute(t.periodo.update().values(vigente=True))


def test_elegir_el_vigente(cliente, admin, otros_periodos):
    otros_periodos(2025, 1, crudas("08:00 a 09:59"))
    assert cliente.put("/oferta/periodo", headers=admin, json={"anio": 2024, "semestre": 1}).status_code == 404
    assert vigentes(cliente) == ["2026-2"]
    r = cliente.put("/oferta/periodo", headers=admin, json={"anio": 2025, "semestre": 1})
    assert r.json()["id"] == "2025-1" and vigentes(cliente) == ["2025-1"]
    horas = {cl["inicio"] for a in cliente.get("/oferta").json() for c in a["comisiones"] for cl in c["clases"] if cl["inicio"]}
    assert horas == {"08:00"}


def test_consultar_uno_guardado(cliente, otros_periodos):
    otros_periodos(2026, 1, crudas("08:00 a 09:59"))
    of = cliente.get(f"{C}/oferta", params={"periodo": "2026-1"}).json()
    assert of["periodo"]["id"] == "2026-1" and {cl["inicio"] for m in of["materias"] for c in m["comisiones"]
                                                for cl in c["clases"] if cl["inicio"]} == {"08:00"}
    assert cliente.get(f"{C}/oferta").json()["periodo"]["id"] == "2026-2"
    assert cliente.get(f"{C}/oferta", params={"periodo": "2019-1"}).status_code == 404
    assert cliente.get(f"{C}/oferta", params={"periodo": "ayer"}).status_code == 422


# ------------------------------------------------------------------ #
# Las rutas usan siempre los horarios del vigente
# ------------------------------------------------------------------ #
def test_desde_2020_con_los_horarios_del_vigente(cliente, otros_periodos):
    from api import datos
    otros_periodos(2020, 1, crudas("08:00 a 09:59"))
    otros_periodos(2020, 2, crudas("08:00 a 09:59"))
    res = cliente.post(f"{C}/planificar", json={"preferencias": {"inicio_anio": 2020, "inicio_semestre": 1}}).json()
    assert res["periodo_oferta"] == {"anio": 2026, "semestre": 2}
    del_vigente = {(mid, c.clave) for mid, coms in datos.oferta_de_carrera(datos.carreras()[SISTEMAS]).items() for c in coms}
    for p in res["planes"]:
        assert (p["semestres"][0]["anio"], p["semestres"][0]["semestre"]) == (2020, 1) and not p["sin_ubicar"]
        puestas = {(m["id"], m["clave"]) for s in p["semestres"] for m in s["materias"] if not m["sin_horario"]}
        assert len(puestas) > 20 and puestas <= del_vigente
        assert {s["fuente_oferta"] for s in p["semestres"] if s["anio"] < 2026} == {"estimada"}


def test_guardar_una_ruta_desde_2020(cliente, cuenta):
    h, prefs = cuenta[0], {"inicio_anio": 2020, "inicio_semestre": 1}
    plan = cliente.post(f"{C}/planificar", json={"preferencias": prefs}).json()["planes"][0]
    materias = [{"id": m["id"], "anio": s["anio"], "semestre": s["semestre"], "comision": m["clave"]}
                for s in plan["semestres"] for m in s["materias"] if not m["continuacion"]]
    r = cliente.post(f"/yo/rutas/{SISTEMAS}", headers=h, json={"preferencias": {**prefs, "desde_antes": True}, "materias": materias}).json()
    assert r["planes"][0]["semestres"][0]["anio"] == 2020 and not r["avisos"] and not r["planes"][0]["sin_ubicar"]
    vista = cliente.get(f"/yo/rutas/{SISTEMAS}/{r['id']}", headers=h).json()
    assert vista["materias"] == r["materias"] and vista["inicio"]["anio"] == 2020
    # si no se armó así a propósito, lo que ya pasó no se puede cursar
    r = cliente.post(f"/yo/rutas/{SISTEMAS}", headers=h, json={"preferencias": prefs, "materias": materias}).json()
    assert r["planes"][0]["semestres"][0]["anio"] == 2026 and r["avisos"]


# ------------------------------------------------------------------ #
# Quién administra
# ------------------------------------------------------------------ #
def test_solo_la_cuenta_que_administra(cliente, cuenta, otros_periodos):
    from api import usuarios
    otros_periodos(2026, 1)
    h, email = cuenta
    pedido = {"anio": 2026, "semestre": 1}
    assert cliente.put("/oferta/periodo", json=pedido).status_code == 401
    assert not cliente.get("/yo", headers=h).json()["admin"]                    # pedirlo al registrarse no alcanza
    assert not cliente.patch("/yo", headers=h, json={"nombre": "Ana", "admin": True}).json()["admin"]
    for r in (cliente.put("/oferta/periodo", headers=h, json=pedido), cliente.post("/scraping/periodo", headers=h),
              cliente.post("/scraping/carreras", headers=h)):
        assert r.status_code == 403
    assert vigentes(cliente) == ["2026-2"]

    assert usuarios.poner_admin(email.upper()) and cliente.get("/yo", headers=h).json()["admin"]
    assert cliente.put("/oferta/periodo", headers=h, json=pedido).status_code == 200 and vigentes(cliente) == ["2026-1"]

    otra = {"nombre": "Beto", "email": f"otra-{email}", "clave": "clave-de-beto", "carreras": [SISTEMAS]}
    assert cliente.post("/auth/registro", json=otra).status_code == 201
    assert not usuarios.poner_admin("nadie@example.com") and cliente.get("/yo", headers=h).json()["admin"]
    assert usuarios.poner_admin(otra["email"]) and not cliente.get("/yo", headers=h).json()["admin"]        # una sola
    assert cliente.put("/oferta/periodo", headers=h, json=pedido).status_code == 403


# ------------------------------------------------------------------ #
# Bases creadas antes de que hubiera períodos
# ------------------------------------------------------------------ #
ANTES = """
CREATE TABLE usuario (id VARCHAR(32) PRIMARY KEY, nombre VARCHAR(120) NOT NULL, email VARCHAR(254) NOT NULL UNIQUE);
CREATE TABLE dato (clave VARCHAR(50) PRIMARY KEY, valor JSON);
CREATE TABLE actividad (id VARCHAR(255) PRIMARY KEY, orden INTEGER NOT NULL, codigo VARCHAR(50) NOT NULL, nombre VARCHAR(300) NOT NULL,
    inicio_dictado VARCHAR(50), fin_dictado VARCHAR(50), modalidad VARCHAR(100));
CREATE TABLE comision (id INTEGER PRIMARY KEY, actividad_id VARCHAR(255) NOT NULL REFERENCES actividad (id) ON DELETE CASCADE,
    codigo VARCHAR(100) NOT NULL, docentes JSON NOT NULL);
CREATE INDEX ix_comision_actividad_id ON comision (actividad_id);
CREATE TABLE horario (id INTEGER PRIMARY KEY, comision_id INTEGER NOT NULL REFERENCES comision (id) ON DELETE CASCADE, dia INTEGER,
    inicio VARCHAR(5), fin VARCHAR(5), tipo VARCHAR(100), aula VARCHAR(100), edificacion VARCHAR(150), compartido_con TEXT);
INSERT INTO usuario VALUES ('1', 'Ana', 'ana@example.com');
INSERT INTO actividad VALUES ('algebra', 0, 'A1', 'Álgebra', NULL, NULL, NULL), ('fisica', 1, 'A2', 'Física', NULL, NULL, NULL);
INSERT INTO comision VALUES (1, 'algebra', 'COM-01', '["Pérez"]'), (2, 'fisica', 'COM-01', '[]');
INSERT INTO horario VALUES (1, 1, 2, '18:00', '20:00', NULL, NULL, NULL, NULL), (2, 2, 3, '08:00', '10:00', NULL, NULL, NULL, NULL);
"""


@pytest.mark.parametrize("meta", [{"anio": 2026, "semestre": 2, "url_pdf": "x.pdf", "sha256": "abc"}, None])
def test_una_base_anterior_conserva_todo(tmp_path, meta):
    url = f"sqlite:///{(tmp_path / 'vieja.db').as_posix()}"
    vieja = create_engine(url)
    with vieja.begin() as con:
        for sentencia in ANTES.split(";\n"):
            con.execute(text(sentencia))
        archivos = [{"clave": f"archivo:{x.name}", "valor": "huella"} for x in (migrar.config.PERIODO_JSON, migrar.config.PERIODO_META_JSON)]
        con.execute(insert(t.dato), [*archivos, {"clave": "periodo", "valor": meta}, {"clave": "otro", "valor": 1}])
    vieja.dispose()
    for _ in range(2):          # la segunda vez ya está al día: no cambia nada
        motor = db.conectar(url)
        with motor.connect() as con:
            p = con.execute(select(t.periodo)).mappings().one()
            assert p["vigente"] and (not meta or {k: p[k] for k in meta} == meta) and p["id"] == f"{p['anio']}-{p['semestre']}"
            assert con.execute(select(t.actividad.c.periodo_id, t.actividad.c.id).order_by(t.actividad.c.orden)).all() == [
                (p["id"], "algebra"), (p["id"], "fisica")]
            assert con.execute(select(t.comision.c.docentes, t.horario.c.inicio).join(t.horario).order_by(t.comision.c.id)).all() == [
                (["Pérez"], "18:00"), ([], "08:00")]
            assert set(con.execute(select(t.dato.c.clave)).scalars()) == {"otro", *(a["clave"] for a in archivos)}
            assert con.execute(select(t.usuario.c.nombre, t.usuario.c.admin, t.usuario.c.desactivado, t.usuario.c.ultimo_ingreso)).all() == [
                ("Ana", None, None, None)]
        assert set(inspect(motor).get_table_names()) == set(t.metadata.tables)
        motor.dispose()
