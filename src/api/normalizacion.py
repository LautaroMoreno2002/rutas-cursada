"""
Utilidades de normalización de textos de la UNGS.

Los nombres de materias no son consistentes entre las distintas páginas:
  - Plan de estudios:  "Especificaciones y Verificación de Software"
  - Itinerario:        "Especificación y verificación de software"
  - Oferta (PDF):      "ESPECIFICACIONES Y VERIFICACIÓN DE SOFTWARE (A0xxx)"

Por eso todas las comparaciones se hacen sobre una clave normalizada y,
si no hay coincidencia exacta, con similitud difusa.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import time
from difflib import SequenceMatcher

# ------------------------------------------------------------------ #
# Texto
# ------------------------------------------------------------------ #

def limpiar_espacios(texto: str | None) -> str:
    return re.sub(r"\s+", " ", texto or "").strip()


def sin_acentos(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def clave(nombre: str | None) -> str:
    """Clave de comparación: minúsculas, sin acentos ni signos, espacios simples.

    >>> clave("  Álgebra   Lineal ")
    'algebra lineal'
    >>> clave("PROGRAMACIÓN III (A0123)")
    'programacion iii'
    """
    texto = limpiar_espacios(nombre)
    texto = re.sub(r"\s*\([A-Z]{1,2}\d{3,5}\)\s*$", "", texto)  # código al final
    texto = sin_acentos(texto).lower()
    texto = texto.replace("*", " ")
    texto = re.sub(r"[^a-z0-9: ]+", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def slugify(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", sin_acentos(texto).lower()).strip("-")


def similitud(a: str, b: str) -> float:
    return SequenceMatcher(None, clave(a), clave(b)).ratio()


_RE_NUMERAL = re.compile(r"\b(i{1,3}|iv|v|vi{0,3}|ix|x|\d+)$")


def _numeral(k: str) -> str:
    m = _RE_NUMERAL.search(k)
    return m.group(1) if m else ""


def mejor_coincidencia(nombre: str, candidatos: dict[str, object], umbral: float = 0.86):
    """Busca `nombre` entre las claves normalizadas de `candidatos`.

    `candidatos` es {clave_normalizada: valor}. Devuelve el valor o None.
    Nunca confunde "Programación I" con "Programación II": si el numeral
    final difiere, no hay coincidencia.
    """
    k = clave(nombre)
    if k in candidatos:
        return candidatos[k]
    mejor, puntaje = None, 0.0
    num = _numeral(k)
    for kc, valor in candidatos.items():
        if _numeral(kc) != num:
            continue
        p = SequenceMatcher(None, k, kc).ratio()
        if p > puntaje:
            mejor, puntaje = valor, p
    return mejor if puntaje >= umbral else None


# ------------------------------------------------------------------ #
# Días y horarios
# ------------------------------------------------------------------ #

DIAS = {
    "lunes": 1, "martes": 2, "miercoles": 3, "jueves": 4,
    "viernes": 5, "sabado": 6, "domingo": 7,
}
NOMBRE_DIA = {1: "Lunes", 2: "Martes", 3: "Miércoles", 4: "Jueves",
              5: "Viernes", 6: "Sábado", 7: "Domingo"}


def parsear_dia(texto: str | None) -> int | None:
    k = sin_acentos(limpiar_espacios(texto)).lower()
    for nombre, numero in DIAS.items():
        if k.startswith(nombre[:3]):
            return numero
    return None


def _a_time(h: str, m: str | None) -> time:
    hora, minuto = int(h), int(m or 0)
    # "16:59" -> se redondea al minuto siguiente (17:00) para la grilla
    if minuto == 59:
        hora, minuto = hora + 1, 0
    if hora >= 24:
        hora, minuto = 23, 59
    return time(hora, minuto)


def parsear_horario(texto: str | None) -> tuple[time, time] | None:
    """'14:00 a 16:59' -> (14:00, 17:00); '18 a 22' -> (18:00, 22:00)."""
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(?:a|-|hs? a|–)\s*(\d{1,2})(?::(\d{2}))?", texto or "")
    if not m:
        return None
    inicio = _a_time(m.group(1), m.group(2))
    fin = _a_time(m.group(3), m.group(4))
    if fin <= inicio:
        return None
    return inicio, fin


def formato_hora(t: time) -> str:
    return f"{t.hour}" if t.minute == 0 else f"{t.hour}:{t.minute:02d}"


# ------------------------------------------------------------------ #
# Correlativas
# ------------------------------------------------------------------ #

SEPARADORES = r"\s*[□•|→·;,\-–—]\s*"


def extraer_correlativas(texto: str | None, nombres_plan: list[str]) -> tuple[list[str], int | None]:
    """Devuelve (nombres de correlativas, cantidad mínima de materias o None).

    En vez de cortar por guiones (que fallan con "Programación III- Matemática"
    o con nombres que contienen guiones), se buscan los nombres conocidos del
    plan dentro del texto, del más largo al más corto. Lo que sobra se
    intenta asociar por similitud.
    """
    texto = limpiar_espacios(texto)
    if not texto or clave(texto) in ("ninguna", "no tiene", "sin correlativas"):
        return [], None

    cantidad = None
    m = re.search(r"(\d+)\s*(?:\([^)]*\))?\s*materias", texto, re.I)
    if m:
        cantidad = int(m.group(1))
        texto = texto[: m.start()] + texto[m.end():]

    restante = " " + clave(texto) + " "
    encontrados: list[tuple[int, str]] = []
    for nombre in sorted(nombres_plan, key=lambda n: len(clave(n)), reverse=True):
        k = clave(nombre)
        idx = restante.find(" " + k + " ")
        if idx >= 0:
            encontrados.append((idx, nombre))
            restante = restante[:idx] + " " + "#" * len(k) + " " + restante[idx + len(k) + 2:]

    # Fragmentos no reconocidos: se intenta por similitud
    claves_plan = {clave(n): n for n in nombres_plan}
    for frag in re.split(r"#+", restante):
        for parte in re.split(SEPARADORES, frag):
            parte = parte.strip()
            if len(parte) <= 3:
                continue
            nombre = mejor_coincidencia(parte, claves_plan, umbral=0.8)
            if nombre and nombre not in [n for _, n in encontrados]:
                encontrados.append((restante.find(parte), nombre))

    encontrados.sort()
    return [n for _, n in encontrados], cantidad
