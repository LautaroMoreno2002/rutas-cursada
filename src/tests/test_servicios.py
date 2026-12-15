from sqlalchemy import func, select

from datetime import time

from app.cli import DEMO
from app.models import (
    Actividad, Aula, Comision, Correlativa, Docente, Horario, Materia, MateriaActividad, PlanEstudios,
)
from app.services.horarios import parsear_dia, parsear_horario
from app.services.importador import cargar_json, importar_carreras, importar_oferta
from app.services.texto import IndiceNombres, normalizar

contar = lambda db, m: db.scalar(select(func.count()).select_from(m))  # noqa: E731


def test_normalizar():
    assert normalizar("BASES DE DATOS II (A0101)") == "bases de datos ii"
    assert normalizar("Programación 2") == "programacion ii"
    assert normalizar("Introd. a la Programación") == "introduccion a la programacion"


def test_indice_no_confunde_niveles():
    idx = IndiceNombres({"Programación I": 1, "Programación II": 2, "Programación III": 3})
    assert idx.buscar("PROGRAMACION II") == 2
    assert idx.buscar("Programacion 3") == 3
    assert idx.buscar("Programación IV") is None
    assert IndiceNombres({"Taller de Tesina de Licenciatura": 9}).buscar("Taller de Tesina") == 9


def test_parseo_horarios():
    assert parsear_horario("18:00 a 22:00") == (1080, 1320)
    assert parsear_horario("18 a 22") == (1080, 1320)
    assert parsear_horario("8.30-12.30 hs") == (510, 750)
    assert parsear_horario("a definir") == (None, None)
    assert [parsear_dia(d) for d in ["Lunes", "MIÉRCOLES", "sáb", "Ju"]] == [1, 3, 6, 4]


def test_importacion_idempotente(db):
    carreras = cargar_json(DEMO / "carreras.json")
    oferta = cargar_json(DEMO / "periodo_2026_2.json")
    for _ in range(2):
        r = importar_carreras(db, carreras)
        o = importar_oferta(db, oferta)
    n_plan = len(carreras[0]["plan_estudios"])
    assert contar(db, PlanEstudios) == 1
    assert contar(db, Materia) == n_plan
    assert contar(db, Correlativa) == r["correlativas"] > 0
    assert contar(db, Comision) == o["comisiones"] == sum(len(m["comisiones"]) for m in oferta["materias"])
    assert contar(db, Actividad) == len(oferta["materias"])
    # Los nombres en mayúsculas del PDF ("BASES DE DATOS II") se vinculan con el plan
    assert contar(db, MateriaActividad) == len(oferta["materias"])
    # Catálogos sin repetir
    assert contar(db, Docente) == len({d for m in oferta["materias"] for c in m["comisiones"] for d in c["docentes"]})


def test_correlativa_que_no_es_materia_va_a_requisito_adicional(db):
    carreras = cargar_json(DEMO / "carreras.json")
    pps = next(m for m in carreras[0]["plan_estudios"] if m["asignatura"] == "Práctica Profesional Supervisada")
    pps["correlativas"] = ["Bases de Datos II", "14 (catorce) materias de la carrera"]
    importar_carreras(db, carreras)
    m = db.scalar(select(Materia).where(Materia.nombre == "Práctica Profesional Supervisada"))
    assert m.requisito_adicional == "14 (catorce) materias de la carrera"
    assert len(m.correlativas) == 1


def test_horarios_virtuales_y_sin_definir(db):
    importar_carreras(db, cargar_json(DEMO / "carreras.json"))
    oferta = [{
        "codigo_actividad": "A0999", "actividad": "BASES DE DATOS II", "instancia": "Regularidad",
        "inicio_dictado": "10/08/2026", "fin_dictado": "05/12/2026",
        "comisiones": [{"comision": "COM-15 VT", "docentes": ["Pérez Juan"], "dias": [
            {"dia": "Lunes", "horario": "18:00 a 22:00", "tipo_clase": "TEÓRICO/PRÁCTICO",
             "aula": "AULA 7278", "edificacion": "MODULO VII", "compartido_con": "A0025 COM-02"},
            {"dia": "", "horario": "", "tipo_clase": "VT ASINC", "aula": "", "edificacion": "", "compartido_con": ""},
            {"dia": "Sin definir", "horario": "", "tipo_clase": "", "aula": "", "edificacion": "", "compartido_con": ""},
        ]}],
    }]
    r = importar_oferta(db, oferta, anio=2026, numero=2)
    assert r["horarios"] == 3 and r["horarios_sin_dia"] == 2
    presencial, *otros = sorted(db.scalars(select(Horario)), key=lambda h: h.dia is None)
    assert (presencial.dia, presencial.hora_inicio, presencial.hora_fin) == ("Lunes", time(18), time(22))
    assert presencial.aula.nombre == "AULA 7278" and presencial.aula.edificio.nombre == "MODULO VII"
    assert all(h.dia is None and h.hora_inicio is None and h.aula is None for h in otros)
    assert contar(db, Aula) == 1


def test_reimportar_oferta_conserva_ids(db):
    importar_carreras(db, cargar_json(DEMO / "carreras.json"))
    data = cargar_json(DEMO / "periodo_2026_2.json")
    importar_oferta(db, data)
    ids = set(db.scalars(select(Comision.id)))
    data["materias"][0]["comisiones"][0]["dias"][0]["aula"] = "AULA NUEVA"
    importar_oferta(db, data)
    assert set(db.scalars(select(Comision.id))) == ids
    assert db.scalar(select(Aula).where(Aula.nombre == "AULA NUEVA")) is not None


def test_oferta_vacia_no_borra_lo_cargado(db):
    import pytest

    importar_carreras(db, cargar_json(DEMO / "carreras.json"))
    importar_oferta(db, cargar_json(DEMO / "periodo_2026_2.json"))
    antes = contar(db, Comision)
    with pytest.raises(ValueError, match="vacía"):
        importar_oferta(db, [], anio=2026, numero=2)
    db.rollback()
    assert contar(db, Comision) == antes


def test_comision_virtual_asincronica_no_queda_a_confirmar(db_demo):
    from app.models import Carrera
    from app.services.rutas import ProveedorOferta

    carrera = db_demo.scalar(select(Carrera))
    utilitarios = next(m for m in carrera.plan_vigente.materias if m.nombre == "Taller de Utilitarios")
    oferta = ProveedorOferta(db_demo, carrera.plan_vigente)(2026, 2)
    virtuales = [o for o in oferta.comisiones[utilitarios.id] if o.virtual]
    assert virtuales and not virtuales[0].horario_a_confirmar and virtuales[0].bloques == []
