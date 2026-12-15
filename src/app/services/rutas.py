"""Une la base de datos con el planificador: arma el plan, la oferta y el estado del alumno."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import Alumno, Carrera, Comision, MateriaActividad, PlanEstudios, Semestre
from .planificador import MateriaPlan, OfertaSemestre, OpcionComision, Parametros, Planificador


def proximo_semestre(hoy: date | None = None) -> tuple[int, int]:
    """Semestre a planificar por defecto: el próximo que todavía no empezó."""
    hoy = hoy or date.today()
    if hoy.month <= 2:
        return hoy.year, 1
    if hoy.month <= 7:
        return hoy.year, 2
    return hoy.year + 1, 1


def plan_de_carrera(plan: PlanEstudios) -> list[MateriaPlan]:
    orden: dict[int, int] = {}
    if plan.itinerarios:  # el que empieza en el 1er semestre
        for s in plan.itinerarios[0].semestres:
            for im in s.materias:
                orden.setdefault(im.materia_id, s.orden)
    return [
        MateriaPlan(
            id=m.id,
            nombre=m.nombre,
            horas=m.carga_horaria_semanal or 0,
            anual=m.es_anual,
            correlativas={c.correlativa_id for c in m.correlativas},
            orden_sugerido=orden.get(m.id, 99),
        )
        for m in plan.materias
    ]


def opcion_desde_comision(c: Comision) -> OpcionComision:
    bloques, detalle, a_confirmar, virtual = [], [], False, False
    for h in c.horarios:
        if h.dia is None:
            # Virtual asincrónica: no ocupa horario. "Sin definir": horario a confirmar.
            if h.tipo_clase and "ASINC" in h.tipo_clase.nombre.upper():
                virtual = True
            else:
                a_confirmar = True
            continue
        bloques.append((h.dia_numero, h.desde, h.hasta))
        detalle.append({
            "aula": h.aula.nombre if h.aula else None,
            "edificacion": h.aula.edificio.nombre if h.aula and h.aula.edificio else None,
            "tipo_clase": h.tipo_clase.nombre if h.tipo_clase else None,
        })
    return OpcionComision(
        id=c.id, nombre=c.nombre, bloques=bloques, detalle=detalle,
        docentes=[d.nombre for d in c.docentes], virtual=virtual,
        horario_a_confirmar=a_confirmar or (not bloques and not virtual),
    )


class ProveedorOferta:
    """Oferta real si el semestre ya está cargado; si no, se estima con el último
    semestre del mismo número (los horarios suelen repetirse año a año)."""

    def __init__(self, db: Session, plan: PlanEstudios):
        self.db = db
        ids = [m.id for m in plan.materias]
        self.actividad_a_materias: dict[int, list[int]] = {}
        for materia_id, actividad_id in db.execute(
            select(MateriaActividad.materia_id, MateriaActividad.actividad_id)
            .where(MateriaActividad.materia_id.in_(ids))
        ):
            self.actividad_a_materias.setdefault(actividad_id, []).append(materia_id)
        self.semestres = list(db.scalars(select(Semestre).order_by(Semestre.anio.desc(), Semestre.numero.desc())))
        self._cache: dict[int, dict[int, list[OpcionComision]]] = {}

    def _comisiones(self, semestre: Semestre):
        if semestre.id not in self._cache:
            por_materia: dict[int, list[OpcionComision]] = {}
            if self.actividad_a_materias:
                comisiones = self.db.scalars(
                    select(Comision)
                    .where(Comision.semestre_id == semestre.id,
                           Comision.actividad_id.in_(list(self.actividad_a_materias)))
                    .options(selectinload(Comision.horarios))
                    .order_by(Comision.nombre)
                )
                for c in comisiones:
                    for materia_id in self.actividad_a_materias[c.actividad_id]:
                        por_materia.setdefault(materia_id, []).append(opcion_desde_comision(c))
            self._cache[semestre.id] = por_materia
        return self._cache[semestre.id]

    def __call__(self, anio: int, numero: int) -> OfertaSemestre:
        exacto = next((s for s in self.semestres if s.anio == anio and s.numero == numero), None)
        if exacto:
            return OfertaSemestre(self._comisiones(exacto), exacto.nombre, estimada=False)
        base = next((s for s in self.semestres if s.numero == numero), None) or \
            (self.semestres[0] if self.semestres else None)
        if base is None:
            return OfertaSemestre({}, "sin oferta cargada", estimada=True)
        return OfertaSemestre(self._comisiones(base), f"estimada según {base.nombre}", estimada=True)


def estado_alumno(alumno: Alumno) -> tuple[set[int], set[int]]:
    aprobadas = {am.materia_id for am in alumno.materias if am.estado == "aprobada"}
    cursando = {am.materia_id for am in alumno.materias if am.estado == "cursando"}
    return aprobadas, cursando


def generar_rutas(db: Session, carrera: Carrera, aprobadas: set[int], cursando: set[int], params: Parametros):
    plan = carrera.plan_vigente
    if plan is None:
        raise ValueError("La carrera no tiene un plan de estudios cargado")
    planificador = Planificador(plan_de_carrera(plan), ProveedorOferta(db, plan), aprobadas, cursando, params)
    return planificador, planificador.generar()
