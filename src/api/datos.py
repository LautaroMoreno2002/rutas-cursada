"""
Lectura y normalización de los JSON que generan los scripts de src/scrapper.

carreras.json (extractor-carreras.py):
    [{carrera, url_plan_estudios, duracion, titulo_oficial, modalidad,
      ambitos_desempeno: [str],
      plan_estudios: [{asignatura, regimen_de_cursada, carga_horaria_semanal,
                       carga_horaria_total, correlativas: [str] | "No tiene correlativas"}],
      itinerario: [{itinerario_titulo, semestres: [{orden, año, semestre, materias}]}]}]

periodo_con_materias.json (leer-periodo.py), con o sin aulas:
    [{codigo_actividad, actividad, inicio_dictado, fin_dictado, modalidad|instancia,
      comisiones: [{comision, docentes, dias: [{dia, horario, tipo_clase, aula, ...}]}]}]

Acá se les asignan ids estables (slugs), se resuelven las correlativas contra
los nombres del plan, se quitan comisiones repetidas y se parsean días/horarios.
El resultado se guarda en la base (tablas.py), y de ahí lo lee la API. Los JSON se
cargan solos cuando aparecen o cambian: ver `preparar`.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time as reloj
import uuid
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, time
from pathlib import Path

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError, OperationalError

from api import config
from api.normalizacion import (NOMBRE_DIA, clave, extraer_correlativas, formato_hora, limpiar_espacios,
                               mejor_coincidencia, parsear_dia, parsear_horario, slugify)
from db import db, tablas as t


# ------------------------------------------------------------------ #
# Modelos internos
# ------------------------------------------------------------------ #
@dataclass
class Materia:
    id: str
    nombre: str
    regimen: str | None
    carga_semanal: int | None
    carga_total: int | None
    correlativas: list[str] = field(default_factory=list)   # ids
    requiere_cantidad: int | None = None                      # "14 (catorce) materias de la carrera"
    itinerario: int | None = None                             # n° de semestre sugerido

    @property
    def anual(self) -> bool:
        return self.regimen == "Anual"

    def se_inscribe(self, semestre: int) -> bool:
        """Las anuales solo abren inscripción en el 1° semestre."""
        return semestre == 1 or not self.anual


@dataclass
class Carrera:
    id: str
    nombre: str
    url: str | None
    duracion: str | None
    titulo: str | None
    modalidad: str | None
    ambitos: list[str]
    materias: dict[str, Materia]
    itinerarios: list[dict]
    error: str | None = None


@dataclass
class Clase:
    dia: int | None
    inicio: str | None   # "18:00"
    fin: str | None
    tipo: str | None = None
    aula: str | None = None
    edificacion: str | None = None
    compartido_con: str | None = None

    @property
    def sincronica(self) -> bool:
        return bool(self.dia and self.inicio and self.fin) and "asincr" not in (self.tipo or "").lower()

    def a_dict(self) -> dict:
        return {"dia": self.dia, "dia_nombre": NOMBRE_DIA.get(self.dia) if self.dia else None,
                "inicio": self.inicio, "fin": self.fin, "tipo": self.tipo, "aula": self.aula,
                "edificacion": self.edificacion, "compartido_con": self.compartido_con}


@dataclass
class Comision:
    codigo: str
    docentes: list[str]
    clases: list[Clase]

    @property
    def clave(self) -> str:
        """Código y horario: hay materias con dos comisiones que llevan el mismo código."""
        return " · ".join(filter(None, [self.codigo, horario_legible(self)]))

    def a_dict(self) -> dict:
        return {"comision": self.codigo, "clave": self.clave, "horario": horario_legible(self),
                "docentes": self.docentes, "clases": [c.a_dict() for c in self.clases]}


@dataclass
class Actividad:
    codigo_actividad: str
    nombre: str
    inicio_dictado: str | None
    fin_dictado: str | None
    modalidad: str | None
    comisiones: list[Comision]

    @property
    def id(self) -> str:
        return slugify(self.nombre)


# ------------------------------------------------------------------ #
# Carreras
# ------------------------------------------------------------------ #
def _entero(v) -> int | None:
    m = re.search(r"\d+", str(v or ""))
    return int(m.group()) if m else None


def _texto(v) -> str | None:
    v = limpiar_espacios(str(v)) if v is not None else ""
    return None if not v or v.lower() in ("no encontrado", "nan") else v


def _regimen(v, semanal: int | None, total: int | None) -> str | None:
    """Un semestre tiene 16 semanas. Si la página dice "Anual" pero las horas son de un solo
    semestre (Máquinas Térmicas: 4 por semana, 64 en total), es semestral."""
    texto = (_texto(v) or "").capitalize()
    if semanal and total and (not texto or texto.startswith("Anual")):
        return "Anual" if total > semanal * 20 else "Semestral"
    return "Anual" if texto.startswith("Anual") else texto or None


def id_carrera(c: dict) -> str:
    url = (c.get("url_plan_estudios") or c.get("url") or "").rstrip("/")
    return url.rsplit("/", 1)[-1] if "/carrera/" in url else slugify(c.get("carrera", ""))


def _normalizar_carrera(c: dict) -> Carrera:
    plan = c.get("plan_estudios") or []
    nombres = [limpiar_espacios(m.get("asignatura", "")).rstrip(" *") for m in plan]
    materias: dict[str, Materia] = {}
    por_clave: dict[str, str] = {}
    crudas: dict[str, list[str] | str | None] = {}      # correlativas tal cual el JSON
    for m, nombre in zip(plan, nombres):
        if not nombre:
            continue
        mid = slugify(nombre)
        if mid in materias:   # repetida en el plan
            continue
        semanal, total = _entero(m.get("carga_horaria_semanal")), _entero(m.get("carga_horaria_total"))
        materias[mid] = Materia(mid, nombre, _regimen(m.get("regimen_de_cursada"), semanal, total), semanal, total)
        crudas[mid] = m.get("correlativas")
        por_clave[clave(nombre)] = mid

    # Correlativas: el script ya las separó, pero se vuelven a unir y se buscan los
    # nombres del plan dentro del texto (robusto a guiones, mayúsculas y numerales).
    for mat in materias.values():
        crudo = crudas[mat.id]
        if not crudo or isinstance(crudo, str) and clave(crudo).startswith("no tiene"):
            continue
        texto = " • ".join(crudo) if isinstance(crudo, list) else str(crudo)
        # "70% de las unidades curriculares de la carrera" se pasa a cantidad de materias
        texto = re.sub(r"(\d+)\s*%\s*de\s*(?:las?|los)?\s*(?=unidades|materias|asignaturas)",
                       lambda m: f"{-(-len(materias) * int(m.group(1)) // 100)} ", texto)
        otras = [m.nombre for m in materias.values() if m.id != mat.id]
        encontradas, cantidad = extraer_correlativas(texto, otras)
        mat.correlativas = [por_clave[clave(n)] for n in encontradas if clave(n) in por_clave]
        mat.requiere_cantidad = cantidad

    # Itinerarios: se asocia cada nombre a una materia del plan
    itinerarios = []
    for it in c.get("itinerario") or []:
        semestres = []
        for s in it.get("semestres", []):
            ids = []
            for nombre in s.get("materias", []):
                nombre = re.sub(r"\s*\(anual\)", "", nombre, flags=re.I)
                mid = mejor_coincidencia(nombre, por_clave)
                # a veces la página pone varias materias en un mismo renglón
                varias = [] if mid else extraer_correlativas(nombre, [m.nombre for m in materias.values()])[0]
                if len(varias) > 1:
                    ids += [{"id": por_clave[clave(n)], "nombre": n} for n in varias]
                    continue
                ids.append({"id": mid, "nombre": materias[mid].nombre if mid else limpiar_espacios(nombre)})
            semestres.append({"orden": s.get("orden"), "anio": s.get("año", s.get("anio")),
                              "semestre": s.get("semestre"), "materias": ids})
        itinerarios.append({"titulo": it.get("itinerario_titulo"), "semestres": semestres})
    if itinerarios:
        for s in itinerarios[0]["semestres"]:
            for m in s["materias"]:
                if m["id"] and materias[m["id"]].itinerario is None:
                    materias[m["id"]].itinerario = s["orden"]

    titulo = _texto(c.get("titulo_oficial"))
    error = titulo if titulo and titulo.lower().startswith("error") else None
    return Carrera(
        id=id_carrera(c), nombre=limpiar_espacios(c.get("carrera", "")), url=c.get("url_plan_estudios"),
        duracion=_texto(c.get("duracion")), titulo=None if error else titulo, modalidad=_texto(c.get("modalidad")),
        ambitos=[limpiar_espacios(a) for a in c.get("ambitos_desempeno") or [] if limpiar_espacios(a)],
        materias=materias, itinerarios=itinerarios, error=error,
    )


# ------------------------------------------------------------------ #
# Oferta del período
# ------------------------------------------------------------------ #
def _docentes(v) -> list[str]:
    if isinstance(v, list):
        return [limpiar_espacios(d) for d in v if limpiar_espacios(d)]
    return [d.strip() for d in str(v or "").split(",") if d.strip()]


def _clase(d: dict) -> Clase:
    horario = str(d.get("horario") or "")
    tipo = _texto(d.get("tipo_clase"))
    rango = parsear_horario(horario)
    if not tipo:  # "14:00 a 16:59 Presencial" en una sola celda
        m = re.match(r"\s*\d{1,2}(?::\d{2})?\s*a\s*\d{1,2}(?::\d{2})?\s*(.+)$", horario)
        tipo = m.group(1).strip() if m else None
    na = lambda v: None if _texto(v) in (None, "NO ASIGNADA", "NO ASIGNADO") else _texto(v)  # noqa: E731
    return Clase(parsear_dia(d.get("dia")), rango[0].strftime("%H:%M") if rango else None,
                 rango[1].strftime("%H:%M") if rango else None, tipo, na(d.get("aula")),
                 na(d.get("edificacion")), _texto(d.get("compartido_con")))


def _normalizar_oferta(datos: list[dict] | None) -> dict[str, Actividad]:
    """Agrupa por actividad, une comisiones repetidas (leer-periodo.py agrega
    la misma comisión una vez por día en el formato sin aulas) y quita días duplicados."""
    actividades: dict[str, Actividad] = {}
    for a in datos or []:
        nombre = str(a.get("actividad") or "").replace("(cid:0)", "")      # carácter ilegible del PDF
        nombre = limpiar_espacios(re.sub(r"\s*\([A-Z]{1,2}\d{3,5}\)\s*$", "", nombre))
        if not nombre:
            continue
        act = actividades.get(slugify(nombre))
        if not act:
            act = Actividad(str(a.get("codigo_actividad") or ""), nombre, _texto(a.get("inicio_dictado")),
                            _texto(a.get("fin_dictado")), _texto(a.get("modalidad") or a.get("instancia")), [])
            actividades[act.id] = act
        for com in a.get("comisiones") or []:
            m = re.search(r"COM-?\s*\d+", str(com.get("comision") or ""), re.I)
            codigo = m.group().upper().replace(" ", "") if m else limpiar_espacios(str(com.get("comision") or "COM"))
            existente = next((c for c in act.comisiones if c.codigo == codigo), None)
            if not existente:
                existente = Comision(codigo, [], [])
                act.comisiones.append(existente)
            for d in _docentes(com.get("docentes")):
                if d not in existente.docentes:
                    existente.docentes.append(d)
            for d in com.get("dias") or []:
                cl = _clase(d)
                if (cl.dia or cl.inicio or cl.tipo) and cl not in existente.clases:
                    existente.clases.append(cl)
    for act in actividades.values():
        act.comisiones.sort(key=lambda c: c.codigo)
        for c in act.comisiones:
            c.clases.sort(key=lambda x: (x.dia or 9, x.inicio or ""))
    return actividades


# ------------------------------------------------------------------ #
# Guardar en la base
# ------------------------------------------------------------------ #
def _insertar(con, tabla, filas: list[dict]) -> None:
    for i in range(0, len(filas), 500):
        con.execute(insert(tabla), filas[i:i + 500])


def guardar_carreras(con, crudas: list[dict], solo_si_falta: bool = False) -> None:
    """Agrega o reemplaza esas carreras (en el formato de carreras.json). Las demás quedan como están."""
    orden = dict(con.execute(select(t.carrera.c.id, t.carrera.c.orden)).all())
    nuevas = {c.id: c for c in map(_normalizar_carrera, crudas) if not (solo_si_falta and c.id in orden)}
    con.execute(delete(t.carrera).where(t.carrera.c.id.in_(nuevas)))        # se lleva sus materias e itinerarios
    siguiente = max(orden.values(), default=-1) + 1
    carreras_, materias, correlativas, itinerarios = [], [], [], []
    for c in nuevas.values():
        if c.id not in orden:
            orden[c.id], siguiente = siguiente, siguiente + 1
        carreras_.append({"id": c.id, "orden": orden[c.id], "nombre": c.nombre, "url": c.url, "duracion": c.duracion,
                          "titulo": c.titulo, "modalidad": c.modalidad, "ambitos": c.ambitos, "error": c.error})
        for i, m in enumerate(c.materias.values()):
            materias.append({"carrera_id": c.id, "id": m.id, "orden": i, "nombre": m.nombre, "regimen": m.regimen,
                             "carga_semanal": m.carga_semanal, "carga_total": m.carga_total,
                             "requiere_cantidad": m.requiere_cantidad, "itinerario": m.itinerario})
            correlativas += [{"carrera_id": c.id, "materia_id": m.id, "correlativa_id": x, "orden": j}
                             for j, x in enumerate(dict.fromkeys(m.correlativas))]
        itinerarios += [{"carrera_id": c.id, "orden": i, **it} for i, it in enumerate(c.itinerarios)]
    for tabla, filas in ((t.carrera, carreras_), (t.materia, materias), (t.correlativa, correlativas), (t.itinerario, itinerarios)):
        _insertar(con, tabla, filas)
    _nueva_version(con)


def periodo_deducido() -> dict:
    """El de hoy, para cuando no se sabe: de agosto en adelante, 2° semestre."""
    hoy = date.today()
    return {"anio": hoy.year, "semestre": 2 if hoy.month >= 8 else 1}


def id_periodo(anio: int, semestre: int) -> str:
    return f"{anio}-{semestre}"


def guardar_oferta(con, crudas: list[dict], meta: dict) -> int:
    """Guarda la oferta de un período (en el formato de periodo_con_materias.json) en lugar de la que ese período tenía.
    Los otros no se tocan. Si es nuevo y posterior al vigente, pasa a ser el vigente."""
    if not meta.get("anio") or not meta.get("semestre"):
        meta = {**meta, **periodo_deducido()}
    pid = id_periodo(meta["anio"], meta["semestre"])
    fila = {k: meta.get(k) for k in ("anio", "semestre", "url_pdf", "sha256", "actualizado_en")}
    guardados = dict(con.execute(select(t.periodo.c.id, t.periodo.c.vigente)).all())
    if pid in guardados:
        con.execute(update(t.periodo).where(t.periodo.c.id == pid).values(fila))
        con.execute(delete(t.actividad).where(t.actividad.c.periodo_id == pid))     # se lleva sus comisiones y horarios
    else:
        con.execute(insert(t.periodo).values(id=pid, **fila))
        if pid > max((p for p, vigente in guardados.items() if vigente), default=""):
            poner_vigente(con, pid)

    nc, nh = ((con.execute(select(func.max(x.c.id))).scalar() or 0) + 1 for x in (t.comision, t.horario))
    actividades, comisiones, horarios = [], [], []
    for i, a in enumerate(_normalizar_oferta(crudas).values()):
        actividades.append({"periodo_id": pid, "id": a.id, "orden": i, "codigo": a.codigo_actividad, "nombre": a.nombre,
                            "inicio_dictado": a.inicio_dictado, "fin_dictado": a.fin_dictado, "modalidad": a.modalidad})
        for c in a.comisiones:
            cid = nc + len(comisiones)
            comisiones.append({"id": cid, "periodo_id": pid, "actividad_id": a.id, "codigo": c.codigo, "docentes": c.docentes})
            horarios += [{"id": nh + len(horarios) + j, "comision_id": cid, **vars(x)} for j, x in enumerate(c.clases)]
    for tabla, filas in ((t.actividad, actividades), (t.comision, comisiones), (t.horario, horarios)):
        _insertar(con, tabla, filas)
    _nueva_version(con)
    return len(actividades)


def poner_vigente(con, pid: str) -> bool:
    """El único vigente pasa a ser ese. False si no está guardado."""
    con.execute(update(t.periodo).where(t.periodo.c.vigente.is_not(None)).values(vigente=None))
    bien = con.execute(update(t.periodo).where(t.periodo.c.id == pid).values(vigente=True)).rowcount
    _nueva_version(con)
    return bool(bien)


def leer_dato(clave_: str, defecto=None, con=None):
    if con is None:
        with db.leer() as con:
            return leer_dato(clave_, defecto, con)
    valor = con.execute(select(t.dato.c.valor).where(t.dato.c.clave == clave_)).scalar()
    return defecto if valor is None else valor


def guardar_dato(con, clave_: str, valor) -> None:
    if not con.execute(t.dato.update().where(t.dato.c.clave == clave_).values(valor=valor)).rowcount:
        con.execute(insert(t.dato).values(clave=clave_, valor=valor))


def _nueva_version(con) -> None:
    """Avisa a todos los procesos que tienen que volver a leer carreras y oferta."""
    guardar_dato(con, "version", uuid.uuid4().hex)


@contextmanager
def cambiar():
    """Como db.escribir(), para guardar carreras u oferta: el cambio se ve enseguida."""
    with db.escribir() as con:
        yield con
    _memoria["revisado"] = 0.0


# ------------------------------------------------------------------ #
# Cargar los JSON
# ------------------------------------------------------------------ #
# Los de cada renglón van juntos: el segundo de la oferta dice de qué período es
_FUENTES = (((config.CARRERAS_JSON,), guardar_carreras), ((config.PERIODO_JSON, config.PERIODO_META_JSON), guardar_oferta))
_vistos: dict[tuple, list] = {}
_cargando = threading.Lock()


def preparar() -> None:
    """Carga en la base los JSON que sean nuevos o hayan cambiado (por ejemplo, después de correr un script o de
    un `git pull`). Si el archivo es el mismo no hace nada: lo que se haya actualizado en la base no se pisa."""
    with _cargando:
        for rutas, guardar in _FUENTES:
            fechas = [r.stat().st_mtime if r.exists() else None for r in rutas]
            if fechas[0] is None or _vistos.get(rutas) == fechas:
                continue
            crudos = [r.read_bytes() if r.exists() else b"{}" for r in rutas]
            huellas = {f"archivo:{r.name}": hashlib.sha256(c.replace(b"\r\n", b"\n")).hexdigest() for r, c in zip(rutas, crudos)}
            if not _cargados(huellas):
                try:
                    with db.escribir() as con:
                        for nombre, huella in huellas.items():
                            guardar_dato(con, nombre, huella)
                        guardar(con, *map(json.loads, crudos))
                except (IntegrityError, OperationalError):      # los estaba cargando otro proceso
                    if not _cargados(huellas):
                        raise
            _vistos[rutas] = fechas


def _cargados(huellas: dict[str, str]) -> bool:
    return all(leer_dato(nombre) == huella for nombre, huella in huellas.items())


# ------------------------------------------------------------------ #
# Leer de la base. Queda en memoria hasta que cambie
# ------------------------------------------------------------------ #
_memoria: dict = {"version": None, "revisado": 0.0}
_leyendo = threading.Lock()
SEGUNDOS_REVISION = 5       # cada cuánto se fija si otro proceso cambió algo


def _al_dia() -> dict:
    global _memoria
    if reloj.monotonic() - _memoria["revisado"] < SEGUNDOS_REVISION and _memoria["revisado"]:
        return _memoria
    with _leyendo:
        preparar()
        revisado = reloj.monotonic()
        if leer_dato("version", "") != _memoria["version"]:
            with db.leer(foto=True) as con:
                periodos_ = _leer_periodos(con)
                # del vigente, todo; de los otros, recién cuando alguien los mira
                _memoria = {"version": leer_dato("version", "", con), "carreras": _leer_carreras(con), "periodos": periodos_,
                            "ofertas": {p["id"]: _leer_oferta(con, p["id"]) for p in periodos_ if p["vigente"]}, "por_carrera": {}}
        _memoria["revisado"] = revisado
        return _memoria


def _leer_carreras(con) -> dict[str, Carrera]:
    res = {}
    for f in con.execute(select(t.carrera).order_by(t.carrera.c.orden)).mappings():
        res[f["id"]] = Carrera(f["id"], f["nombre"], f["url"], f["duracion"], f["titulo"], f["modalidad"], f["ambitos"], {}, [], f["error"])
    for f in con.execute(select(t.materia).order_by(t.materia.c.orden)).mappings():
        res[f["carrera_id"]].materias[f["id"]] = Materia(
            f["id"], f["nombre"], f["regimen"], f["carga_semanal"], f["carga_total"],
            requiere_cantidad=f["requiere_cantidad"], itinerario=f["itinerario"])
    for f in con.execute(select(t.correlativa).order_by(t.correlativa.c.orden)).mappings():
        res[f["carrera_id"]].materias[f["materia_id"]].correlativas.append(f["correlativa_id"])
    for f in con.execute(select(t.itinerario).order_by(t.itinerario.c.orden)).mappings():
        res[f["carrera_id"]].itinerarios.append({"titulo": f["titulo"], "semestres": f["semestres"]})
    return res


def _leer_periodos(con) -> list[dict]:
    """Del más nuevo al más viejo."""
    cantidad = select(func.count()).where(t.actividad.c.periodo_id == t.periodo.c.id).scalar_subquery()
    return [{**f, "vigente": bool(f["vigente"])} for f in
            con.execute(select(t.periodo, cantidad.label("actividades")).order_by(t.periodo.c.id.desc())).mappings()]


def _leer_oferta(con, pid: str) -> dict[str, Actividad]:
    clases: dict[int, list[Clase]] = defaultdict(list)
    for f in con.execute(select(t.horario).join(t.comision).where(t.comision.c.periodo_id == pid).order_by(t.horario.c.id)).mappings():
        clases[f["comision_id"]].append(Clase(**{k: v for k, v in f.items() if k not in ("id", "comision_id")}))
    comisiones: dict[str, list[Comision]] = defaultdict(list)
    for f in con.execute(select(t.comision).where(t.comision.c.periodo_id == pid).order_by(t.comision.c.id)).mappings():
        comisiones[f["actividad_id"]].append(Comision(f["codigo"], f["docentes"], clases[f["id"]]))
    return {f["id"]: Actividad(f["codigo"], f["nombre"], f["inicio_dictado"], f["fin_dictado"], f["modalidad"], comisiones[f["id"]])
            for f in con.execute(select(t.actividad).where(t.actividad.c.periodo_id == pid).order_by(t.actividad.c.orden)).mappings()}


def carreras() -> dict[str, Carrera]:
    return _al_dia()["carreras"]


def periodos() -> list[dict]:
    """Los que tienen la oferta guardada, del más nuevo al más viejo."""
    return _al_dia()["periodos"]


def periodo_actual() -> dict:
    """El vigente. Si todavía no hay ninguno, se deduce de la fecha."""
    return next((p for p in periodos() if p["vigente"]), None) or {"id": None, **periodo_deducido(), "vigente": False}


def oferta(periodo: str | None = None) -> dict[str, Actividad]:
    """La del período vigente o la de otro que esté guardado (2026-1)."""
    memoria, pid = _al_dia(), periodo or periodo_actual()["id"]
    if pid not in memoria["ofertas"]:
        with db.leer(foto=True) as con:
            memoria["ofertas"][pid] = _leer_oferta(con, pid)
    return memoria["ofertas"][pid]


def oferta_de_carrera(carrera: Carrera, periodo: str | None = None) -> dict[str, list[Comision]]:
    """{materia_id: [comisiones]} para las materias del plan que figuran en la oferta."""
    memoria, lugar = _al_dia(), (periodo or periodo_actual()["id"], carrera.id)
    if lugar in memoria["por_carrera"]:
        return memoria["por_carrera"][lugar]
    por_clave = {clave(m.nombre): m.id for m in carrera.materias.values()}
    res: dict[str, list[Comision]] = {}
    variantes: dict[str, list[Comision]] = {}
    for act in oferta(periodo).values():
        mid = mejor_coincidencia(act.nombre, por_clave, umbral=0.9)
        if mid:
            res.setdefault(mid, []).extend(act.comisiones)
            continue
        # "Laboratorio Interdisciplinario (Diagnóstico Ambiental)" es una opción de "Laboratorio Interdisciplinario"
        base, _, tema = act.nombre.partition("(")
        mid = por_clave.get(clave(base)) if tema else None
        if mid:
            tema = tema.strip(" )").capitalize()
            variantes.setdefault(mid, []).extend(Comision(f"{c.codigo} · {tema}", c.docentes, c.clases) for c in act.comisiones)
    for mid, comisiones in variantes.items():
        res.setdefault(mid, comisiones)      # solo si la materia no figura con su propio nombre
    memoria["por_carrera"][lugar] = res
    return res


# Las anuales no figuran en la oferta del 2° semestre. Para las que tienen siempre el mismo
# horario se anota acá, y se usa mientras el período vigente no sea de un 1° semestre.
HORARIOS_HABITUALES = {
    ("licenciatura-en-sistemas", "taller-de-tesina-de-licenciatura"): [(4, "18:00", "22:00")],   # jueves a la noche
}


def horario_habitual(carrera: Carrera, materia: Materia) -> list[Comision]:
    clases = HORARIOS_HABITUALES.get((carrera.id, materia.id))
    return [Comision("Horario habitual", [], [Clase(*c) for c in clases])] if clases else []


def horario_legible(comision: Comision) -> str:
    """'Martes y Jueves 8 a 12, Viernes 18 a 20': une las clases seguidas y los días con el mismo horario."""
    por_dia: dict[int, list[list[str]]] = {}
    for c in sorted((c for c in comision.clases if c.sincronica), key=lambda c: (c.dia, c.inicio)):
        rangos = por_dia.setdefault(c.dia, [])
        if rangos and c.inicio <= rangos[-1][1]:
            rangos[-1][1] = max(rangos[-1][1], c.fin)
        else:
            rangos.append([c.inicio, c.fin])
    por_horario: dict[str, list[str]] = {}
    for dia, rangos in por_dia.items():
        texto = " y ".join(f"{formato_hora(time.fromisoformat(a))} a {formato_hora(time.fromisoformat(b))}" for a, b in rangos)
        por_horario.setdefault(texto, []).append(NOMBRE_DIA[dia])
    return (", ".join(f"{', '.join(dias[:-1])}{' y ' if dias[:-1] else ''}{dias[-1]} {texto}" for texto, dias in por_horario.items())
            or ", ".join(sorted({c.tipo for c in comision.clases if c.tipo})))


def texto_horarios(comision: Comision) -> tuple[str, str]:
    """('Martes - Viernes', '18 a 22') como en el Excel."""
    sinc = [c for c in comision.clases if c.sincronica]
    dias = " - ".join(NOMBRE_DIA[c.dia] for c in sinc) or ", ".join(sorted({c.tipo for c in comision.clases if c.tipo}))
    rangos = [f"{formato_hora(time.fromisoformat(c.inicio))} a {formato_hora(time.fromisoformat(c.fin))}" for c in sinc]
    return dias, (rangos[0] if rangos and len(set(rangos)) == 1 else " - ".join(rangos))
