"""Datos del usuario guardados en JSON: un archivo por usuario en data/usuarios/<id>.json
y las reseñas de aulas/comisiones en data/resenas.json."""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from api import almacen, config

ESTADOS = Literal["aprobada", "regular", "cursando", "libre"]


def ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ------------------------------------------------------------------ #
# Esquemas
# ------------------------------------------------------------------ #
class UsuarioNuevo(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    email: EmailStr | None = None
    carrera_id: str | None = Field(None, description="Ej. licenciatura-en-sistemas")


class UsuarioCambios(BaseModel):
    nombre: str | None = Field(None, min_length=1, max_length=120)
    email: EmailStr | None = None
    carrera_id: str | None = None


class MateriaUsuario(BaseModel):
    estado: ESTADOS = "aprobada"
    nota: float | None = Field(None, ge=0, le=10)
    anio: int | None = Field(None, ge=1990, le=2100)
    semestre: int | None = Field(None, ge=1, le=2)
    comision: str | None = None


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


def _ruta(uid: str):
    if not _ID.match(uid):
        return None
    return config.USUARIOS_DIR / f"{uid}.json"


def listar() -> list[dict]:
    if not config.USUARIOS_DIR.exists():
        return []
    res = []
    for archivo in sorted(config.USUARIOS_DIR.glob("*.json")):
        u = almacen.leer(archivo, {})
        if u:
            res.append(resumen(u))
    return sorted(res, key=lambda u: u["creado_en"])


def resumen(u: dict) -> dict:
    aprobadas = [k for k, v in u.get("materias", {}).items() if v.get("estado") == "aprobada"]
    return {k: u.get(k) for k in ("id", "nombre", "email", "carrera_id", "creado_en", "actualizado_en")} | {
        "materias_aprobadas": len(aprobadas)}


def obtener(uid: str) -> dict | None:
    ruta = _ruta(uid)
    return almacen.leer(ruta) if ruta else None


def crear(datos: UsuarioNuevo) -> dict:
    uid = uuid.uuid4().hex[:12]
    u = {"id": uid, **datos.model_dump(), "creado_en": ahora(), "actualizado_en": ahora(),
         "materias": {}, "preferencias": {}}
    almacen.escribir(_ruta(uid), u)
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


def aprobadas(u: dict) -> set[str]:
    return {k for k, v in (u.get("materias") or {}).items() if v.get("estado") == "aprobada"}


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
