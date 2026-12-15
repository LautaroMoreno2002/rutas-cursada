"""Carga en la base los JSON que generan los scrapers.

* carreras.json (extractor_carreras.py)
    -> carrera, carrera_ambito, plan_estudios (vigente), materia, correlativa, itinerario*
* periodo_con_materias.json (leer_periodo.py) + periodo_meta.json (extractor_periodo.py)
    -> semestre, actividad, comision, docente, edificio, aula, tipo_clase, horario
* Después de cada carga se completa materia_actividad (el puente entre los dos bloques)
  vinculando por nombre normalizado, como explica src/db/README.md.

Todo es idempotente: volver a importar actualiza en el lugar y conserva los ids (el progreso
de los alumnos y la comisión que eligieron no se pierden).
"""
import json
import re
from collections import defaultdict
from datetime import date, datetime, time, timezone
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import (
    DIAS, Actividad, Aula, Carrera, CarreraAmbito, Comision, Correlativa, Docente, Edificio, Horario,
    Itinerario, ItinerarioMateria, ItinerarioSemestre, Materia, MateriaActividad, PlanEstudios,
    Semestre, TipoClase,
)
from .horarios import parsear_dia, parsear_horario
from .texto import IndiceNombres, normalizar

SIN_DATO = {"", "NO ASIGNADO", "NO ASIGNADA", "NO ENCONTRADO", "-"}


def _texto(valor, largo: int | None = None) -> str | None:
    if valor is None:
        return None
    s = re.sub(r"\s+", " ", str(valor)).strip()
    if s.upper() in SIN_DATO:
        return None
    return s[:largo] if largo else s


def _entero(valor) -> int | None:
    m = re.search(r"\d+", str(valor or ""))
    return int(m.group()) if m else None


def _fecha(valor) -> date | None:
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(valor or ""))
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def _lista_correlativas(valor) -> list[str]:
    if isinstance(valor, list):
        return [str(v).strip() for v in valor if str(v).strip()]
    if not valor or "no tiene" in str(valor).lower():
        return []
    return [p.strip() for p in re.split(r"[,;]", str(valor)) if p.strip()]


# ============================================================
# BLOQUE 1 · CARRERAS
# ============================================================

def importar_carreras(db: Session, carreras: list[dict]) -> dict:
    resumen = {"carreras": 0, "materias": 0, "correlativas": 0, "requisitos_adicionales": [],
               "itinerario_sin_vincular": [], "omitidas": []}

    for data in carreras:
        nombre = _texto(data.get("carrera"), 150)
        plan_json = data.get("plan_estudios") or []
        if not nombre or not plan_json:
            # Si el scraping de esa carrera falló no se toca lo que ya hay cargado
            resumen["omitidas"].append(nombre or "(sin nombre)")
            continue

        carrera = db.scalar(select(Carrera).where(Carrera.nombre == nombre))
        if carrera is None:
            carrera = Carrera(nombre=nombre, url="")
            db.add(carrera)
        carrera.url = _texto(data.get("url_plan_estudios"), 255) or f"sin-url:{nombre}"[:255]
        carrera.duracion = _texto(data.get("duracion"), 30)
        carrera.titulo_oficial = _texto(data.get("titulo_oficial"), 200)
        carrera.modalidad = _texto(data.get("modalidad"), 30)

        carrera.ambitos.clear()
        db.flush()
        for i, desc in enumerate(data.get("ambitos_desempeno") or [], start=1):
            if _texto(desc):
                carrera.ambitos.append(CarreraAmbito(orden=i, descripcion=_texto(desc)))

        plan = carrera.plan_vigente
        if plan is None:
            plan = PlanEstudios(carrera=carrera, vigente=True)
            db.add(plan)
        db.flush()

        # --- Materias (una por nombre dentro del plan) ---
        existentes = {m.nombre: m for m in plan.materias}
        vigentes: dict[str, Materia] = {}
        textos_correlativas: dict[str, list[str]] = {}
        for item in plan_json:
            nombre_m = _texto(item.get("asignatura"), 200)
            if not nombre_m or nombre_m in vigentes:
                continue
            materia = existentes.get(nombre_m)
            if materia is None:
                materia = Materia(nombre=nombre_m, orden=len(vigentes) + 1)
                plan.materias.append(materia)
            materia.orden = len(vigentes) + 1
            materia.regimen = _texto(item.get("regimen_de_cursada"), 20)
            materia.carga_horaria_semanal = _entero(item.get("carga_horaria_semanal"))
            materia.carga_horaria_total = _entero(item.get("carga_horaria_total", item.get("carg_horaria_total")))
            vigentes[nombre_m] = materia
            textos_correlativas[nombre_m] = _lista_correlativas(item.get("correlativas"))
        for nombre_m, materia in existentes.items():
            if nombre_m not in vigentes:
                plan.materias.remove(materia)
        plan.cantidad_asignaturas = len(vigentes)
        plan.carga_horaria_total = sum(m.carga_horaria_total or 0 for m in vigentes.values()) or None
        db.flush()

        # --- Correlativas: se resuelven contra el plan; lo que no es una materia
        #     ("14 (catorce) materias de la carrera") va a requisito_adicional ---
        indice = IndiceNombres({m.nombre: m.id for m in vigentes.values()})
        db.execute(delete(Correlativa).where(Correlativa.materia_id.in_([m.id for m in vigentes.values()])))
        for nombre_m, materia in vigentes.items():
            requisitos, vistos = [], set()
            for texto in textos_correlativas[nombre_m]:
                req = indice.buscar(texto)
                if req is None or req == materia.id:
                    requisitos.append(texto)
                elif req not in vistos:
                    vistos.add(req)
                    db.add(Correlativa(materia_id=materia.id, correlativa_id=req))
                    resumen["correlativas"] += 1
            materia.requisito_adicional = "; ".join(requisitos)[:255] or None
            resumen["requisitos_adicionales"] += [f"{nombre_m}: {r}" for r in requisitos]

        # --- Itinerarios: se reemplazan completos ---
        for it in list(plan.itinerarios):
            plan.itinerarios.remove(it)
        db.flush()
        for it_data in data.get("itinerario") or []:
            semestres = it_data.get("semestres") or []
            titulo = _texto(it_data.get("itinerario_titulo"), 200) or "Itinerario"
            if any(i.titulo == titulo for i in plan.itinerarios):
                continue
            it = Itinerario(titulo=titulo, semestre_inicio=semestres[0].get("semestre", 1) if semestres else 1)
            plan.itinerarios.append(it)
            for s in semestres:
                paso = ItinerarioSemestre(orden=s.get("orden", 1), anio=s.get("año", s.get("anio", 1)),
                                          semestre=s.get("semestre", 1))
                it.semestres.append(paso)
                vistos = set()
                for nombre_m in s.get("materias", []):
                    mid = indice.buscar(nombre_m)
                    if mid is None:
                        resumen["itinerario_sin_vincular"].append(f"{nombre}: {nombre_m}")
                    elif mid not in vistos:
                        vistos.add(mid)
                        paso.materias.append(ItinerarioMateria(materia_id=mid))

        resumen["carreras"] += 1
        resumen["materias"] += len(vigentes)

    db.flush()
    resumen["materias_actividad"] = vincular_materias_actividades(db)
    db.commit()
    return resumen


# ============================================================
# BLOQUE 2 · OFERTA DE UN SEMESTRE
# ============================================================

class _Catalogos:
    """Cache de los catálogos (get-or-create) para no repetir consultas."""

    def __init__(self, db: Session):
        self.db = db
        self.actividades = {a.codigo: a for a in db.scalars(select(Actividad))}
        self.docentes = {d.nombre: d for d in db.scalars(select(Docente))}
        self.edificios = {e.nombre: e for e in db.scalars(select(Edificio))}
        self.aulas = {a.nombre: a for a in db.scalars(select(Aula))}
        self.tipos = {t.nombre: t for t in db.scalars(select(TipoClase))}

    def _obtener(self, cache, modelo, nombre, **extra):
        obj = cache.get(nombre)
        if obj is None:
            obj = modelo(nombre=nombre, **extra)
            self.db.add(obj)
            cache[nombre] = obj
        return obj

    def actividad(self, codigo, nombre):
        a = self.actividades.get(codigo)
        if a is None:
            a = Actividad(codigo=codigo, nombre=nombre)
            self.db.add(a)
            self.actividades[codigo] = a
        a.nombre = nombre
        return a

    def docente(self, nombre):
        return self._obtener(self.docentes, Docente, nombre)

    def tipo_clase(self, nombre):
        return self._obtener(self.tipos, TipoClase, nombre) if nombre else None

    def aula(self, nombre, edificio):
        if not nombre:
            return None
        a = self._obtener(self.aulas, Aula, nombre)
        if edificio and a.edificio is None:
            a.edificio = self._obtener(self.edificios, Edificio, edificio)
        return a


def _desarmar(data) -> tuple[list, dict]:
    """Acepta la lista de leer_periodo.py o {"periodo"/"semestre": {...}, "materias": [...]}."""
    if isinstance(data, dict):
        meta = dict(data.get("semestre") or data.get("periodo") or {})
        if "semestre" in meta and "numero" not in meta:
            meta["numero"] = meta["semestre"]
        return data.get("materias") or [], meta
    return data, {}


def importar_oferta(db: Session, data, anio: int | None = None, numero: int | None = None,
                    url_pdf: str | None = None) -> dict:
    lista, meta = _desarmar(data)
    anio = anio or meta.get("anio")
    numero = numero or meta.get("numero")
    if not anio or numero not in (1, 2):
        raise ValueError("Falta indicar el año y el número de semestre (1 o 2) de la oferta")
    if not lista:
        # Protección: si el PDF cambió de formato y no se leyó nada, no se borra la oferta cargada
        raise ValueError("La oferta está vacía (¿cambió el formato del PDF?). No se modificó nada.")

    semestre = db.scalar(select(Semestre).where(Semestre.anio == anio, Semestre.numero == numero))
    if semestre is None:
        semestre = Semestre(anio=anio, numero=numero)
        db.add(semestre)
    semestre.url_pdf = _texto(url_pdf or meta.get("url_pdf"), 500)
    semestre.fecha_extraccion = datetime.now(timezone.utc)
    db.flush()

    cat = _Catalogos(db)
    existentes = {(c.actividad_id, c.nombre): c for c in semestre.comisiones}
    vigentes: set = set()
    fechas: list[date] = []
    resumen = {"semestre": semestre.nombre, "actividades": 0, "comisiones": 0, "horarios": 0,
               "sin_codigo": [], "horarios_sin_dia": 0}

    # Agrupo por código (el formato viejo de leer-periodo repetía actividades y comisiones)
    por_codigo: dict[str, dict] = {}
    for item in lista:
        codigo = _texto(item.get("codigo_actividad"), 10)
        nombre = _texto(item.get("actividad"), 255)
        if not codigo or not nombre:
            if nombre:
                resumen["sin_codigo"].append(nombre)
            continue
        grupo = por_codigo.setdefault(codigo, {"nombre": nombre, "item": item, "comisiones": {}})
        for c in item.get("comisiones") or []:
            nombre_c = _texto(c.get("comision"), 30) or "COM"
            com = grupo["comisiones"].setdefault(nombre_c, {"docentes": [], "dias": []})
            docentes = c.get("docentes") or []
            for d in docentes if isinstance(docentes, list) else [docentes]:
                if _texto(d, 100) and _texto(d, 100) not in com["docentes"]:
                    com["docentes"].append(_texto(d, 100))
            for d in c.get("dias") or []:
                if d not in com["dias"]:  # filas repetidas idénticas
                    com["dias"].append(d)

    for codigo, grupo in por_codigo.items():
        actividad = cat.actividad(codigo, grupo["nombre"])
        db.flush()
        resumen["actividades"] += 1
        item = grupo["item"]
        for nombre_c, com in grupo["comisiones"].items():
            clave = (actividad.id, nombre_c)
            comision = existentes.get(clave)
            if comision is None:
                comision = Comision(semestre=semestre, actividad=actividad, nombre=nombre_c)
                db.add(comision)
                existentes[clave] = comision
            vigentes.add(clave)
            comision.instancia = _texto(item.get("instancia"), 40)
            comision.docentes = [cat.docente(n) for n in com["docentes"]]
            comision.horarios.clear()
            resumen["comisiones"] += 1
            for d in com["dias"]:
                tipo = _texto(d.get("tipo_clase"), 40)
                dia = parsear_dia(d.get("dia"))
                desde, hasta = parsear_horario(d.get("horario"))
                # Día y horas van juntos (ck_horario_dia_y_horas): o los tres o ninguno.
                # "VT ASINC" (virtual asincrónica) y "sin definir" quedan en NULL.
                completo = dia is not None and dia <= 7 and desde is not None and not (tipo and "ASINC" in tipo.upper())
                if not completo:
                    resumen["horarios_sin_dia"] += 1
                inicio = _fecha(d.get("inicio_dictado") or item.get("inicio_dictado"))
                fin = _fecha(d.get("fin_dictado") or item.get("fin_dictado"))
                if inicio and fin and inicio > fin:
                    inicio = fin = None
                fechas += [f for f in (inicio, fin) if f]
                hasta = min(hasta, 23 * 60 + 59) if completo else None  # "18 a 24" -> 23:59
                comision.horarios.append(Horario(
                    dia=DIAS[dia - 1] if completo else None,
                    hora_inicio=time(desde // 60, desde % 60) if completo else None,
                    hora_fin=time(hasta // 60, hasta % 60) if completo else None,
                    tipo_clase=cat.tipo_clase(tipo),
                    aula=cat.aula(_texto(d.get("aula"), 60), _texto(d.get("edificacion"), 60)),
                    fecha_inicio=inicio, fecha_fin=fin,
                    compartido_con=_texto(d.get("compartido_con"), 255),
                ))
                resumen["horarios"] += 1

    for clave, comision in existentes.items():
        if clave not in vigentes:
            semestre.comisiones.remove(comision)
    if fechas:
        semestre.fecha_inicio, semestre.fecha_fin = min(fechas), max(fechas)
    db.flush()
    resumen["materias_actividad"] = vincular_materias_actividades(db)
    db.commit()
    return resumen


# ============================================================
# PUENTE · materia_actividad
# ============================================================

def vincular_materias_actividades(db: Session) -> int:
    """Vincula cada materia de los planes vigentes con las actividades del catálogo
    que tienen el mismo nombre (sin mayúsculas ni acentos; tolera "Programación 2" vs
    "PROGRAMACIÓN II"). Sólo agrega: no borra vínculos cargados a mano.
    Devuelve la cantidad de vínculos nuevos."""
    grupos: dict[str, list[int]] = defaultdict(list)
    for a in db.scalars(select(Actividad)):
        grupos[normalizar(a.nombre)].append(a.id)
    if not grupos:
        return 0
    claves = list(grupos)
    indice = IndiceNombres({k: i for i, k in enumerate(claves)})
    existentes = set(db.execute(select(MateriaActividad.materia_id, MateriaActividad.actividad_id)).tuples())

    nuevos = 0
    materias = db.scalars(select(Materia).join(PlanEstudios).where(PlanEstudios.vigente.is_(True)))
    for m in materias:
        i = indice.buscar(m.nombre)
        if i is None:
            continue
        for actividad_id in grupos[claves[i]]:
            if (m.id, actividad_id) not in existentes:
                db.add(MateriaActividad(materia_id=m.id, actividad_id=actividad_id))
                existentes.add((m.id, actividad_id))
                nuevos += 1
    db.flush()
    return nuevos


def cargar_json(ruta: str | Path):
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def cargar_meta(ruta_oferta: str | Path) -> dict:
    """periodo_meta.json (extractor_periodo.py) en la misma carpeta que la oferta, si existe."""
    meta = Path(ruta_oferta).with_name("periodo_meta.json")
    return cargar_json(meta) if meta.exists() else {}
