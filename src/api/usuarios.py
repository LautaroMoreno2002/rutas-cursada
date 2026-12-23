"""Datos del usuario guardados en JSON: un archivo por usuario en data/usuarios/<id>.json
y las reseñas de aulas/comisiones en data/resenas.json."""
from __future__ import annotations

import re
import threading
import uuid
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints, model_validator

from api import almacen, config
from api.planificador import Fija, Preferencias

ESTADOS = Literal["aprobada", "regular", "cursando", "libre"]


def ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ------------------------------------------------------------------ #
# Esquemas
# ------------------------------------------------------------------ #
Nombre = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Clave = Annotated[str, StringConstraints(min_length=8, max_length=128)]
Carreras = Annotated[list[str], Field(min_length=1, description="ids, ej. licenciatura-en-sistemas")]


class UsuarioNuevo(BaseModel):
    nombre: Nombre
    email: EmailStr
    clave: Clave
    carreras: Carreras
    preferencias: Preferencias = Field(default_factory=Preferencias)


class UsuarioCambios(BaseModel):
    nombre: Nombre | None = None
    email: EmailStr | None = None
    carreras: Carreras | None = None
    anios_regularidad: int | None = Field(None, ge=0, le=10, description="Cuántos años dura una regularizada. 0 = sin aviso")


class MateriaUsuario(BaseModel):
    estado: ESTADOS = "aprobada"
    nota: float | None = Field(None, ge=0, le=10)
    anio: int | None = Field(None, ge=1990, le=2100)
    semestre: int | None = Field(None, ge=1, le=2)
    comision: str | None = None

    @model_validator(mode="after")
    def _aprobar(self):
        if self.estado == "aprobada" and self.nota is not None and self.nota < 4:
            raise ValueError("para aprobar, la nota tiene que ser 4 o más")
        return self


NombreRuta = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Materias = Annotated[list[Fija], Field(max_length=200, description="Dónde va cada materia. Si dos se superponen, "
                                                                   "queda la primera de la lista")]


class RutaNueva(BaseModel):
    nombre: NombreRuta = "Mi ruta"
    preferencias: Preferencias = Field(default_factory=Preferencias)
    materias: Materias = Field(default_factory=list)
    completar: bool = Field(False, description="Ubicar también las que no están en `materias`")
    elegir: bool = Field(True, description="Que pase a ser la ruta elegida. La primera lo es siempre")


class RutaCambios(BaseModel):
    nombre: NombreRuta | None = None
    preferencias: Preferencias | None = None
    materias: Materias | None = None
    completar: bool = False


class ResenaNueva(BaseModel):
    usuario_id: str | None = None
    carrera_id: str | None = None
    materia_id: str | None = None
    comision: str | None = None
    aula: str | None = Field(None, max_length=60)
    puntaje: int = Field(ge=1, le=5)
    comentario: str | None = Field(None, max_length=2000)


# ------------------------------------------------------------------ #
# Usuarios
# ------------------------------------------------------------------ #
_ID = re.compile(r"^[a-f0-9]{8,32}$")
emails = threading.Lock()   # evita dos cuentas con el mismo email si se registran a la vez


def _ruta(uid: str):
    if not _ID.match(uid):
        return None
    return config.USUARIOS_DIR / f"{uid}.json"


def _todos() -> list[dict]:
    return [almacen.leer(a, {}) for a in config.USUARIOS_DIR.glob("*.json")] if config.USUARIOS_DIR.exists() else []


def cantidad() -> int:
    return len(_todos())


def por_email(email: str) -> dict | None:
    """Solo cuentas con contraseña: ignora los usuarios de versiones anteriores, que no tenían."""
    return next((u for u in _todos() if u.get("clave") and (u.get("email") or "") == email.lower()), None)


def publico(u: dict) -> dict:
    """Lo que ve el propio usuario: todo menos la contraseña, las sesiones y el código para recuperarla.
    De las rutas va solo cuál eligió: el detalle se pide aparte."""
    res = {k: v for k, v in u.items() if k not in ("clave", "sesiones", "recuperar", "planes")}
    carreras = {*(u.get("rutas") or {}), *(u.get("planes") or {})}
    res["rutas"] = {c: r["elegida"] for c in carreras if (r := rutas(u, c))["lista"]}
    return res


def obtener(uid: str) -> dict | None:
    ruta = _ruta(uid)
    return almacen.leer(ruta) if ruta else None


def crear(datos: UsuarioNuevo, clave_cifrada: str) -> dict | None:
    """Devuelve None si el email ya está registrado."""
    with emails:
        if por_email(datos.email):
            return None
        u = {"id": uuid.uuid4().hex[:12], **datos.model_dump(), "email": datos.email.lower(), "clave": clave_cifrada,
             "foto": None, "materias": {}, "sesiones": {}, "creado_en": ahora(), "actualizado_en": ahora()}
        almacen.escribir(_ruta(u["id"]), u)
    return u


def modificar(uid: str, cambio) -> dict | None:
    """`cambio(usuario)` modifica el dict en el lugar."""
    ruta = _ruta(uid)
    if not ruta or not ruta.exists():
        return None

    def aplicar(u):
        cambio(u)
        u["actualizado_en"] = ahora()
        return u

    return almacen.actualizar(ruta, aplicar)


def borrar(uid: str) -> bool:
    ruta = _ruta(uid)
    if not ruta or not ruta.exists():
        return False
    with almacen.lock(ruta):
        ruta.unlink()
    return True


def cursadas(u: dict) -> set[str]:
    """Regularizadas o aprobadas: con cualquiera de las dos se puede cursar la siguiente.
    Se guardan por materia, así una materia compartida por dos carreras se informa una sola vez."""
    return {k for k, v in (u.get("materias") or {}).items() if v.get("estado") in ("aprobada", "regular")}


# ------------------------------------------------------------------ #
# Rutas guardadas: varias por carrera, una elegida
# ------------------------------------------------------------------ #
MAX_RUTAS = 20


def rutas(u: dict, carrera_id: str) -> dict:
    """{"elegida": id, "lista": [{id, nombre, preferencias, materias, guardado_en}]}"""
    if carrera_id in (u.get("rutas") or {}):
        return u["rutas"][carrera_id]
    anterior = (u.get("planes") or {}).get(carrera_id)      # antes había un solo plan por carrera
    return {"elegida": "1", "lista": [{"id": "1", "nombre": "Mi plan", **anterior}]} if anterior else {"elegida": None, "lista": []}


def cambiar_rutas(uid: str, carrera_id: str, cambio) -> dict:
    """`cambio(rutas)` modifica las de esa carrera en el lugar. Devuelve el usuario."""
    def aplicar(u):
        r = rutas(u, carrera_id)
        cambio(r)
        u.setdefault("rutas", {})[carrera_id] = r
        (u.get("planes") or {}).pop(carrera_id, None)

    return modificar(uid, aplicar)


def nombre_libre(nombre: str, lista: list[dict]) -> str:
    """'Mi ruta', 'Mi ruta (2)'..."""
    usados, n, libre = {r["nombre"] for r in lista}, 2, nombre
    while libre in usados:
        libre, n = f"{nombre[:54]} ({n})", n + 1
    return libre


def notas(u: dict, ids) -> dict:
    """Aprobadas, regularizadas que esperan el final y promedio (sin aplazos) de esas materias."""
    mats = [v for k, v in (u.get("materias") or {}).items() if k in ids]
    aprobadas = [m for m in mats if m.get("estado") == "aprobada"]
    con_nota = [m["nota"] for m in aprobadas if m.get("nota") is not None]
    return {"aprobadas": len(aprobadas), "finales_pendientes": sum(m.get("estado") == "regular" for m in mats),
            "con_nota": len(con_nota), "promedio": round(sum(con_nota) / len(con_nota), 2) if con_nota else None}


# ------------------------------------------------------------------ #
# Reseñas
# ------------------------------------------------------------------ #
def listar_resenas(**filtros) -> list[dict]:
    res = almacen.leer(config.RESENAS_JSON, []) or []
    for campo, valor in filtros.items():
        if valor is not None:
            res = [r for r in res if str(r.get(campo) or "").lower() == str(valor).lower()]
    return res


def crear_resena(datos: ResenaNueva) -> dict:
    r = {"id": uuid.uuid4().hex[:12], **datos.model_dump(), "creado_en": ahora()}
    almacen.actualizar(config.RESENAS_JSON, lambda lista: (lista or []) + [r], defecto=[])
    return r


def borrar_resena(rid: str) -> bool:
    borrada = False

    def quitar(lista):
        nonlocal borrada
        nueva = [r for r in (lista or []) if r.get("id") != rid]
        borrada = len(nueva) != len(lista or [])
        return nueva

    almacen.actualizar(config.RESENAS_JSON, quitar, defecto=[])
    return borrada
