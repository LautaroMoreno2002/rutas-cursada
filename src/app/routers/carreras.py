from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import (
    AlumnoMateria, Carrera, Comision, Horario, MateriaActividad, Semestre, TipoClase,
)
from ..services.horarios import fmt_rango, turno_de

router = APIRouter(tags=["carreras y oferta"])


def semestre_en_curso(hoy: date | None = None) -> tuple[int, int]:
    hoy = hoy or date.today()
    if hoy.month <= 2:
        return hoy.year - 1, 2
    return (hoy.year, 1) if hoy.month <= 7 else (hoy.year, 2)


def semestre_por_defecto(db: Session) -> Semestre | None:
    anio, numero = semestre_en_curso()
    actual = db.scalar(select(Semestre).where(Semestre.anio == anio, Semestre.numero == numero))
    return actual or db.scalar(select(Semestre).order_by(Semestre.anio.desc(), Semestre.numero.desc()))


def tiene_aulas(db: Session, semestre_id: int) -> bool:
    """El PDF "definido" trae aulas; el de principio/mitad de año no."""
    return bool(db.scalar(select(exists().where(
        Horario.aula_id.is_not(None), Horario.comision_id == Comision.id, Comision.semestre_id == semestre_id))))


def semestre_dict(db: Session, s: Semestre, comisiones: int | None = None) -> dict:
    d = {"id": s.id, "anio": s.anio, "numero": s.numero, "nombre": s.nombre, "url_pdf": s.url_pdf,
         "fecha_inicio": s.fecha_inicio.isoformat() if s.fecha_inicio else None,
         "fecha_fin": s.fecha_fin.isoformat() if s.fecha_fin else None,
         "fecha_extraccion": s.fecha_extraccion.isoformat() if s.fecha_extraccion else None,
         "con_aulas": tiene_aulas(db, s.id)}
    if comisiones is not None:
        d["comisiones"] = comisiones
    return d


def comision_dict(c: Comision, cursando: int = 0) -> dict:
    horarios = []
    for h in c.horarios:
        asinc = bool(h.tipo_clase and "ASINC" in h.tipo_clase.nombre.upper())
        horarios.append({
            "dia": h.dia_numero, "dia_nombre": h.dia or ("Virtual asincrónica" if asinc else "A definir"),
            "desde": h.desde, "hasta": h.hasta, "rango": fmt_rango(h.desde, h.hasta),
            "turno": turno_de(h.desde, h.hasta) if h.desde is not None else None,
            "aula": h.aula.nombre if h.aula else None,
            "edificacion": h.aula.edificio.nombre if h.aula and h.aula.edificio else None,
            "tipo_clase": h.tipo_clase.nombre if h.tipo_clase else None,
            "compartido_con": h.compartido_con,
        })
    return {"id": c.id, "nombre": c.nombre, "codigo": c.actividad.codigo, "instancia": c.instancia,
            "docentes": [d.nombre for d in c.docentes], "horarios": horarios, "cursando": cursando}


def _carrera(db: Session, carrera_id: int) -> Carrera:
    carrera = db.get(Carrera, carrera_id)
    if carrera is None:
        raise HTTPException(404, "Carrera no encontrada")
    if carrera.plan_vigente is None:
        raise HTTPException(404, "La carrera no tiene un plan de estudios cargado")
    return carrera


@router.get("/carreras")
def listar_carreras(db: Session = Depends(get_db)):
    carreras = db.scalars(select(Carrera).options(selectinload(Carrera.planes)).order_by(Carrera.nombre)).all()
    return [
        {"id": c.id, "nombre": c.nombre, "titulo_oficial": c.titulo_oficial, "duracion": c.duracion,
         "modalidad": c.modalidad,
         "cantidad_materias": c.plan_vigente.cantidad_asignaturas if c.plan_vigente else 0}
        for c in carreras if c.plan_vigente
    ]


@router.get("/carreras/{carrera_id}")
def detalle_carrera(carrera_id: int, db: Session = Depends(get_db)):
    carrera = _carrera(db, carrera_id)
    plan = carrera.plan_vigente
    sugerido, itinerarios = {}, []
    for i, it in enumerate(plan.itinerarios):
        semestres = []
        for s in it.semestres:
            ids = [im.materia_id for im in s.materias]
            semestres.append({"orden": s.orden, "anio": s.anio, "semestre": s.semestre, "materia_ids": ids})
            if i == 0:
                for mid in ids:
                    sugerido.setdefault(mid, s.orden)
        itinerarios.append({"id": it.id, "titulo": it.titulo, "semestre_inicio": it.semestre_inicio,
                            "semestres": semestres})
    return {
        "id": carrera.id, "nombre": carrera.nombre, "titulo_oficial": carrera.titulo_oficial,
        "duracion": carrera.duracion, "modalidad": carrera.modalidad, "url": carrera.url,
        "ambitos_desempeno": [a.descripcion for a in carrera.ambitos],
        "plan": {"id": plan.id, "resolucion": plan.resolucion, "resolucion_url": plan.resolucion_url,
                 "cantidad_asignaturas": plan.cantidad_asignaturas, "carga_horaria_total": plan.carga_horaria_total},
        "materias": [
            {
                "materia_id": m.id, "nombre": m.nombre, "regimen": m.regimen, "anual": m.es_anual,
                "horas": m.carga_horaria_semanal, "carga_total": m.carga_horaria_total,
                "correlativas": [c.correlativa_id for c in m.correlativas],
                "requisito_adicional": m.requisito_adicional,
                "codigos": [a.codigo for a in m.actividades],
                "semestre_sugerido": sugerido.get(m.id),
            }
            for m in plan.materias
        ],
        "itinerarios": itinerarios,
    }


@router.get("/carreras/{carrera_id}/oferta")
def oferta_carrera(carrera_id: int, semestre_id: int | None = None, db: Session = Depends(get_db)):
    """Comisiones del semestre para las materias del plan, con cuántos alumnos cursan en cada una."""
    carrera = _carrera(db, carrera_id)
    semestre = db.get(Semestre, semestre_id) if semestre_id else semestre_por_defecto(db)
    if semestre is None:
        return {"semestre": None, "materias": []}

    materias = {m.id: m for m in carrera.plan_vigente.materias}
    act_a_mat: dict[int, list[int]] = {}
    for mid, aid in db.execute(select(MateriaActividad.materia_id, MateriaActividad.actividad_id)
                               .where(MateriaActividad.materia_id.in_(list(materias)))):
        act_a_mat.setdefault(aid, []).append(mid)
    conteo = dict(db.execute(
        select(AlumnoMateria.comision_id, func.count())
        .where(AlumnoMateria.estado == "cursando", AlumnoMateria.comision_id.is_not(None))
        .group_by(AlumnoMateria.comision_id)
    ).all())

    resultado: dict[int, dict] = {}
    if act_a_mat:
        comisiones = db.scalars(select(Comision).where(
            Comision.semestre_id == semestre.id, Comision.actividad_id.in_(list(act_a_mat))).order_by(Comision.nombre))
        for c in comisiones:
            for mid in act_a_mat[c.actividad_id]:
                m = materias[mid]
                item = resultado.setdefault(mid, {"materia_id": mid, "materia": m.nombre, "orden": m.orden,
                                                  "horas": m.carga_horaria_semanal, "comisiones": []})
                item["comisiones"].append(comision_dict(c, conteo.get(c.id, 0)))
    return {"semestre": semestre_dict(db, semestre),
            "materias": sorted(resultado.values(), key=lambda x: x["orden"])}


@router.get("/semestres")
def listar_semestres(db: Session = Depends(get_db)):
    filas = db.execute(
        select(Semestre, func.count(Comision.id))
        .outerjoin(Comision, Comision.semestre_id == Semestre.id)
        .group_by(Semestre.id)
        .order_by(Semestre.anio.desc(), Semestre.numero.desc())
    ).all()
    actual = semestre_por_defecto(db)
    return {"actual_id": actual.id if actual else None,
            "semestres": [semestre_dict(db, s, n) for s, n in filas]}


@router.get("/tipos-clase", include_in_schema=False)
def tipos_clase(db: Session = Depends(get_db)):
    return [t.nombre for t in db.scalars(select(TipoClase).order_by(TipoClase.nombre))]
