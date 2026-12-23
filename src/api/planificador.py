"""
Planificador de cursada.

A partir del plan de la carrera, las materias aprobadas, la oferta del período
y las preferencias, arma caminos semestre a semestre hasta terminar.

Reglas:
  * Se cursa una materia si sus correlativas están aprobadas al empezar el
    semestre (y, si corresponde, un mínimo de materias aprobadas).
  * Las anuales se empiezan solo en un 1° semestre y ocupan dos seguidos con la misma comisión.
  * En un semestre las comisiones no se superponen y respetan turnos/días, o las franjas de cada día.
  * Entre las que se pueden cursar, entran primero las anuales: perder su inscripción cuesta un año.
    Con `prioridad` se puede cambiar.
  * Las materias fijadas a mano van primero, en su semestre y con su comisión, aunque queden fuera
    de los horarios o superen el cupo. Lo que no se puede (correlativas, superposición) se avisa.
  * Solo hay una oferta publicada (la del período actual):
      - mismo semestre que la oferta (1° o 2°): se usan sus comisiones; si la
        materia no figura, se asume que ese semestre no se dicta;
      - el otro semestre: se usan las mismas comisiones como estimación y, si la
        materia no figura, se ubica "sin horario" (probablemente se dicta ahí).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import count
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from api import objetivo
from api.datos import (Carrera, Comision, Materia, horario_habitual, horario_legible, oferta_de_carrera, periodo_actual,
                       texto_horarios)

TURNOS = {"manana": ("07:00", "13:00"), "tarde": ("13:00", "18:00"), "noche": ("18:00", "23:59")}
ESTRATEGIAS = {
    "camino_critico": "Prioriza las materias que destraban más correlativas (camino más corto al título).",
    "itinerario": "Sigue el orden del itinerario sugerido por la UNGS.",
    "liviana": "Prioriza materias de menor carga horaria, manteniendo el avance.",
}
SIN_HORARIO = Comision("A confirmar", [], [])


Hora = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$", examples=["18:00"])]


class Franja(BaseModel):
    dia: int = Field(ge=1, le=6, description="1 = lunes ... 6 = sábado")
    desde: Hora
    hasta: Hora

    @model_validator(mode="after")
    def _orden(self):
        if self.desde >= self.hasta:
            raise ValueError("cada franja tiene que terminar después de empezar")
        return self


class Fija(BaseModel):
    """Una materia ubicada a mano (o guardada) en un semestre del plan."""
    id: str = Field(max_length=200)
    anio: int = Field(ge=2000, le=2100)
    semestre: int = Field(ge=1, le=2)
    comision: str | None = Field(None, max_length=400, description="`clave` de la comisión. Sin ella, la que mejor entre")


def _unir(franjas) -> list[tuple[str, str]]:
    """Junta las franjas que se tocan: de 8 a 13 y de 13 a 18 es de 8 a 18."""
    res: list[list[str]] = []
    for a, b in sorted(franjas):
        if res and a <= res[-1][1]:
            res[-1][1] = max(res[-1][1], b)
        else:
            res.append([a, b])
    return [(a, b) for a, b in res]


class Preferencias(BaseModel):
    inicio_anio: int | None = Field(None, ge=2000, le=2100, description="Por defecto, el período vigente")
    inicio_semestre: int | None = Field(None, ge=1, le=2)
    desde_antes: bool = Field(False, description="El inicio es anterior al período vigente a propósito: una ruta guardada "
                                                 "conserva esos semestres en vez de darlos por pasados")
    max_materias: int = Field(3, ge=1, le=8, description="Materias por semestre")
    max_horas_semanales: float | None = Field(None, ge=1, le=60)
    trabaja: bool = Field(False, description="Si no se eligen turnos, solo noche (y sábados)")
    turnos: list[str] = Field(default_factory=list, description="manana, tarde, noche")
    dias: list[int] = Field(default_factory=list, description="1 = lunes ... 6 = sábado")
    sabado_cualquier_turno: bool = True
    horarios: list[Franja] = Field(default_factory=list, max_length=42,
                                   description="Horas libres de cada día. Si hay alguna, reemplaza a turnos y días")
    prioridad: Literal["anuales", "semestrales", "ninguna"] = Field(
        "anuales", description="Qué materias entran primero en cada semestre")
    terminar_anio: int | None = Field(None, ge=2000, le=2100, description="Fecha para recibirse")
    terminar_semestre: int | None = Field(None, ge=1, le=2, description="Por defecto, el 2°")
    permitir_sin_horario: bool = Field(True, description="Ubicar materias que no figuran en la oferta")
    alternativas: int = Field(3, ge=1, le=6)
    max_semestres: int = Field(24, ge=1, le=40)

    @field_validator("turnos")
    @classmethod
    def _turnos(cls, v):
        malos = [t for t in v if t not in TURNOS]
        if malos:
            raise ValueError(f"turnos inválidos: {malos} (usar manana, tarde, noche)")
        return v

    @field_validator("dias")
    @classmethod
    def _dias(cls, v):
        if any(d < 1 or d > 7 for d in v):
            raise ValueError("los días van de 1 (lunes) a 7 (domingo)")
        return v

    # -------------------------------------------------------------- #
    def turnos_efectivos(self) -> set[str]:
        return set(self.turnos) or ({"noche"} if self.trabaja else set(TURNOS))

    def meta(self) -> tuple[int, int] | None:
        """Semestre en el que se quiere terminar."""
        return (self.terminar_anio, self.terminar_semestre or 2) if self.terminar_anio else None

    def libres(self) -> dict[int, list[tuple[str, str]]]:
        """Horas disponibles por día."""
        if self.horarios:
            return {d: _unir((f.desde, f.hasta) for f in self.horarios if f.dia == d) for d in range(1, 7)}
        franjas = _unir(TURNOS[t] for t in self.turnos_efectivos())
        todo = [("00:00", "23:59")]
        return {d: todo if d == 6 and self.sabado_cualquier_turno else franjas for d in self.dias or range(1, 7)}

    def admite(self, com: Comision, libres: dict | None = None) -> bool:
        libres = self.libres() if libres is None else libres
        return all(any(a <= c.inicio and c.fin <= b for a, b in libres.get(c.dia, []))
                   for c in com.clases if c.sincronica)


# ------------------------------------------------------------------ #
def _choca(a: Comision, b: Comision) -> bool:
    return any(x.sincronica and y.sincronica and x.dia == y.dia and x.inicio < y.fin and y.inicio < x.fin
               for x in a.clases for y in b.clases)


def _horas(com: Comision, m: Materia) -> float:
    total = 0.0
    for c in com.clases:
        if c.sincronica:
            h1, m1 = map(int, c.inicio.split(":"))
            h2, m2 = map(int, c.fin.split(":"))
            total += (h2 * 60 + m2 - h1 * 60 - m1) / 60
    return total or float(m.carga_semanal or 0)


def siguiente(anio: int, sem: int) -> tuple[int, int]:
    return (anio, 2) if sem == 1 else (anio + 1, 1)


@dataclass
class Eleccion:
    materia: Materia
    comision: Comision
    continuacion: bool = False
    sin_horario: bool = False


@dataclass
class Semestre:
    anio: int
    semestre: int
    fuente: str
    elecciones: list[Eleccion] = field(default_factory=list)
    pendientes: list[dict] = field(default_factory=list)


class Planificador:
    MAX_NODOS = 3_000      # tope de búsqueda por semestre: más alto no acorta los caminos y tarda mucho más

    def __init__(self, carrera: Carrera, aprobadas: set[str], prefs: Preferencias, fijas: list[Fija] = (),
                 completar: bool = True):
        self.c = carrera
        self.m = carrera.materias
        self.prefs = prefs
        self.libres = prefs.libres()
        self.aprobadas_ini = set(aprobadas) & set(self.m)
        # el orden decide quién se queda con el lugar si dos se superponen; sin comisión, al final: se acomodan
        self.fijas = {f.id: f for f in sorted(fijas, key=lambda f: f.comision is None)
                      if f.id in self.m and f.id not in self.aprobadas_ini}
        self.completar = completar              # False: solo las fijas; el resto queda sin ubicar
        self.avisos: dict[str, str] = {}        # por qué una fija no quedó como se pidió
        self.oferta = oferta_de_carrera(carrera)
        per = periodo_actual()
        self.periodo = (int(per["anio"]), int(per["semestre"]))
        self.dependientes = {mid: {x.id for x in self.m.values() if mid in x.correlativas} for mid in self.m}
        self.altura = {mid: self._altura(mid, set()) for mid in self.m}
        self.desbloquea = {mid: len(self._descendientes(mid)) for mid in self.m}
        if prefs.inicio_anio and prefs.inicio_semestre:
            self.inicio = (prefs.inicio_anio, prefs.inicio_semestre)
        else:  # por defecto se empieza en el período vigente
            self.inicio = self.periodo

    def con(self, **cambios) -> Planificador:
        """El mismo alumno con otras preferencias."""
        prefs = Preferencias(**{**self.prefs.model_dump(), **cambios})
        return Planificador(self.c, self.aprobadas_ini, prefs)

    def _altura(self, mid, vistos) -> int:
        if mid in vistos:
            return 1
        hijos = [self._altura(d, vistos | {mid}) for d in self.dependientes[mid]]
        propia = 2 if self.m[mid].anual else 1     # en semestres
        return propia + (max(hijos) if hijos else 0)

    def _descendientes(self, mid) -> set[str]:
        res, pila = set(), [mid]
        while pila:
            for d in self.dependientes[pila.pop()]:
                if d not in res:
                    res.add(d)
                    pila.append(d)
        return res

    # -------------------------------------------------------------- #
    def fuente(self, anio, sem) -> str:
        if not self.oferta:
            return "sin_datos"
        return "real" if (anio, sem) == self.periodo else "estimada"

    def opciones(self, m: Materia, anio: int, sem: int) -> list[tuple[Comision, bool]]:
        if not m.se_inscribe(sem):
            return []
        conocidas = self.oferta.get(m.id) or horario_habitual(self.c, m)
        if conocidas:
            return [(c, False) for c in conocidas if self.prefs.admite(c, self.libres)]
        if self.oferta and sem == self.periodo[1]:
            return []          # ese semestre no se dicta
        return [(SIN_HORARIO, True)] if self.prefs.permitir_sin_horario else []

    def prioridad(self, m: Materia, estrategia: str) -> tuple:
        primero = {"anuales": not m.anual, "semestrales": m.anual}.get(self.prefs.prioridad, False)
        return (primero, *self._orden(m, estrategia))

    def _orden(self, m: Materia, estrategia: str) -> tuple:
        crit = (-self.altura[m.id], -self.desbloquea[m.id])
        itin = m.itinerario if m.itinerario is not None else 99
        if estrategia == "itinerario":
            return (itin, *crit, m.nombre)
        if estrategia == "liviana":
            return (-self.altura[m.id], m.carga_semanal or 0, itin, m.nombre)
        return (*crit, itin, m.nombre)

    def habilitada(self, m: Materia, aprobadas: set[str]) -> bool:
        return set(m.correlativas) <= aprobadas and (m.requiere_cantidad or 0) <= len(aprobadas)

    def faltantes(self, m: Materia, aprobadas: set[str]) -> list[str]:
        return [self.m[r].nombre for r in m.correlativas if r not in aprobadas]

    def se_dicta(self, m: Materia, sem: int) -> bool:
        """Falso si ese semestre no abre: la oferta publicada es de ese semestre y la materia no figura."""
        return bool(not self.oferta or sem != self.periodo[1] or self.oferta.get(m.id) or horario_habitual(self.c, m))

    def _ubicar(self, f: Fija, aprobadas: set[str], elegidas: list[Eleccion]) -> tuple[Comision | None, str | None]:
        """Comisión para una materia fijada en ese semestre, y el motivo si no se pudo respetar lo pedido."""
        m = self.m[f.id]
        if not self.habilitada(m, aprobadas):
            faltan = self.faltantes(m, aprobadas)
            return None, f"le falta {', '.join(faltan)}" if faltan else f"pide {m.requiere_cantidad} materias cursadas"
        if not m.se_inscribe(f.semestre):
            return None, "es anual y la inscripción abre solo en el 1° semestre"
        todas = self.oferta.get(m.id) or horario_habitual(self.c, m)
        if not self.se_dicta(m, f.semestre):
            return None, f"no figura en la oferta del {f.semestre}° semestre"
        if not todas:
            return SIN_HORARIO, None

        def choque(com):
            return next((e.materia.nombre for e in elegidas if _choca(com, e.comision)), None)

        motivo = None
        if f.comision:
            elegida = next((c for c in todas if c.clave == f.comision), None)
            if not elegida:
                elegida = next((c for c in todas if f.comision.startswith(c.codigo + " · ")), None)
                motivo = f"cambió el horario de {elegida.codigo}" if elegida else f"ya no está la comisión {f.comision}"
            if elegida and not choque(elegida):
                return elegida, motivo
            if elegida:
                motivo = f"{elegida.clave} se superpone con {choque(elegida)}"
        posibles = [c for c, _ in self._ordenadas(self.opciones(m, f.anio, f.semestre))]
        libre = next((c for c in posibles if not choque(c)), None)
        if libre:
            return libre, motivo
        return None, motivo or (f"se superpone con {choque(posibles[0])}" if posibles
                                else "no tiene comisiones en tus días y horarios")

    @staticmethod
    def _ordenadas(ops: list[tuple[Comision, bool]]) -> list[tuple[Comision, bool]]:
        return sorted(ops, key=lambda x: (x[1], len({c.dia for c in x[0].clases}), x[0].codigo))

    # -------------------------------------------------------------- #
    def combinaciones(self, candidatos, fijas: list[Eleccion], cupo: int, top: int = 3):
        maxh = self.prefs.max_horas_semanales
        mejores: list[tuple] = []
        nodos = count()
        n = len(candidatos)

        def dfs(i, sel, coms, horas):
            if next(nodos) > self.MAX_NODOS:
                return
            if i == n or len(sel) == cupo:
                if sel:
                    valor = (len(sel), -sum(j for j, *_ in sel))
                    firma = tuple(sorted((m.id, c.codigo) for _, m, c, _ in sel))
                    if all(f != firma for *_, f in mejores):
                        mejores.append((valor, [(m, c, s) for _, m, c, s in sel], firma))
                        mejores.sort(key=lambda x: x[0], reverse=True)
                        del mejores[top:]
                return
            if len(mejores) >= top and len(sel) + min(cupo - len(sel), n - i) < mejores[-1][0][0]:
                return
            m, ops = candidatos[i]
            for com, sin_h in ops:
                h = _horas(com, m)
                if maxh and horas + h > maxh:
                    continue
                if any(_choca(com, c) for c in coms):
                    continue
                dfs(i + 1, sel + [(i, m, com, sin_h)], coms + [com], horas + h)
            dfs(i + 1, sel, coms, horas)

        dfs(0, [], [e.comision for e in fijas], sum(_horas(e.comision, e.materia) for e in fijas))
        return [c for _, c, _ in mejores]

    def planificar(self, estrategia: str, excluir_primera: set | None = None) -> dict:
        aprobadas = set(self.aprobadas_ini)
        pendientes = set(self.m) - aprobadas
        anio, sem = self.inicio
        semestres: list[Semestre] = []
        arrastre: list[Eleccion] = []
        vacios = 0
        fijas = dict(self.fijas)
        self.avisos = {}
        for mid, f in self.fijas.items():
            if (f.anio, f.semestre) < self.inicio:
                self.avisos[mid] = "ese semestre ya pasó y no figura como cursada"
                del fijas[mid]
        while pendientes and len(semestres) < self.prefs.max_semestres:
            s = Semestre(anio, sem, self.fuente(anio, sem))
            s.elecciones = [Eleccion(e.materia, e.comision, True, e.sin_horario) for e in arrastre]
            de_este = [f for f in fijas.values() if (f.anio, f.semestre) == (anio, sem)]
            for f in de_este:
                del fijas[f.id]
                com, motivo = self._ubicar(f, aprobadas, s.elecciones)
                if motivo:
                    self.avisos[f.id] = motivo
                if com:
                    s.elecciones.append(Eleccion(self.m[f.id], com, False, com is SIN_HORARIO))
            en_curso = {e.materia.id for e in s.elecciones}
            candidatos = []
            for mid in pendientes - en_curso - set(fijas):
                m = self.m[mid]
                if self.habilitada(m, aprobadas) and (self.completar or mid in self.fijas):
                    ops = self.opciones(m, anio, sem)
                    if ops:
                        candidatos.append((m, self._ordenadas(ops)))
            candidatos.sort(key=lambda c: self.prioridad(c[0], estrategia))
            cupo = self.prefs.max_materias - len(s.elecciones)
            if cupo > 0 and candidatos:
                combos = self.combinaciones(candidatos, s.elecciones, cupo)
                if not semestres and excluir_primera:
                    combos = [c for c in combos if tuple(sorted((m.id, x.codigo) for m, x, _ in c))
                              not in excluir_primera] or combos[:1]
                for m, com, sin_h in (combos[0] if combos else []):
                    s.elecciones.append(Eleccion(m, com, False, sin_h))
            arrastre = [e for e in s.elecciones if e.materia.anual and not e.continuacion]
            terminadas = {e.materia.id for e in s.elecciones if not e.materia.anual or e.continuacion}
            semestres.append(s)
            vacios = 0 if s.elecciones or de_este else vacios + 1     # la que no entró acá puede ir en el que sigue
            if vacios >= 2 and not fijas:
                break
            aprobadas |= terminadas
            pendientes -= terminadas
            anio, sem = siguiente(anio, sem)
        while semestres and not semestres[-1].elecciones:
            semestres.pop()
        ultimo = siguiente(semestres[-1].anio, semestres[-1].semestre) if semestres else self.inicio
        self.proximo = Semestre(*ultimo, self.fuente(*ultimo))      # el que sigue, vacío: qué se podría agregar
        self._pendientes([*semestres, self.proximo])
        return self._a_dict(estrategia, semestres, sorted(pendientes, key=lambda x: self.m[x].nombre))

    def _pendientes(self, semestres: list[Semestre]):
        """Estado de cada materia pendiente por semestre (columnas Cursar/Disp del Excel)."""
        cuando: dict[str, int] = {}
        for i, s in enumerate(semestres):
            for e in s.elecciones:
                cuando.setdefault(e.materia.id, i)
        aprobadas = set(self.aprobadas_ini)
        for i, s in enumerate(semestres):
            en_curso = {e.materia.id: e.comision for e in s.elecciones}
            filas = []
            pend = [m for m in self.m.values() if m.id not in aprobadas]
            for m in sorted(pend, key=lambda m: (cuando.get(m.id, 999), self.prioridad(m, "camino_critico"))):
                k = cuando.get(m.id)
                com = en_curso.get(m.id) or next(iter(self.oferta.get(m.id) or horario_habitual(self.c, m)), None)
                abierta = m.id in en_curso or m.se_inscribe(s.semestre)
                dias, horas = texto_horarios(com) if com else ("", "")
                filas.append({
                    "id": m.id, "nombre": m.nombre,
                    "cursar": "SI" if m.id in en_curso else ("-" if k is None or k < i else f"SI{k - i + 1}"),
                    "disponible": abierta and self.habilitada(m, aprobadas),
                    "se_dicta": self.se_dicta(m, s.semestre), "dias": dias, "horarios": horas,
                    "carga_semanal": m.carga_semanal,
                    "correlativas_faltantes": self.faltantes(m, aprobadas)
                    + ([] if abierta else ["Anual: se inscribe en el 1° semestre"]),
                })
            s.pendientes = filas
            aprobadas |= {e.materia.id for e in s.elecciones if not e.materia.anual or e.continuacion}

    def _a_dict(self, estrategia, semestres: list[Semestre], sin_ubicar: list[str]) -> dict:
        def eleccion(e: Eleccion):
            dias, horas = texto_horarios(e.comision)
            return {"id": e.materia.id, "nombre": e.materia.nombre, "comision": e.comision.codigo,
                    "clave": None if e.sin_horario else e.comision.clave,
                    "clases": [c.a_dict() for c in e.comision.clases], "dias": dias, "horarios_texto": horas,
                    "horario": horario_legible(e.comision),
                    "docentes": e.comision.docentes, "carga_semanal": e.materia.carga_semanal,
                    "anual": e.materia.anual, "continuacion": e.continuacion, "sin_horario": e.sin_horario}

        sems = [{
            "anio": s.anio, "semestre": s.semestre, "etiqueta": f"{s.semestre}° SEMESTRE {s.anio}",
            "fuente_oferta": s.fuente,
            "horas_semanales": round(sum(_horas(e.comision, e.materia) for e in s.elecciones), 1),
            "materias": [eleccion(e) for e in s.elecciones], "pendientes": s.pendientes,
        } for s in semestres]
        return {
            "estrategia": estrategia, "descripcion": ESTRATEGIAS[estrategia], "cantidad_semestres": len(sems),
            "finaliza": sems[-1]["etiqueta"] if sems and not sin_ubicar else None,
            "semestres": sems, "sin_ubicar": [{"id": x, "nombre": self.m[x].nombre} for x in sin_ubicar],
        }

    def alternativas(self) -> list[dict]:
        planes, firmas = [], set()

        def firma(p):
            return tuple(tuple(sorted((m["id"], m["comision"]) for m in s["materias"])) for s in p["semestres"])

        def agregar(p):
            if firma(p) not in firmas:
                firmas.add(firma(p))
                planes.append(p)

        for est in ESTRATEGIAS:
            agregar(self.planificar(est))
        excluir, intentos = set(), 0
        while len(planes) < self.prefs.alternativas and intentos < 4 and planes and planes[-1]["semestres"]:
            excluir.add(tuple(sorted((m["id"], m["comision"]) for m in planes[-1]["semestres"][0]["materias"]
                                     if not m["continuacion"])))
            agregar(self.planificar("camino_critico", excluir))
            intentos += 1
        meta = self.prefs.meta()
        planes.sort(key=lambda p: (len(p["sin_ubicar"]), bool(meta) and not objetivo.termina_en(p, meta),
                                   p["cantidad_semestres"]))
        return planes[: self.prefs.alternativas]


def avance(carrera: Carrera, aprobadas: set[str]) -> dict:
    mats = list(carrera.materias.values())
    hechas = [m for m in mats if m.id in aprobadas]
    ht = sum(m.carga_total or 0 for m in mats)
    ha = sum(m.carga_total or 0 for m in hechas)
    return {
        "materias_aprobadas": len(hechas), "materias_totales": len(mats),
        "porcentaje_materias": round(100 * len(hechas) / len(mats), 1) if mats else 0,
        "horas_aprobadas": ha, "horas_totales": ht,
        "porcentaje_horas": round(100 * ha / ht, 1) if ht else 0,
    }


def planificar(carrera: Carrera, aprobadas: set[str], prefs: Preferencias) -> dict:
    p = Planificador(carrera, aprobadas, prefs)
    planes = p.alternativas()
    return {
        "carrera": {"id": carrera.id, "nombre": carrera.nombre},
        "periodo_oferta": {"anio": p.periodo[0], "semestre": p.periodo[1]},
        "inicio": {"anio": p.inicio[0], "semestre": p.inicio[1]},
        "avance": avance(carrera, aprobadas),
        "objetivo": objetivo.evaluar(p, planes),
        "planes": planes,
    }


def seguir(carrera: Carrera, aprobadas: set[str], prefs: Preferencias, fijas: list[Fija], completar: bool = False) -> dict:
    """Una ruta guardada, puesta al día: respeta la ubicación de cada materia mientras se pueda, reubica las que
    no y explica por qué. Con `completar`, además ubica las que la ruta no tiene. Los semestres que ya pasaron
    quedan afuera, salvo que se haya armado desde antes a propósito."""
    per = periodo_actual()
    actual = (int(per["anio"]), int(per["semestre"]))
    pedido = (prefs.inicio_anio, prefs.inicio_semestre) if prefs.inicio_anio and prefs.inicio_semestre else actual
    inicio = pedido if prefs.desde_antes else max(pedido, actual)
    p = Planificador(carrera, aprobadas, prefs.model_copy(update={"inicio_anio": inicio[0], "inicio_semestre": inicio[1]}),
                     fijas, completar)
    plan = p.planificar("camino_critico")
    while plan["semestres"] and not plan["semestres"][0]["materias"]:
        plan["semestres"].pop(0)
    plan.update(estrategia="propia", descripcion="Tu ruta", cantidad_semestres=len(plan["semestres"]))

    donde = {m["id"]: (s, m) for s in reversed(plan["semestres"]) for m in s["materias"] if not m["continuacion"]}
    avisos = []
    for mid, motivo in p.avisos.items():
        f, texto = p.fijas[mid], objetivo.etiqueta
        s, m = donde.get(mid, (None, None))
        if s and (s["anio"], s["semestre"]) == (f.anio, f.semestre):
            avisos.append(f"{p.m[mid].nombre}: {motivo}. Quedó en {m['clave']}.")
        else:
            avisos.append(f"{p.m[mid].nombre} no va en el {texto(f.anio, f.semestre)}: {motivo}. "
                          + (f"Pasó al {texto(s['anio'], s['semestre'])}." if s else "Quedó sin ubicar."))
    return {
        "carrera": {"id": carrera.id, "nombre": carrera.nombre},
        "periodo_oferta": {"anio": actual[0], "semestre": actual[1]},
        "inicio": {"anio": inicio[0], "semestre": inicio[1]},
        "avance": avance(carrera, aprobadas),
        "objetivo": None,
        "planes": [plan],
        "proximo": {"anio": p.proximo.anio, "semestre": p.proximo.semestre, "pendientes": p.proximo.pendientes},
        "avisos": avisos,
        "materias": [{"id": mid, "anio": s["anio"], "semestre": s["semestre"], "comision": m["clave"]}
                     for mid, (s, m) in donde.items()],
    }
