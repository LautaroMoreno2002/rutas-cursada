"""
API de Rutas de Cursada (FastAPI). También entrega la web, así todo sale de una sola dirección.

    python iniciar.py       en una PC
    uvicorn app:app         en un servidor (app.py está en la raíz del repo)

La base se elige con DATABASE_URL (ver src/db/db.py). Documentación interactiva: http://localhost:8000/docs
"""
from __future__ import annotations

import base64
import binascii
import os
import re
import secrets
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api import config, correo, datos, scraping, sesion, usuarios
from api.excel import exportar
from api.normalizacion import clave
from api.planificador import Fija, Preferencias, avance, planificar, seguir
from api.usuarios import (CambiosDeAdmin, Clave, MateriaUsuario, ResenaNueva, RutaCambios, RutaNueva, UsuarioCambios,
                          UsuarioNuevo)
from db import db


@asynccontextmanager
async def al_iniciar(_app):
    """Crea las tablas y carga los datos antes del primer pedido. Si la base no responde, se ve acá."""
    datos.preparar()
    if n := usuarios.importar_json():
        print(f"Cuentas pasadas de src/data/usuarios a la base de datos: {n}", flush=True)
    yield


app = FastAPI(
    lifespan=al_iniciar,
    title="Rutas de Cursada UNGS",
    version="1.0.0",
    description="Carreras, correlativas, oferta de comisiones, datos del estudiante y planificación "
                "de la cursada. Los datos salen de los scripts de src/scrapper y se guardan en la base.",
    openapi_tags=[
        {"name": "Carreras", "description": "Plan de estudios, correlativas, itinerarios y ámbitos"},
        {"name": "Oferta", "description": "Comisiones, días y horarios del período"},
        {"name": "Cuenta", "description": "Registro, ingreso y datos del estudiante (requieren el token de la sesión)"},
        {"name": "Usuarios", "description": "Administrar las cuentas (solo quien administra)"},
        {"name": "Reseñas", "description": "Opiniones de aulas y comisiones"},
        {"name": "Planificación", "description": "Caminos por semestre y exportación a Excel"},
        {"name": "Mis rutas", "description": "Rutas guardadas o armadas a mano. Una por carrera es la elegida"},
        {"name": "Scraping", "description": "Actualizar los datos ejecutando los scripts"},
    ],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)
# La web y la API salen de la misma dirección. Solo si la web se publica en otra, va acá: https://una.com,https://otra.com
if origenes := [o.strip().rstrip("/") for o in os.getenv("CORS_ORIGENES", "").split(",") if o.strip()]:
    app.add_middleware(CORSMiddleware, allow_origins=origenes, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def cabeceras(pedido, seguir_):
    r = await seguir_(pedido)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "same-origin"
    # El navegador guarda la web pero pregunta si cambió: una versión nueva se ve al recargar
    r.headers.setdefault("Cache-Control", "no-cache" if "etag" in r.headers else "no-store")
    return r

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ------------------------------------------------------------------ #
# Helpers
# ------------------------------------------------------------------ #
def _carrera(carrera_id: str) -> datos.Carrera:
    c = datos.carreras().get(carrera_id)
    if not c:
        disponibles = ", ".join(datos.carreras()) or "ninguna (corré el scraping de carreras)"
        raise HTTPException(404, f"No existe la carrera '{carrera_id}'. Disponibles: {disponibles}")
    return c


def _materia_json(m: datos.Materia, carrera: datos.Carrera) -> dict:
    return {
        "id": m.id, "nombre": m.nombre, "regimen": m.regimen, "carga_semanal": m.carga_semanal,
        "carga_total": m.carga_total, "itinerario_semestre": m.itinerario,
        "requiere_cantidad_materias": m.requiere_cantidad,
        "correlativas": [{"id": r, "nombre": carrera.materias[r].nombre} for r in m.correlativas],
    }


def _resolver_ids(carrera: datos.Carrera, valores: list[str]) -> set[str]:
    """Acepta ids o nombres de materias; los nombres se buscan sin acentos ni mayúsculas."""
    por_clave = {clave(m.nombre): m.id for m in carrera.materias.values()}
    ids, desconocidas = set(), []
    for v in valores:
        if v in carrera.materias:
            ids.add(v)
        elif clave(v) in por_clave:
            ids.add(por_clave[clave(v)])
        else:
            desconocidas.append(v)
    if desconocidas:
        raise HTTPException(422, f"Materias que no están en el plan de {carrera.nombre}: {desconocidas}")
    return ids


# ------------------------------------------------------------------ #
@app.get("/estado", tags=["Scraping"], summary="Qué datos hay cargados")
def estado_datos():
    return {
        "base": db.motor().dialect.name,
        "carreras": {"cantidad": len(datos.carreras())},
        "oferta": {"actividades": len(datos.oferta()), "periodo": datos.periodo_actual(),
                   "guardados": [p["id"] for p in datos.periodos()]},
        "usuarios": usuarios.cantidad(),
        "resenas": len(usuarios.listar_resenas()),
    }


# ------------------------------------------------------------------ #
# Carreras
# ------------------------------------------------------------------ #
@app.get("/carreras", tags=["Carreras"], summary="Listado de carreras")
def listar_carreras(q: str | None = Query(None, description="Filtra por nombre")):
    res = []
    for c in datos.carreras().values():
        if q and clave(q) not in clave(c.nombre):
            continue
        res.append({"id": c.id, "nombre": c.nombre, "titulo": c.titulo, "duracion": c.duracion,
                    "modalidad": c.modalidad, "cantidad_materias": len(c.materias), "error": c.error})
    return sorted(res, key=lambda x: x["nombre"])


@app.get("/carreras/{carrera_id}", tags=["Carreras"], summary="Detalle completo de una carrera")
def detalle_carrera(carrera_id: str):
    c = _carrera(carrera_id)
    return {
        "id": c.id, "nombre": c.nombre, "url": c.url, "titulo": c.titulo, "duracion": c.duracion,
        "modalidad": c.modalidad, "ambitos_desempeno": c.ambitos, "itinerarios": c.itinerarios,
        "plan_estudios": [_materia_json(m, c) for m in c.materias.values()],
        "carga_horaria_total": sum(m.carga_total or 0 for m in c.materias.values()),
    }


@app.get("/carreras/{carrera_id}/materias", tags=["Carreras"], summary="Materias del plan")
def materias_carrera(carrera_id: str):
    c = _carrera(carrera_id)
    return [_materia_json(m, c) for m in c.materias.values()]


@app.get("/carreras/{carrera_id}/materias/{materia_id}", tags=["Carreras"],
         summary="Una materia: correlativas, qué destraba y comisiones")
def materia_carrera(carrera_id: str, materia_id: str):
    c = _carrera(carrera_id)
    m = c.materias.get(materia_id)
    if not m:
        raise HTTPException(404, f"La materia '{materia_id}' no está en el plan de {c.nombre}")
    destraba = [{"id": x.id, "nombre": x.nombre} for x in c.materias.values() if m.id in x.correlativas]
    comisiones = datos.oferta_de_carrera(c).get(m.id, [])
    return {**_materia_json(m, c), "habilita_a": destraba, "comisiones": [x.a_dict() for x in comisiones]}


@app.get("/carreras/{carrera_id}/itinerarios", tags=["Carreras"], summary="Itinerarios sugeridos")
def itinerarios_carrera(carrera_id: str):
    return _carrera(carrera_id).itinerarios


@app.get("/carreras/{carrera_id}/ambitos", tags=["Carreras"], summary="Ámbitos de desempeño")
def ambitos_carrera(carrera_id: str):
    return _carrera(carrera_id).ambitos


@app.get("/carreras/{carrera_id}/correlativas", tags=["Carreras"],
         summary="Árbol de correlativas (nodos y aristas) con el estado de cada materia")
def arbol_correlativas(carrera_id: str,
                       aprobadas: list[str] = Query([], description="ids o nombres")):
    c = _carrera(carrera_id)
    ok = _resolver_ids(c, aprobadas)
    semestre = datos.periodo_actual()["semestre"]
    nivel: dict[str, int] = {}

    def calc(mid, pila=()):
        if mid not in nivel:
            reqs = [r for r in c.materias[mid].correlativas if r not in pila]
            nivel[mid] = 0 if not reqs else 1 + max(calc(r, pila + (mid,)) for r in reqs)
        return nivel[mid]

    nodos = []
    for m in c.materias.values():
        if m.id in ok:
            est = "aprobada"
        elif set(m.correlativas) <= ok and (m.requiere_cantidad or 0) <= len(ok) and m.se_inscribe(semestre):
            est = "disponible"
        else:
            est = "bloqueada"
        nodos.append({"id": m.id, "nombre": m.nombre, "nivel": calc(m.id), "estado": est,
                      "carga_semanal": m.carga_semanal, "regimen": m.regimen})
    aristas = [{"desde": r, "hasta": m.id} for m in c.materias.values() for r in m.correlativas]
    return {"nodos": nodos, "aristas": aristas, "avance": avance(c, ok)}


def _periodo(anio: int, semestre: int) -> dict:
    p = next((p for p in datos.periodos() if (p["anio"], p["semestre"]) == (anio, semestre)), None)
    if not p:
        raise HTTPException(404, f"No están guardados los horarios del {semestre}° semestre {anio}")
    return p


def periodo_pedido(periodo: str | None = Query(None, pattern=r"^\d{4}-[12]$", description="Uno guardado, ej. 2026-1. "
                                               "Por defecto, el vigente")) -> dict:
    return _periodo(*map(int, periodo.split("-"))) if periodo else datos.periodo_actual()


@app.get("/carreras/{carrera_id}/oferta", tags=["Oferta"], summary="Comisiones del período para las materias del plan")
def oferta_carrera(carrera_id: str, periodo: dict = Depends(periodo_pedido)):
    c = _carrera(carrera_id)
    of = datos.oferta_de_carrera(c, periodo["id"])
    abiertas = [m for m in c.materias.values() if m.se_inscribe(periodo["semestre"])]
    return {
        "periodo": periodo,
        "materias": [{"id": m.id, "nombre": m.nombre, "comisiones": [x.a_dict() for x in of[m.id]]}
                     for m in abiertas if m.id in of],
        "sin_oferta": [{"id": m.id, "nombre": m.nombre} for m in abiertas if m.id not in of],
        # anuales en la oferta del 2° semestre: la inscripción es solo en el 1°
        "solo_primer_semestre": [
            {"id": m.id, "nombre": m.nombre, "comisiones": [x.a_dict() for x in datos.horario_habitual(c, m)]}
            for m in c.materias.values() if m not in abiertas],
    }


# ------------------------------------------------------------------ #
# Oferta
# ------------------------------------------------------------------ #
@app.get("/oferta", tags=["Oferta"], summary="Oferta completa del período")
def listar_oferta(q: str | None = Query(None, description="Filtra por nombre de actividad"),
                  dia: int | None = Query(None, ge=1, le=7), aula: str | None = None, periodo: dict = Depends(periodo_pedido)):
    res = []
    for a in datos.oferta(periodo["id"]).values():
        if q and clave(q) not in clave(a.nombre):
            continue
        comisiones = a.comisiones
        if dia or aula:
            comisiones = [x for x in comisiones if any(
                (not dia or cl.dia == dia) and (not aula or (cl.aula or "").lower() == aula.lower()) for cl in x.clases)]
            if not comisiones:
                continue
        res.append({"id": a.id, "codigo_actividad": a.codigo_actividad, "actividad": a.nombre,
                    "inicio_dictado": a.inicio_dictado, "fin_dictado": a.fin_dictado, "modalidad": a.modalidad,
                    "comisiones": [x.a_dict() for x in comisiones]})
    return sorted(res, key=lambda x: x["actividad"])


class PeriodoIn(BaseModel):
    anio: int = Field(ge=2000, le=2100)
    semestre: int = Field(ge=1, le=2)


@app.get("/oferta/periodo", tags=["Oferta"], summary="El período vigente: con sus horarios se arman todas las rutas")
def ver_periodo():
    return datos.periodo_actual()


@app.get("/oferta/periodos", tags=["Oferta"], summary="Los períodos con horarios guardados, del más nuevo al más viejo")
def listar_periodos():
    return datos.periodos()


def requiere_admin(x_admin_token: str | None = Header(None, description="ADMIN_TOKEN del .env, para usar la API sin una cuenta"),
                   credencial=Depends(sesion.bearer)):
    """Protege lo que afecta a todos: el período vigente, el scraping y las cuentas. Pasa la cuenta que administra
    (ver usuarios.py) o quien tenga ADMIN_TOKEN."""
    if x_admin_token is None:
        if not sesion.usuario_actual(sesion.usuario_de_sesion(credencial))["admin"]:
            raise HTTPException(403, "Solo lo puede hacer quien administra la web")
        return
    esperado = config.admin_token()
    if not esperado:
        raise HTTPException(503, "Deshabilitado: definí ADMIN_TOKEN en el .env para usarlo")
    if not secrets.compare_digest(x_admin_token.encode(), esperado.encode()):
        raise HTTPException(401, "El header X-Admin-Token es incorrecto")


@app.put("/oferta/periodo", tags=["Oferta"], dependencies=[Depends(requiere_admin)],
         summary="Elegir cuál de los guardados es el vigente (solo quien administra)")
def elegir_vigente(p: PeriodoIn):
    with datos.cambiar() as con:
        datos.poner_vigente(con, _periodo(p.anio, p.semestre)["id"])
    return datos.periodo_actual()


@app.get("/aulas", tags=["Reseñas"], summary="Aulas usadas en la oferta con su puntaje promedio")
def listar_aulas():
    uso: dict[str, dict] = {}
    for a in datos.oferta().values():
        for x in a.comisiones:
            for cl in x.clases:
                if cl.aula:
                    d = uso.setdefault(cl.aula, {"aula": cl.aula, "edificacion": cl.edificacion, "materias": set()})
                    d["materias"].add(a.nombre)
    por_aula: dict[str, list[int]] = {}
    for r in usuarios.listar_resenas():
        if r["aula"]:
            por_aula.setdefault(r["aula"], []).append(r["puntaje"])
            uso.setdefault(r["aula"], {"aula": r["aula"], "edificacion": None, "materias": set()})
    res = []
    for aula, d in uso.items():
        puntajes = por_aula.get(aula, [])
        res.append({**d, "materias": sorted(d["materias"]), "resenas": len(puntajes),
                    "puntaje_promedio": round(sum(puntajes) / len(puntajes), 2) if puntajes else None})
    return sorted(res, key=lambda x: x["aula"])


# ------------------------------------------------------------------ #
# Cuenta del estudiante
# ------------------------------------------------------------------ #
def _validar_carreras(ids: list[str]) -> list[str]:
    for cid in ids:
        _carrera(cid)
    return list(dict.fromkeys(ids))


def _con_token(u: dict) -> dict:
    return {"token": sesion.abrir(u["id"]), "usuario": usuarios.publico(u)}


@app.post("/auth/registro", tags=["Cuenta"], status_code=201, summary="Crear la cuenta e ingresar")
def registrarse(nuevo: UsuarioNuevo):
    nuevo.carreras = _validar_carreras(nuevo.carreras)
    u = usuarios.crear(nuevo, sesion.cifrar(nuevo.clave))
    if not u:
        raise HTTPException(409, "Ya hay una cuenta con ese email")
    return _con_token(u)


class Ingreso(BaseModel):
    email: str = Field(max_length=254)
    clave: str = Field(max_length=128)


@app.post("/auth/login", tags=["Cuenta"], summary="Ingresar")
def ingresar(i: Ingreso):
    email = i.email.strip()
    sesion.frenar(email)
    u = usuarios.por_email(email)
    bien = bool(u) and sesion.coincide(i.clave, u["clave"])
    sesion.anotar_intento(email, bien)
    if not bien:
        raise HTTPException(401, "El email o la contraseña no son correctos")
    if u["desactivado"]:
        raise HTTPException(403, "Tu cuenta está desactivada. Consultá con quien administra la web")
    return _con_token(u)


class PedidoCodigo(BaseModel):
    email: str = Field(max_length=254)


def _mandar_codigo(email: str) -> None:
    u = usuarios.por_email(email)
    codigo = sesion.nuevo_codigo(u["id"]) if u and not u["desactivado"] else None
    if codigo:
        correo.enviar(u["email"], "Código para cambiar tu contraseña", (
            # sin el nombre: es texto libre, y alguien podría usarlo para mandar mensajes a cualquiera desde acá
            "Hola:\n\nTu código para elegir una contraseña nueva en Rutas de Cursada es\n\n"
            f"    {codigo[:4]}-{codigo[4:]}\n\nVence en {sesion.MINUTOS_CODIGO} minutos. "
            "Si no lo pediste, ignorá este mensaje: tu contraseña no cambió."))


@app.post("/auth/olvide", tags=["Cuenta"], status_code=202, summary="Pedir por email un código para recuperar la contraseña")
def olvide_clave(p: PedidoCodigo, tareas: BackgroundTasks):
    # se busca y se envía después de responder: la respuesta no revela si el email tiene cuenta
    if os.getenv("VERCEL"):     # ahí el proceso se congela al responder: se envía antes
        _mandar_codigo(p.email.strip())
    else:
        tareas.add_task(_mandar_codigo, p.email.strip())
    return {"por_email": correo.configurado()}


class ClaveNueva(PedidoCodigo):
    codigo: str = Field(max_length=20)
    nueva: Clave


@app.post("/auth/restablecer", tags=["Cuenta"], summary="Elegir otra contraseña con el código recibido (cierra las sesiones)")
def restablecer_clave(c: ClaveNueva):
    email = c.email.strip()
    sesion.frenar(email)
    u = usuarios.por_email(email)
    bien = bool(u) and not u["desactivado"] and sesion.codigo_valido(u, c.codigo)
    sesion.anotar_intento(email, bien)
    if not bien:
        raise HTTPException(422, "El código no es correcto o ya venció. Podés pedir otro")
    return _con_token(_cambiar_clave(u, c.nueva))


def _cambiar_clave(u: dict, nueva: str, temporal: bool | None = None) -> dict:
    cifrada = sesion.cifrar(nueva)
    return usuarios.modificar(u["id"], lambda x: x.update(clave=cifrada, clave_temporal=temporal, sesiones={}, recuperar=None))


@app.post("/auth/salir", tags=["Cuenta"], status_code=204, summary="Cerrar la sesión", dependencies=[Depends(sesion.cerrar)])
def salir():
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _modificar(u: dict, cambio) -> dict:
    return usuarios.publico(usuarios.modificar(u["id"], cambio))


@app.get("/yo", tags=["Cuenta"], summary="Mis datos, materias y preferencias")
def ver_cuenta(u: dict = Depends(sesion.usuario_de_sesion)):
    return usuarios.publico(u)


@app.patch("/yo", tags=["Cuenta"], summary="Modificar nombre, email, carreras o cuánto dura una regularizada")
def cambiar_cuenta(cambios: UsuarioCambios, u: dict = Depends(sesion.usuario_actual)):
    valores = cambios.model_dump(exclude_none=True)
    if "carreras" in valores:
        valores["carreras"] = _validar_carreras(valores["carreras"])
    if "email" not in valores:
        return _modificar(u, lambda x: x.update(valores))
    valores["email"] = valores["email"].lower()
    try:
        return _modificar(u, lambda x: x.update(valores, recuperar=None))     # el código fue a la casilla anterior
    except usuarios.EmailRepetido:
        raise HTTPException(409, "Ya hay una cuenta con ese email")


@app.delete("/yo", tags=["Cuenta"], status_code=204, summary="Borrar mi cuenta")
def borrar_cuenta(u: dict = Depends(sesion.usuario_actual)):
    usuarios.borrar(u["id"])
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class CambioClave(BaseModel):
    actual: str = Field("", max_length=128, description="No hace falta si ingresó con una contraseña temporal")
    nueva: Clave


@app.put("/yo/clave", tags=["Cuenta"], summary="Cambiar la contraseña (cierra las otras sesiones)")
def cambiar_clave(c: CambioClave, u: dict = Depends(sesion.usuario_de_sesion)):
    if not u["clave_temporal"] and not sesion.coincide(c.actual, u["clave"]):
        raise HTTPException(422, "La contraseña actual no es correcta")
    if sesion.coincide(c.nueva, u["clave"]):
        raise HTTPException(422, "Elegí una contraseña distinta de la actual")
    return _con_token(_cambiar_clave(u, c.nueva))


class Foto(BaseModel):
    foto: str | None = Field(max_length=300_000, description="data:image/jpeg;base64,... o null para quitarla")


@app.put("/yo/foto", tags=["Cuenta"], summary="Cambiar o quitar la foto (la web la achica antes de enviarla)")
def cambiar_foto(f: Foto, u: dict = Depends(sesion.usuario_actual)):
    if f.foto is not None:
        m = re.fullmatch(r"data:image/(?:jpeg|png|webp);base64,([A-Za-z0-9+/]+=*)", f.foto)
        try:
            base64.b64decode(m.group(1), validate=True) if m else None
        except binascii.Error:
            m = None
        if not m:
            raise HTTPException(422, "La foto tiene que ser una imagen JPG, PNG o WebP")
    return _modificar(u, lambda x: x.update(foto=f.foto))


@app.put("/yo/preferencias", tags=["Cuenta"], summary="Guardar horarios y preferencias de cursada")
def guardar_preferencias(prefs: Preferencias, u: dict = Depends(sesion.usuario_actual)):
    return _modificar(u, lambda x: x.update(preferencias=prefs.model_dump()))


class Cursadas(BaseModel):
    carrera_id: str
    materias: list[str] = Field(description="Todas las cursadas de esa carrera (ids o nombres). Reemplaza la lista anterior")
    estado: Literal["regular", "aprobada"] = Field("regular", description="Cómo quedan las que se agregan")


@app.put("/yo/cursadas", tags=["Cuenta"], summary="Informar las materias cursadas (regularizadas o aprobadas) de una carrera")
def guardar_cursadas(lote: Cursadas, u: dict = Depends(sesion.usuario_actual)):
    c = _carrera(lote.carrera_id)
    ids = _resolver_ids(c, lote.materias)

    def aplicar(x):
        mats = x.setdefault("materias", {})
        for mid in c.materias:
            if mid not in ids:
                if mats.get(mid, {}).get("estado") in ("aprobada", "regular"):
                    del mats[mid]
            elif mats.get(mid, {}).get("estado") not in ("aprobada", "regular"):
                mats[mid] = MateriaUsuario(estado=lote.estado).model_dump()

    return _modificar(u, aplicar)


class Aprobar(BaseModel):
    carrera_id: str


@app.put("/yo/aprobadas", tags=["Cuenta"], summary="Pasar a aprobadas todas las regularizadas de una carrera")
def aprobar_regularizadas(a: Aprobar, u: dict = Depends(sesion.usuario_actual)):
    c = _carrera(a.carrera_id)

    def aplicar(x):
        for mid, m in x.get("materias", {}).items():
            if mid in c.materias and m.get("estado") == "regular":
                m["estado"] = "aprobada"

    return _modificar(u, aplicar)


class CambiosMaterias(BaseModel):
    carrera_id: str
    cambios: dict[str, MateriaUsuario | None] = Field(max_length=300, description="Solo las que cambiaron. null = quitarla")


@app.put("/yo/materias", tags=["Cuenta"], summary="Guardar juntos los cambios de varias materias de una carrera (todos o ninguno)")
def guardar_materias(lote: CambiosMaterias, u: dict = Depends(sesion.usuario_actual)):
    c = _carrera(lote.carrera_id)
    if ajenas := [m for m in lote.cambios if m not in c.materias]:
        raise HTTPException(422, f"Materias que no están en el plan de {c.nombre}: {ajenas}")

    def aplicar(x):
        for mid, m in lote.cambios.items():
            x["materias"].pop(mid, None)
            if m:
                x["materias"][mid] = m.model_dump()

    return _modificar(u, aplicar)


@app.put("/yo/materias/{materia_id}", tags=["Cuenta"],
         summary="Registrar una materia con su detalle (aprobada, regular, cursando o libre; nota opcional)")
def registrar_materia(materia_id: str, m: MateriaUsuario, u: dict = Depends(sesion.usuario_actual)):
    for cid in u["carreras"]:
        c = datos.carreras().get(cid)
        if c and materia_id in c.materias:
            return _modificar(u, lambda x: x.setdefault("materias", {}).__setitem__(materia_id, m.model_dump()))
    raise HTTPException(422, f"La materia '{materia_id}' no está en el plan de tus carreras")


@app.delete("/yo/materias/{materia_id}", tags=["Cuenta"], summary="Quitar una materia registrada")
def quitar_materia(materia_id: str, u: dict = Depends(sesion.usuario_actual)):
    if materia_id not in (u.get("materias") or {}):
        raise HTTPException(404, f"'{materia_id}' no está registrada en tu cuenta")
    return _modificar(u, lambda x: x["materias"].pop(materia_id, None))


@app.get("/yo/avance", tags=["Cuenta"], summary="Avance, promedio y finales pendientes en cada una de mis carreras")
def avance_cuenta(u: dict = Depends(sesion.usuario_actual)):
    hechas = usuarios.cursadas(u)
    return [{"carrera_id": c.id, "carrera": c.nombre, **avance(c, hechas), **usuarios.notas(u, c.materias)}
            for c in (datos.carreras().get(cid) for cid in u["carreras"]) if c]


# ------------------------------------------------------------------ #
# Usuarios: solo quien administra
# ------------------------------------------------------------------ #
def _otra_cuenta(usuario_id: str) -> dict:
    """La suya no se toca desde acá: si la desactivara o la borrara, no quedaría nadie que administre."""
    u = usuarios.obtener(usuario_id)
    if not u:
        raise HTTPException(404, "Esa cuenta no existe")
    if u["admin"]:
        raise HTTPException(409, "Es la cuenta que administra: se cambia desde Mi cuenta")
    return u


@app.get("/usuarios", tags=["Usuarios"], dependencies=[Depends(requiere_admin)], summary="Todas las cuentas, sin contraseñas ni notas")
def listar_usuarios():
    return usuarios.listar()


@app.patch("/usuarios/{usuario_id}", tags=["Usuarios"], dependencies=[Depends(requiere_admin)],
           summary="Activar, desactivar o corregir el nombre o el email de una cuenta")
def cambiar_usuario(usuario_id: str, cambios: CambiosDeAdmin):
    u, valores = _otra_cuenta(usuario_id), cambios.model_dump(exclude_none=True)
    if "email" in valores:
        valores.update(email=valores["email"].lower(), recuperar=None)      # el código fue a la casilla anterior
    if "desactivado" in valores:
        valores["desactivado"] = valores["desactivado"] or None
        if valores["desactivado"]:
            valores.update(sesiones={}, recuperar=None)
    try:
        usuarios.modificar(u["id"], lambda x: x.update(valores))
    except usuarios.EmailRepetido:
        raise HTTPException(409, "Ya hay una cuenta con ese email")
    return usuarios.listar(u["id"])[0]


@app.post("/usuarios/{usuario_id}/blanquear", tags=["Usuarios"], dependencies=[Depends(requiere_admin)],
          summary="Reemplazar su contraseña por una temporal, que se muestra esta única vez (cierra sus sesiones)")
def blanquear_clave(usuario_id: str):
    u, clave_ = _otra_cuenta(usuario_id), sesion.clave_al_azar()
    _cambiar_clave(u, clave_, temporal=True)
    sesion.anotar_intento(u["email"], bien=True)        # si la había frenado por equivocarse, puede entrar ya
    return {"clave": clave_}


@app.delete("/usuarios/{usuario_id}", tags=["Usuarios"], dependencies=[Depends(requiere_admin)], status_code=204,
            summary="Borrar una cuenta con todos sus datos")
def borrar_usuario(usuario_id: str):
    usuarios.borrar(_otra_cuenta(usuario_id)["id"])
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ #
# Reseñas
# ------------------------------------------------------------------ #
@app.get("/resenas", tags=["Reseñas"], summary="Opiniones (filtrables)")
def listar_resenas(aula: str | None = None, materia_id: str | None = None,
                   carrera_id: str | None = None):
    return usuarios.listar_resenas(aula=aula, materia_id=materia_id, carrera_id=carrera_id)


@app.post("/resenas", tags=["Reseñas"], status_code=201, summary="Opinar sobre un aula o una comisión")
def crear_resena(r: ResenaNueva, u: dict = Depends(sesion.usuario_actual)):
    if not (r.aula or r.materia_id):
        raise HTTPException(422, "Indicá al menos un aula o una materia")
    if r.carrera_id:
        c = _carrera(r.carrera_id)
        if r.materia_id and r.materia_id not in c.materias:
            raise HTTPException(422, f"La materia '{r.materia_id}' no está en {c.nombre}")
    return usuarios.crear_resena(r, u["id"])


@app.delete("/resenas/{rid}", tags=["Reseñas"], status_code=204, summary="Borrar una reseña propia")
def borrar_resena(rid: str, u: dict = Depends(sesion.usuario_actual)):
    if not usuarios.borrar_resena(rid, u["id"]):
        raise HTTPException(404, f"No tenés una reseña '{rid}'")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ #
# Planificación
# ------------------------------------------------------------------ #
class PedidoPlan(BaseModel):
    aprobadas: list[str] = Field(default_factory=list, description="ids o nombres de materias cursadas (regularizadas o aprobadas)")
    preferencias: Preferencias = Field(default_factory=Preferencias)


def _plan(carrera_id: str, pedido: PedidoPlan) -> dict:
    c = _carrera(carrera_id)
    return planificar(c, _resolver_ids(c, pedido.aprobadas), pedido.preferencias)


@app.post("/carreras/{carrera_id}/planificar", tags=["Planificación"],
          summary="Caminos posibles semestre a semestre")
def planificar_carrera(carrera_id: str, pedido: PedidoPlan):
    return _plan(carrera_id, pedido)


@app.post("/carreras/{carrera_id}/planificar/excel", tags=["Planificación"],
          summary="Los caminos en Excel (mismo formato que la planilla de rutas)",
          response_class=Response, responses={200: {"content": {XLSX: {}}}})
def planificar_excel(carrera_id: str, pedido: PedidoPlan,
                     camino: int | None = Query(None, ge=1, description="Solo ese camino (1, 2, 3...)")):
    res = _plan(carrera_id, pedido)
    if not res["planes"]:
        raise HTTPException(422, "No se pudo armar ningún camino con esas preferencias")
    indices = [camino - 1] if camino and camino <= len(res["planes"]) else None
    return Response(exportar(res, indices), media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="rutas-{carrera_id}.xlsx"'})


# ------------------------------------------------------------------ #
# Mis rutas: las que guardó o armó el estudiante
# ------------------------------------------------------------------ #
def _seguir(u: dict, c: datos.Carrera, ruta: dict, completar: bool = False) -> dict:
    return seguir(c, usuarios.cursadas(u) & set(c.materias), Preferencias(**ruta["preferencias"]),
                  [Fija(**m) for m in ruta["materias"]], completar)


def _buscar_ruta(u: dict, c: datos.Carrera, ruta_id: str) -> dict:
    """Por id, o "elegida"."""
    guardadas = usuarios.rutas(u, c.id)
    buscada = guardadas["elegida"] if ruta_id == "elegida" else ruta_id
    ruta = next((r for r in guardadas["lista"] if r["id"] == buscada), None)
    if not ruta:
        raise HTTPException(404, f"No tenés esa ruta guardada en {c.nombre}")
    return ruta


def _resumenes(u: dict, c: datos.Carrera, abierta: dict | None = None, res: dict | None = None) -> list[dict]:
    """`res` es el resultado de la ruta `abierta`, que puede tener cambios sin guardar."""
    guardadas, lista = usuarios.rutas(u, c.id), []
    for r in guardadas["lista"]:
        es = abierta and r["id"] == abierta["id"]
        r, plan = (abierta, res["planes"][0]) if es else (r, _seguir(u, c, r)["planes"][0])
        lista.append({"id": r["id"], "nombre": r["nombre"], "elegida": r["id"] == guardadas["elegida"],
                      "cantidad_semestres": plan["cantidad_semestres"], "finaliza": plan["finaliza"],
                      "sin_ubicar": len(plan["sin_ubicar"]), "guardado_en": r["guardado_en"]})
    return lista


def _ver_ruta(u: dict, c: datos.Carrera, ruta: dict, res: dict | None = None) -> dict:
    res = res or _seguir(u, c, ruta)
    res["planes"][0]["descripcion"] = ruta["nombre"]
    return {**res, "id": ruta["id"], "nombre": ruta["nombre"], "preferencias": ruta["preferencias"],
            "elegida": ruta["id"] == usuarios.rutas(u, c.id)["elegida"], "guardado_en": ruta["guardado_en"],
            "rutas": _resumenes(u, c, ruta, res)}


@app.get("/yo/rutas/{carrera_id}", tags=["Mis rutas"], summary="Mis rutas en esa carrera, resumidas")
def listar_rutas(carrera_id: str, u: dict = Depends(sesion.usuario_actual)):
    return _resumenes(u, _carrera(carrera_id))


@app.post("/yo/rutas/{carrera_id}", tags=["Mis rutas"], status_code=201,
          summary="Guardar un camino sugerido o empezar una ruta propia (sin materias)")
def crear_ruta(carrera_id: str, nueva: RutaNueva, u: dict = Depends(sesion.usuario_actual)):
    c = _carrera(carrera_id)
    _resolver_ids(c, [f.id for f in nueva.materias])
    ruta = {"id": secrets.token_hex(4), **nueva.model_dump(include={"nombre", "preferencias", "materias"})}
    res = _seguir(u, c, ruta, nueva.completar)
    ruta.update(materias=res["materias"], guardado_en=usuarios.ahora())

    def agregar(r):
        if len(r["lista"]) >= usuarios.MAX_RUTAS:
            raise HTTPException(422, f"Podés guardar hasta {usuarios.MAX_RUTAS} rutas por carrera. Borrá alguna que no uses")
        ruta["nombre"] = usuarios.nombre_libre(ruta["nombre"], r["lista"])
        r["lista"].append(ruta)
        if nueva.elegir or not r["elegida"]:
            r["elegida"] = ruta["id"]

    return _ver_ruta(usuarios.cambiar_rutas(u["id"], carrera_id, agregar), c, ruta, res)


@app.get("/yo/rutas/{carrera_id}/{ruta_id}", tags=["Mis rutas"],
         summary='Una ruta (o "elegida"), al día con lo que ya cursé y la última oferta')
def ver_ruta(carrera_id: str, ruta_id: str, u: dict = Depends(sesion.usuario_actual)):
    c = _carrera(carrera_id)
    return _ver_ruta(u, c, _buscar_ruta(u, c, ruta_id))


@app.put("/yo/rutas/{carrera_id}/{ruta_id}", tags=["Mis rutas"],
         summary="Cambiar una ruta: nombre, dónde va cada materia o completar lo que falta")
def cambiar_ruta(carrera_id: str, ruta_id: str, cambios: RutaCambios, u: dict = Depends(sesion.usuario_actual)):
    c = _carrera(carrera_id)
    ruta = {**_buscar_ruta(u, c, ruta_id), **cambios.model_dump(include={"nombre", "preferencias", "materias"}, exclude_none=True)}
    res = None
    if cambios.materias is not None or cambios.completar:
        _resolver_ids(c, [m["id"] for m in cambios.model_dump()["materias"] or []])
        res = _seguir(u, c, ruta, cambios.completar)
        ruta["materias"] = res["materias"]
    if not cambios.guardar:
        return _ver_ruta(u, c, ruta, res)
    ruta["guardado_en"] = usuarios.ahora()

    def reemplazar(r):
        r["lista"] = [ruta if x["id"] == ruta["id"] else x for x in r["lista"]]

    return _ver_ruta(usuarios.cambiar_rutas(u["id"], carrera_id, reemplazar), c, ruta, res)


@app.put("/yo/rutas/{carrera_id}/{ruta_id}/elegir", tags=["Mis rutas"], summary="Que sea la ruta elegida")
def elegir_ruta(carrera_id: str, ruta_id: str, u: dict = Depends(sesion.usuario_actual)):
    c = _carrera(carrera_id)
    ruta = _buscar_ruta(u, c, ruta_id)
    return _ver_ruta(usuarios.cambiar_rutas(u["id"], carrera_id, lambda r: r.update(elegida=ruta["id"])), c, ruta)


@app.delete("/yo/rutas/{carrera_id}/{ruta_id}", tags=["Mis rutas"], status_code=204,
            summary="Borrar una ruta. Si era la elegida, pasa a serlo la última que quede")
def borrar_ruta(carrera_id: str, ruta_id: str, u: dict = Depends(sesion.usuario_actual)):
    ruta = _buscar_ruta(u, _carrera(carrera_id), ruta_id)

    def quitar(r):
        r["lista"] = [x for x in r["lista"] if x["id"] != ruta["id"]]
        if r["elegida"] == ruta["id"]:
            r["elegida"] = r["lista"][-1]["id"] if r["lista"] else None

    usuarios.cambiar_rutas(u["id"], carrera_id, quitar)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/yo/rutas/{carrera_id}/{ruta_id}/excel", tags=["Mis rutas"], summary="Una ruta en Excel",
         response_class=Response, responses={200: {"content": {XLSX: {}}}})
def ruta_excel(carrera_id: str, ruta_id: str, u: dict = Depends(sesion.usuario_actual)):
    c = _carrera(carrera_id)
    return Response(exportar(_ver_ruta(u, c, _buscar_ruta(u, c, ruta_id))), media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="mi-ruta-{carrera_id}.xlsx"'})


# ------------------------------------------------------------------ #
# Scraping
# ------------------------------------------------------------------ #
class PedidoScrapingCarreras(BaseModel):
    filtro: str | None = Field(None, description="Solo carreras cuyo nombre o URL contenga este texto (ej. sistemas)")
    url_carreras: str | None = Field(None, description="Por defecto URL_CARRERAS del .env")


class PedidoScrapingPeriodo(BaseModel):
    url_pdf: str | None = Field(None, max_length=500, description="PDF de la oferta; si falta se busca en URL_PERIODO")
    url_periodo: str | None = None
    anio: int | None = Field(None, ge=2000, le=2100)
    semestre: int | None = Field(None, ge=1, le=2)
    forzar: bool = Field(False, description="Reprocesar aunque el PDF no haya cambiado o la oferta parezca incompleta")


@app.post("/scraping/carreras", tags=["Scraping"], status_code=202, dependencies=[Depends(requiere_admin)],
          summary="Ejecuta extractor-carreras.py en segundo plano (solo quien administra)")
def scrapear_carreras(p: PedidoScrapingCarreras | None = None):
    p = p or PedidoScrapingCarreras()
    if not scraping.lanzar("carreras", scraping.trabajo_carreras, p.filtro, p.url_carreras):
        raise HTTPException(409, "Ya hay un scraping de carreras en curso")
    return {"mensaje": "Scraping de carreras iniciado", "estado": "/scraping/estado"}


@app.post("/scraping/periodo", tags=["Scraping"], status_code=202, dependencies=[Depends(requiere_admin)],
          summary="Guarda los horarios de un período: extractor-periodo.py y leer-periodo.py en segundo plano (solo quien administra)")
def scrapear_periodo(p: PedidoScrapingPeriodo | None = None):
    p = p or PedidoScrapingPeriodo()
    if not scraping.lanzar("periodo", scraping.trabajo_periodo, p.url_pdf, p.url_periodo, p.anio, p.semestre, p.forzar):
        raise HTTPException(409, "Ya hay un scraping del período en curso")
    return {"mensaje": "Scraping del período iniciado", "estado": "/scraping/estado"}


@app.get("/scraping/estado", tags=["Scraping"], summary="Estado de los últimos scrapings (para quien administra, también la salida)")
def estado_scraping(x_admin_token: str | None = Header(None), credencial=Depends(sesion.bearer)):
    est = scraping.estado()
    try:
        requiere_admin(x_admin_token, credencial)
    except HTTPException:
        for e in est.values():      # la salida puede mostrar carpetas del servidor
            e.pop("log", None)
    return est


# La web, al final: los endpoints de arriba tienen prioridad
app.mount("/", StaticFiles(directory=config.WEB_DIR, html=True), name="web")
