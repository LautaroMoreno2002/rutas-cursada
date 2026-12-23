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
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, time

from api import almacen, config
from api.normalizacion import (NOMBRE_DIA, clave, extraer_correlativas, formato_hora, limpiar_espacios,
                               mejor_coincidencia, parsear_dia, parsear_horario, slugify)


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
    correlativas_texto: list[str] | str | None = None         # tal cual el JSON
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
    for m, nombre in zip(plan, nombres):
        if not nombre:
            continue
        mid = slugify(nombre)
        if mid in materias:   # repetida en el plan
            continue
        semanal, total = _entero(m.get("carga_horaria_semanal")), _entero(m.get("carga_horaria_total"))
        materias[mid] = Materia(mid, nombre, _regimen(m.get("regimen_de_cursada"), semanal, total), semanal, total,
                                correlativas_texto=m.get("correlativas"))
        por_clave[clave(nombre)] = mid

    # Correlativas: el script ya las separó, pero se vuelven a unir y se buscan los
    # nombres del plan dentro del texto (robusto a guiones, mayúsculas y numerales).
    for mat in materias.values():
        crudo = mat.correlativas_texto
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


def carreras() -> dict[str, Carrera]:
    return almacen.leer_cacheado(
        config.CARRERAS_JSON,
        lambda datos: {cr.id: cr for cr in (_normalizar_carrera(c) for c in datos or [])},
        "carreras", defecto=[],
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


def oferta() -> dict[str, Actividad]:
    return almacen.leer_cacheado(config.PERIODO_JSON, _normalizar_oferta, "oferta", defecto=[])


def periodo_actual() -> dict:
    """Año y semestre de la oferta cargada. Lo escribe el scraping (a partir del
    nombre del PDF) o se fija con PUT /oferta/periodo. Si no hay datos, se deduce
    de la fecha: de agosto en adelante, 2° semestre."""
    meta = almacen.leer(config.PERIODO_META_JSON, {}) or {}
    if not meta.get("anio") or not meta.get("semestre"):
        hoy = date.today()
        meta = {**meta, "anio": hoy.year, "semestre": 2 if hoy.month >= 8 else 1, "deducido": True}
    return meta


def oferta_de_carrera(carrera: Carrera) -> dict[str, list[Comision]]:
    """{materia_id: [comisiones]} para las materias del plan que figuran en la oferta."""
    mtimes = tuple(p.stat().st_mtime if p.exists() else -1 for p in (config.PERIODO_JSON, config.CARRERAS_JSON))
    clave_cache = (carrera.id, mtimes)
    if clave_cache in _oferta_carrera:
        return _oferta_carrera[clave_cache]
    por_clave = {clave(m.nombre): m.id for m in carrera.materias.values()}
    res: dict[str, list[Comision]] = {}
    variantes: dict[str, list[Comision]] = {}
    for act in oferta().values():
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
    _oferta_carrera[clave_cache] = res
    return res


_oferta_carrera: dict = {}


# Las anuales no figuran en la oferta del 2° semestre. Para las que tienen siempre el mismo
# horario se anota acá, y se usa mientras no esté cargada la oferta de un 1° semestre.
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
