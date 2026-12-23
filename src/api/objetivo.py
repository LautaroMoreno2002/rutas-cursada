"""
Fecha para recibirse: ¿se llega con estas preferencias? Si no, por qué y qué cambiar.

Los motivos salen de cuentas que no dependen del camino elegido (por eso, si una falla, la fecha es
imposible): la cadena de correlativas, los semestres en que se dicta cada materia, los horarios del
alumno y la cantidad de materias que entran por semestre.
"""
from __future__ import annotations

from math import ceil

from api.datos import horario_habitual
from api.normalizacion import NOMBRE_DIA

LIBRE = {"trabaja": False, "turnos": [], "dias": [], "horarios": []}       # cualquier día y horario
SIN_TOPE = 40


def etiqueta(anio: int, sem: int) -> str:
    return f"{sem}° semestre {anio}"


def _sumar(inicio: tuple[int, int], n: int) -> tuple[int, int]:
    """El semestre que está `n` lugares después de `inicio`."""
    k = inicio[0] * 2 + inicio[1] - 1 + n
    return k // 2, k % 2 + 1


def termina_en(plan: dict, meta: tuple[int, int]) -> bool:
    if plan["sin_ubicar"] or not plan["semestres"]:
        return False
    ultimo = plan["semestres"][-1]
    return (ultimo["anio"], ultimo["semestre"]) <= meta


def _lo_antes_posible(p, se_abre) -> tuple[int | None, dict[str, int], set[str]]:
    """Cursa todo lo habilitado en cada semestre, sin límite de materias ni superposiciones: es el
    mínimo posible. Devuelve (semestres, en cuál termina cada materia, las que nunca se pueden cursar)."""
    aprobadas, pendientes = set(p.aprobadas_ini), set(p.m) - p.aprobadas_ini
    fin: dict[str, int] = {}
    en_curso: set[str] = set()
    quietos = 0
    for k in range(SIN_TOPE):
        anio, sem = _sumar(p.inicio, k)
        nuevas = {x for x in pendientes - en_curso if p.habilitada(p.m[x], aprobadas) and se_abre(p.m[x], anio, sem)}
        terminan = en_curso | {x for x in nuevas if not p.m[x].anual}
        en_curso = nuevas - terminan
        fin.update({x: k for x in terminan})
        aprobadas |= terminan
        pendientes -= terminan
        if not pendientes:
            return k + 1, fin, set()
        quietos = 0 if nuevas or terminan else quietos + 1
        if quietos >= 2:
            break
    return None, fin, pendientes


def _cadena(p, fin: dict[str, int]) -> list[str]:
    """La cadena de correlativas que define cuándo se termina."""
    actual = max(fin, key=lambda x: (fin[x], p.m[x].nombre))
    cadena = [actual]
    while previas := [c for c in p.m[actual].correlativas if c in fin and c not in cadena]:
        actual = max(previas, key=lambda x: (fin[x], p.m[x].nombre))
        cadena.append(actual)
    return [p.m[x].nombre + (" (anual)" if p.m[x].anual else "") for x in reversed(cadena)]


def _lista(nombres: list[str], tope: int = 6) -> str:
    resto = len(nombres) - tope
    return ", ".join(nombres[:tope]) + (f" y {resto} más" if resto > 0 else "")


def _sin_comision(p) -> list:
    """Materias pendientes sin ninguna comisión en los horarios del alumno."""
    return [m for x, m in p.m.items() if x not in p.aprobadas_ini
            and not any(p.opciones(m, *_sumar(p.inicio, k)) for k in range(4))]


def _horario_que_falta(p, materias: list) -> tuple[str, dict] | None:
    """Horarios que habría que sumar para poder cursar `materias`: (texto, cambios)."""
    libres = p.prefs.libres()
    nuevos: list[tuple[int, str, str]] = []
    for m in materias:
        opciones = []
        for com in p.oferta.get(m.id) or horario_habitual(p.c, m):
            fuera = {(c.dia, c.inicio, c.fin) for c in com.clases if c.sincronica
                     and not any(a <= c.inicio and c.fin <= b for a, b in libres.get(c.dia, []))}
            opciones.append(sorted(fuera - set(nuevos)))
        if not opciones:
            return None
        nuevos += min(opciones, key=lambda o: (len(o), o))
    if not nuevos or len(nuevos) > 3:
        return None
    texto = " y ".join(f"{NOMBRE_DIA[d].lower()} de {a} a {b}" for d, a, b in nuevos)
    franjas = [(d, max(a, "07:00"), min(b, "23:00")) for d, fs in libres.items() for a, b in fs] + nuevos
    return texto, {"horarios": [{"dia": d, "desde": a, "hasta": b} for d, a, b in sorted(franjas)]}


def _motivos(p, semestres: int) -> list[str]:
    """Por qué no se puede terminar en `semestres`. Vacío si ninguna cuenta lo impide."""
    def fecha(n):
        return etiqueta(*_sumar(p.inicio, n - 1))

    # 1. Solo correlativas y anuales: no depende de lo que elija el alumno
    minimo, fin, _ = _lo_antes_posible(p, lambda m, a, s: m.se_inscribe(s))
    res = []
    if minimo and minimo > semestres:
        cadena = _cadena(p, fin)
        res.append(f"Por las correlativas{' y las anuales' if '(anual)' in ' '.join(cadena) else ''} hacen falta al menos "
                   f"{minimo} semestres, aunque curses todo lo que se habilita: lo más pronto es el {fecha(minimo)}. "
                   f"{'La cadena más larga es' if len(cadena) > 1 else 'Lo define'} {' → '.join(cadena)}."
                   + (" Las anuales se empiezan solo en un 1° semestre." if "(anual)" in " ".join(cadena) else ""))

    # 2. En qué semestre se dicta cada materia
    libre = p.con(**LIBRE, permitir_sin_horario=True)
    minimo, _, _ = _lo_antes_posible(libre, lambda m, a, s: bool(libre.opciones(m, a, s)))
    if not res and minimo and minimo > semestres:
        res.append("Según la última oferta, hay materias que se dictan en un solo semestre del año, y esperar a que "
                   f"abran suma tiempo: lo más pronto es el {fecha(minimo)}.")
    por_plan = bool(res)

    # 3. Los horarios del alumno
    pendientes = [m for x, m in p.m.items() if x not in p.aprobadas_ini]
    sin_lugar = [m.nombre for m in _sin_comision(p)]
    if sin_lugar:
        una = len(sin_lugar) == 1
        res.append(f"{'Esta materia no tiene' if una else 'Estas materias no tienen'} comisiones en tus días y horarios: "
                   f"{_lista(sin_lugar)}.")
    elif not por_plan:
        minimo, _, _ = _lo_antes_posible(p, lambda m, a, s: bool(p.opciones(m, a, s)))
        if minimo and minimo > semestres:
            res.append(f"Con tus días y horarios, algunas materias abren más tarde: lo más pronto es el {fecha(minimo)}.")

    if por_plan:
        return res

    # 4. Cuánto entra por semestre (una anual ocupa lugar en dos)
    lugares = sum(2 if m.anual else 1 for m in pendientes)
    hacen_falta = ceil(lugares / semestres)
    if hacen_falta > p.prefs.max_materias:
        res.append(f"Te faltan {len(pendientes)} materias en {semestres} {'semestre' if semestres == 1 else 'semestres'}: "
                   f"son al menos {hacen_falta} por semestre y elegiste {p.prefs.max_materias}.")
    tope = p.prefs.max_horas_semanales
    horas = sum((m.carga_semanal or 0) * (2 if m.anual else 1) for m in pendientes)
    if tope and horas > tope * semestres:
        res.append(f"Son unas {ceil(horas / semestres)} horas por semana y pusiste un máximo de {tope:g}.")
    return res


def _sugerencias(p, meta: tuple[int, int], semestres: int, planes: list[dict]) -> list[dict]:
    """Cambios con los que sí se llega. Cada uno se prueba armando el camino."""
    prefs, res = p.prefs, []

    def probar(texto: str, **cambios) -> bool:
        q = p.con(**cambios)
        if _motivos(q, semestres):
            return False
        for estrategia in ("camino_critico", "itinerario"):
            plan = q.planificar(estrategia)
            if termina_en(plan, meta):
                res.append({"texto": texto, "finaliza": plan["finaliza"], "cambios": cambios})
                return True
        return False

    def mas_materias(texto: str, **otros) -> bool:
        return any(probar(texto.format(n), max_materias=n, **otros) for n in range(prefs.max_materias + 1, 9))

    sin_horas = {"max_horas_semanales": None} if prefs.max_horas_semanales else {}
    acota = any(getattr(prefs, k) for k in LIBRE)
    if not (sin_horas and probar("Sacar el máximo de horas por semana", **sin_horas)):
        mas_materias("Cursar {} materias por semestre" + (", sin máximo de horas" if sin_horas else ""), **sin_horas)
    trabadas = _sin_comision(p)
    falta = _horario_que_falta(p, trabadas) if trabadas else None
    if falta and not probar(f"Sumar el {falta[0]}", **falta[1], **sin_horas):
        mas_materias("Cursar {} materias por semestre y sumar el " + falta[0], **falta[1], **sin_horas)
    if acota and not (falta and res):
        probar("Cursar en cualquier día y turno", **LIBRE)
    if not res and acota:
        mas_materias("Cursar {} materias por semestre, en cualquier día y turno", **LIBRE, **sin_horas)

    # Otra fecha: con estas preferencias o, si así no se completa la carrera, sin límites de horario
    otros, aclaracion = {}, "sin cambiar lo demás"
    completos = [x for x in planes if x["semestres"] and not x["sin_ubicar"]]
    if not completos and not res and (acota or sin_horas):
        otros, aclaracion = {**LIBRE, **sin_horas}, "cursando en cualquier día y turno"
        if falta:
            otros, aclaracion = {**falta[1], **sin_horas}, f"sumando el {falta[0]}"
        completos = [x for x in [p.con(**otros).planificar("camino_critico")] if x["semestres"] and not x["sin_ubicar"]]
    if completos:
        u = min((x["semestres"][-1] for x in completos), key=lambda s: (s["anio"], s["semestre"]))
        res.append({"texto": f"Terminar en el {etiqueta(u['anio'], u['semestre'])}, {aclaracion}", "finaliza": u["etiqueta"],
                    "cambios": {"terminar_anio": u["anio"], "terminar_semestre": u["semestre"], **otros}})
    return res


def evaluar(p, planes: list[dict]) -> dict | None:
    """Resultado de la fecha elegida, o None si no se eligió ninguna."""
    meta = p.prefs.meta()
    if not meta:
        return None
    res = {"anio": meta[0], "semestre": meta[1], "etiqueta": etiqueta(*meta), "viable": True, "imposible": False,
           "motivos": [], "sugerencias": []}
    if not set(p.m) - p.aprobadas_ini or any(termina_en(x, meta) for x in planes):
        return res
    res["viable"] = False
    semestres = (meta[0] - p.inicio[0]) * 2 + meta[1] - p.inicio[1] + 1
    if semestres < 1:
        res["motivos"] = [f"Es anterior al semestre en que empezás ({etiqueta(*p.inicio)})."]
    else:
        res["motivos"] = _motivos(p, semestres)
    res["imposible"] = bool(res["motivos"])
    if not res["motivos"]:
        res["motivos"] = ["La cantidad de materias alcanza, pero entre correlativas y horarios que se superponen "
                          "ningún camino de los que probamos llega a esa fecha."]
    res["sugerencias"] = _sugerencias(p, meta, max(semestres, 1), planes)
    return res
