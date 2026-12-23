"""Datos del estudiante: su cuenta, sesiones, materias y rutas, y las reseñas de aulas y comisiones.

El resto de la API trabaja con un dict por usuario. Acá se arma a partir de las tablas y, después de
un cambio, se guarda solo lo que cambió (ver `modificar`).

Una sola cuenta administra la web (los usuarios, importar horarios y elegir el período vigente). Se indica desde la raíz del
repo, con la cuenta ya creada en la web:

    python src/api/usuarios.py admin yo@mail.com
"""
from __future__ import annotations

import copy
import json
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal

if __name__ == "__main__":      # python src/api/usuarios.py
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic import BaseModel, EmailStr, Field, StringConstraints, model_validator

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from api import config, datos
from api.planificador import Fija, Preferencias
from db import db, tablas as t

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


class CambiosDeAdmin(BaseModel):
    """Lo que quien administra puede cambiar de otra cuenta."""
    nombre: Nombre | None = None
    email: EmailStr | None = None
    desactivado: bool | None = Field(None, description="true: se cierran sus sesiones y no puede ingresar. No se borra nada")


class MateriaUsuario(BaseModel):
    estado: ESTADOS = "aprobada"
    nota: float | None = Field(None, ge=0, le=10)
    anio: int | None = Field(None, ge=1990, le=2100)
    semestre: int | None = Field(None, ge=1, le=2)
    comision: str | None = Field(None, max_length=300)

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
    guardar: bool = Field(True, description="false: devuelve cómo quedaría, sin guardarla")


class ResenaNueva(BaseModel):
    carrera_id: str | None = None
    materia_id: str | None = Field(None, max_length=150)
    comision: str | None = Field(None, max_length=300)
    aula: str | None = Field(None, max_length=60)
    puntaje: int = Field(ge=1, le=5)
    comentario: str | None = Field(None, max_length=2000)


# ------------------------------------------------------------------ #
# Usuarios
# ------------------------------------------------------------------ #
class EmailRepetido(Exception):
    pass


_COLUMNAS = [c.name for c in t.usuario.columns if c.name != "id"]
_DETALLE = ("estado", "nota", "anio", "semestre", "comision")        # de cada materia


def _leer(con, uid: str, para_cambiar: bool = False) -> dict | None:
    """{**columnas, sesiones: {huella: vence}, materias: {id: {estado, ...}}, rutas: {carrera: {elegida, lista}}}"""
    consulta = select(t.usuario).where(t.usuario.c.id == uid)
    fila = con.execute(consulta.with_for_update() if para_cambiar else consulta).mappings().first()
    if not fila:
        return None
    u = dict(fila)
    u["sesiones"] = dict(con.execute(select(t.sesion.c.huella, t.sesion.c.vence).where(t.sesion.c.usuario_id == uid)).all())
    u["materias"] = {f["materia_id"]: {k: f[k] for k in _DETALLE} for f in
                     con.execute(select(t.usuario_materia).where(t.usuario_materia.c.usuario_id == uid)).mappings()}
    u["rutas"] = {}
    for f in con.execute(select(t.ruta).where(t.ruta.c.usuario_id == uid).order_by(t.ruta.c.orden)).mappings():
        r = u["rutas"].setdefault(f["carrera_id"], {"elegida": None, "lista": []})
        r["lista"].append({k: f[k] for k in ("id", "nombre", "preferencias", "materias", "guardado_en")})
        if f["elegida"]:
            r["elegida"] = f["id"]
    return u


def _filas(u: dict) -> dict:
    """Las filas de cada tabla que depende del usuario: {tabla: {clave: fila}}."""
    return {
        t.sesion: {(h,): {"huella": h, "vence": v} for h, v in (u.get("sesiones") or {}).items()},
        t.usuario_materia: {(m,): {"materia_id": m, **{k: d.get(k) for k in _DETALLE}} for m, d in (u.get("materias") or {}).items()},
        t.ruta: {(c, r["id"]): {"carrera_id": c, "id": r["id"], "orden": i, "elegida": r["id"] == rs["elegida"], "nombre": r["nombre"],
                                "preferencias": r.get("preferencias"), "materias": r.get("materias") or [],
                                "guardado_en": r.get("guardado_en")}
                 for c, rs in (u.get("rutas") or {}).items() for i, r in enumerate(rs["lista"])},
    }


_CLAVES = {t.sesion: ("huella",), t.usuario_materia: ("materia_id",), t.ruta: ("carrera_id", "id")}


def _guardar(con, antes: dict, u: dict) -> None:
    """Escribe solo las diferencias entre `antes` y `u`."""
    uid = u["id"]
    cambios = {k: u.get(k) for k in _COLUMNAS if u.get(k) != antes.get(k)}
    if cambios:
        con.execute(update(t.usuario).where(t.usuario.c.id == uid).values(cambios))
    viejas = _filas(antes)
    for tabla, nuevas in _filas(u).items():
        for clave in [k for k, f in viejas[tabla].items() if nuevas.get(k) != f]:
            con.execute(delete(tabla).where(tabla.c.usuario_id == uid, *(tabla.c[n] == v for n, v in zip(_CLAVES[tabla], clave))))
        agregar = [{"usuario_id": uid, **f} for k, f in nuevas.items() if viejas[tabla].get(k) != f]
        if agregar:
            con.execute(insert(tabla), agregar)


def _agregar(con, u: dict) -> None:
    con.execute(insert(t.usuario).values({"id": u["id"], **{k: u.get(k) for k in _COLUMNAS}}))
    _guardar(con, {**u, "sesiones": {}, "materias": {}, "rutas": {}}, u)


def cantidad() -> int:
    with db.leer() as con:
        return con.execute(select(func.count()).select_from(t.usuario)).scalar()


def listar(uid: str | None = None) -> list[dict]:
    """Para quien administra. Sin sus notas, y sin nada que sirva para entrar en su lugar."""
    def cuantas(tabla):
        return select(func.count()).where(tabla.c.usuario_id == t.usuario.c.id).scalar_subquery()

    columnas = (t.usuario.c[k] for k in ("id", "nombre", "email", "carreras", "admin", "desactivado", "clave_temporal",
                                         "creado_en", "ultimo_ingreso"))
    consulta = select(*columnas, cuantas(t.usuario_materia).label("materias"), cuantas(t.ruta).label("rutas"))
    if uid:
        consulta = consulta.where(t.usuario.c.id == uid)
    with db.leer() as con:
        return [dict(f) for f in con.execute(consulta.order_by(func.lower(t.usuario.c.nombre), t.usuario.c.email)).mappings()]


def por_email(email: str) -> dict | None:
    with db.leer() as con:
        uid = con.execute(select(t.usuario.c.id).where(t.usuario.c.email == email.lower())).scalar()
        return _leer(con, uid) if uid else None


def publico(u: dict) -> dict:
    """Lo que ve el propio usuario: todo menos la contraseña, las sesiones y el código para recuperarla.
    De las rutas va solo cuál eligió: el detalle se pide aparte."""
    res = {k: v for k, v in u.items() if k not in ("clave", "sesiones", "recuperar")}
    res["rutas"] = {c: r["elegida"] for c, r in u["rutas"].items() if r["lista"]}
    return res


def obtener(uid: str) -> dict | None:
    with db.leer() as con:
        return _leer(con, uid)


def crear(nuevo: UsuarioNuevo, clave_cifrada: str) -> dict | None:
    """Devuelve None si el email ya está registrado."""
    u = {"id": uuid.uuid4().hex[:12], **nuevo.model_dump(), "email": nuevo.email.lower(), "clave": clave_cifrada,
         "foto": None, "anios_regularidad": None, "recuperar": None, "materias": {}, "sesiones": {}, "rutas": {},
         "creado_en": ahora(), "actualizado_en": ahora()}
    try:
        with db.escribir() as con:
            _agregar(con, u)
    except IntegrityError:      # el email es único en la base
        return None
    return u


def modificar(uid: str, cambio) -> dict | None:
    """`cambio(usuario)` modifica el dict en el lugar. La fila queda reservada hasta terminar, así dos pedidos
    a la vez no se pisan. EmailRepetido si el email nuevo ya es de otra cuenta."""
    try:
        with db.escribir() as con:
            u = _leer(con, uid, para_cambiar=True)
            if not u:
                return None
            antes = copy.deepcopy(u)
            cambio(u)
            u["actualizado_en"] = ahora()
            _guardar(con, antes, u)
            return u
    except IntegrityError as e:
        raise EmailRepetido from e


def borrar(uid: str) -> bool:
    with db.escribir() as con:
        return bool(con.execute(delete(t.usuario).where(t.usuario.c.id == uid)).rowcount)


def poner_admin(email: str) -> bool:
    """Esa cuenta, y ninguna otra, pasa a administrar. False si no existe."""
    with db.escribir() as con:
        uid = con.execute(select(t.usuario.c.id).where(t.usuario.c.email == email.strip().lower())).scalar()
        if uid:
            con.execute(update(t.usuario).where(t.usuario.c.admin.is_not(None)).values(admin=None))
            con.execute(update(t.usuario).where(t.usuario.c.id == uid).values(admin=True, desactivado=None))
    return bool(uid)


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
    return u["rutas"].get(carrera_id) or {"elegida": None, "lista": []}


def cambiar_rutas(uid: str, carrera_id: str, cambio) -> dict:
    """`cambio(rutas)` modifica las de esa carrera en el lugar. Devuelve el usuario."""
    def aplicar(u):
        r = rutas(u, carrera_id)
        cambio(r)
        u["rutas"][carrera_id] = r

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
    """Sin decir de quién es cada una."""
    consulta = select(*(c for c in t.resena.columns if c.name != "usuario_id")).order_by(t.resena.c.creado_en, t.resena.c.id)
    for campo, valor in filtros.items():
        if valor is not None:
            consulta = consulta.where(func.lower(t.resena.c[campo]) == valor.lower())
    with db.leer() as con:
        return [dict(f) for f in con.execute(consulta).mappings()]


def crear_resena(nueva: ResenaNueva, uid: str) -> dict:
    r = {"id": uuid.uuid4().hex[:12], **nueva.model_dump(), "creado_en": ahora()}
    with db.escribir() as con:
        con.execute(insert(t.resena).values(usuario_id=uid, **r))
    return r


def borrar_resena(rid: str, uid: str) -> bool:
    """Solo las propias."""
    with db.escribir() as con:
        return bool(con.execute(delete(t.resena).where(t.resena.c.id == rid, t.resena.c.usuario_id == uid)).rowcount)


# ------------------------------------------------------------------ #
# Cuentas de la versión anterior, que guardaba un archivo JSON por usuario
# ------------------------------------------------------------------ #
def importar_json() -> int:
    """Pasa a la base las cuentas y reseñas de src/data, una sola vez. No borra los archivos.
    Solo con SQLite: así las cuentas de prueba de una PC no terminan en la base de internet."""
    if db.motor().dialect.name != "sqlite":
        return 0
    archivos = sorted(config.USUARIOS_DIR.glob("*.json"))
    if not (archivos or config.RESENAS_JSON.exists()) or datos.leer_dato("json_importado"):
        return 0
    n, ids = 0, set()
    try:
        with db.escribir() as con:
            con.execute(insert(t.dato).values(clave="json_importado", valor=ahora()))
            ya = set(con.execute(select(t.usuario.c.email)).scalars())
            for a in archivos:
                u = json.loads(a.read_text(encoding="utf-8"))
                email = (u.get("email") or "").lower()
                if not u.get("clave") or not email or email in ya:      # las primeras cuentas no tenían contraseña
                    continue
                rutas_ = {c: {"elegida": "1", "lista": [{"id": "1", "nombre": "Mi plan", **p}]}         # antes, un plan por carrera
                          for c, p in (u.get("planes") or {}).items()} | (u.get("rutas") or {})
                _agregar(con, {**u, "email": email, "rutas": rutas_, "carreras": u.get("carreras") or [],
                               "preferencias": u.get("preferencias") or {}})
                ya.add(email)
                ids.add(u["id"])
                n += 1
            for r in json.loads(config.RESENAS_JSON.read_text(encoding="utf-8")) if config.RESENAS_JSON.exists() else []:
                con.execute(insert(t.resena).values({c.name: r.get(c.name) for c in t.resena.columns}
                                                    | {"usuario_id": r.get("usuario_id") if r.get("usuario_id") in ids else None}))
    except IntegrityError:
        if not datos.leer_dato("json_importado"):       # si no, lo hizo otro proceso a la vez
            raise
    return n


if __name__ == "__main__":
    if sys.argv[1:2] != ["admin"] or len(sys.argv) != 3:
        sys.exit(__doc__)
    if not poner_admin(sys.argv[2]):
        sys.exit(f"No hay una cuenta con el email {sys.argv[2]}: primero registrala en la web")
    print(f"Listo: ahora solo {sys.argv[2]} administra la web. Está en Configuración: Períodos y Usuarios")
