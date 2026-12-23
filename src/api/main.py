"""
API de Rutas de Cursada (FastAPI, sin base de datos: todo en archivos JSON).

    python -m uvicorn api.main:app --reload --app-dir src

Documentación interactiva: http://localhost:8000/docs
"""
from __future__ import annotations

import base64
import binascii
import re
import secrets
from typing import Literal

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from api import config, correo, datos, scraping, sesion, usuarios
from api.excel import exportar
from api.normalizacion import clave
from api.planificador import Fija, Preferencias, avance, planificar, seguir
from api.usuarios import Clave, MateriaUsuario, ResenaNueva, UsuarioCambios, UsuarioNuevo

app = FastAPI(
    title="Rutas de Cursada UNGS",
    version="1.0.0",
    description="Carreras, correlativas, oferta de comisiones, datos del estudiante y planificación "
                "de la cursada. Los datos salen de los scripts de src/scrapper y se guardan en JSON.",
    openapi_tags=[
        {"name": "Carreras", "description": "Plan de estudios, correlativas, itinerarios y ámbitos"},
        {"name": "Oferta", "description": "Comisiones, días y horarios del período"},
        {"name": "Cuenta", "description": "Registro, ingreso y datos del estudiante (requieren el token de la sesión)"},
        {"name": "Reseñas", "description": "Opiniones de aulas y comisiones"},
        {"name": "Planificación", "description": "Caminos por semestre y exportación a Excel"},
        {"name": "Mi plan", "description": "El camino elegido en cada carrera, con los cambios hechos a mano"},
        {"name": "Scraping", "description": "Actualizar los datos ejecutando los scripts"},
    ],
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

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
@app.get("/", include_in_schema=False)
def raiz():
    return {"api": "Rutas de Cursada UNGS", "docs": "/docs", "estado": "/estado"}


@app.get("/estado", tags=["Scraping"], summary="Qué datos hay cargados")
def estado_datos():
    def info(ruta):
        return {"archivo": str(ruta.relative_to(config.SRC)) if ruta.is_relative_to(config.SRC) else str(ruta),
                "existe": ruta.exists()}
    return {
        "carreras": {**info(config.CARRERAS_JSON), "cantidad": len(datos.carreras())},
        "oferta": {**info(config.PERIODO_JSON), "actividades": len(datos.oferta()), "periodo": datos.periodo_actual()},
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


@app.get("/carreras/{carrera_id}/oferta", tags=["Oferta"], summary="Comisiones del período para las materias del plan")
def oferta_carrera(carrera_id: str):
    c = _carrera(carrera_id)
    of = datos.oferta_de_carrera(c)
    periodo = datos.periodo_actual()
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
                  dia: int | None = Query(None, ge=1, le=7), aula: str | None = None):
    res = []
    for a in datos.oferta().values():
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


@app.get("/oferta/periodo", tags=["Oferta"], summary="Año y semestre de la oferta cargada")
def ver_periodo():
    return datos.periodo_actual()


@app.put("/oferta/periodo", tags=["Oferta"], summary="Indicar a qué año y semestre corresponde la oferta")
def fijar_periodo(p: PeriodoIn):
    from api import almacen
    actual = almacen.leer(config.PERIODO_META_JSON, {}) or {}
    actual.update(p.model_dump())
    almacen.escribir(config.PERIODO_META_JSON, actual)
    return actual


@app.get("/aulas", tags=["Reseñas"], summary="Aulas usadas en la oferta con su puntaje promedio")
def listar_aulas():
    uso: dict[str, dict] = {}
    for a in datos.oferta().values():
        for x in a.comisiones:
            for cl in x.clases:
                if cl.aula:
                    d = uso.setdefault(cl.aula, {"aula": cl.aula, "edificacion": cl.edificacion, "materias": set()})
                    d["materias"].add(a.nombre)
    for r in usuarios.listar_resenas():
        if r.get("aula"):
            uso.setdefault(r["aula"], {"aula": r["aula"], "edificacion": None, "materias": set()})
    res = []
    for aula, d in uso.items():
        puntajes = [r["puntaje"] for r in usuarios.listar_resenas(aula=aula)]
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
    u = usuarios.por_email(i.email.strip())
    if not u or not sesion.coincide(i.clave, u["clave"]):
        raise HTTPException(401, "El email o la contraseña no son correctos")
    return _con_token(u)


class PedidoCodigo(BaseModel):
    email: str = Field(max_length=254)


def _mandar_codigo(email: str) -> None:
    u = usuarios.por_email(email)
    codigo = sesion.nuevo_codigo(u["id"]) if u else None
    if codigo:
        correo.enviar(u["email"], "Código para cambiar tu contraseña", (
            f"Hola, {u['nombre']}:\n\nTu código para elegir una contraseña nueva en Rutas de Cursada es\n\n"
            f"    {codigo[:4]}-{codigo[4:]}\n\nVence en {sesion.MINUTOS_CODIGO} minutos. "
            "Si no lo pediste, ignorá este mensaje: tu contraseña no cambió."))


@app.post("/auth/olvide", tags=["Cuenta"], status_code=202, summary="Pedir por email un código para recuperar la contraseña")
def olvide_clave(p: PedidoCodigo, tareas: BackgroundTasks):
    # se busca y se envía después de responder: la respuesta no revela si el email tiene cuenta
    tareas.add_task(_mandar_codigo, p.email.strip())
    return {"por_email": correo.configurado()}


class ClaveNueva(PedidoCodigo):
    codigo: str = Field(max_length=20)
    nueva: Clave


@app.post("/auth/restablecer", tags=["Cuenta"], summary="Elegir otra contraseña con el código recibido (cierra las sesiones)")
def restablecer_clave(c: ClaveNueva):
    u = usuarios.por_email(c.email.strip())
    if not u or not sesion.codigo_valido(u, c.codigo):
        raise HTTPException(422, "El código no es correcto o ya venció. Podés pedir otro")
    return _con_token(_cambiar_clave(u, c.nueva))


def _cambiar_clave(u: dict, nueva: str) -> dict:
    cifrada = sesion.cifrar(nueva)
    return usuarios.modificar(u["id"], lambda x: x.update(clave=cifrada, sesiones={}, recuperar=None))


@app.post("/auth/salir", tags=["Cuenta"], status_code=204, summary="Cerrar la sesión", dependencies=[Depends(sesion.cerrar)])
def salir():
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _modificar(u: dict, cambio) -> dict:
    return usuarios.publico(usuarios.modificar(u["id"], cambio))


@app.get("/yo", tags=["Cuenta"], summary="Mis datos, materias y preferencias")
def ver_cuenta(u: dict = Depends(sesion.usuario_actual)):
    return usuarios.publico(u)


@app.patch("/yo", tags=["Cuenta"], summary="Modificar nombre, email, carreras o cuánto dura una regularizada")
def cambiar_cuenta(cambios: UsuarioCambios, u: dict = Depends(sesion.usuario_actual)):
    valores = cambios.model_dump(exclude_none=True)
    if "carreras" in valores:
        valores["carreras"] = _validar_carreras(valores["carreras"])
    if "email" not in valores:
        return _modificar(u, lambda x: x.update(valores))
    valores["email"] = valores["email"].lower()
    with usuarios.emails:
        otro = usuarios.por_email(valores["email"])
        if otro and otro["id"] != u["id"]:
            raise HTTPException(409, "Ya hay una cuenta con ese email")
        return _modificar(u, lambda x: x.update(valores, recuperar=None))     # el código fue a la casilla anterior


@app.delete("/yo", tags=["Cuenta"], status_code=204, summary="Borrar mi cuenta")
def borrar_cuenta(u: dict = Depends(sesion.usuario_actual)):
    usuarios.borrar(u["id"])
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class CambioClave(BaseModel):
    actual: str = Field(max_length=128)
    nueva: Clave


@app.put("/yo/clave", tags=["Cuenta"], summary="Cambiar la contraseña (cierra las otras sesiones)")
def cambiar_clave(c: CambioClave, u: dict = Depends(sesion.usuario_actual)):
    if not sesion.coincide(c.actual, u["clave"]):
        raise HTTPException(422, "La contraseña actual no es correcta")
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
# Reseñas
# ------------------------------------------------------------------ #
@app.get("/resenas", tags=["Reseñas"], summary="Opiniones (filtrables)")
def listar_resenas(aula: str | None = None, materia_id: str | None = None,
                   carrera_id: str | None = None, usuario_id: str | None = None):
    return usuarios.listar_resenas(aula=aula, materia_id=materia_id, carrera_id=carrera_id, usuario_id=usuario_id)


@app.post("/resenas", tags=["Reseñas"], status_code=201, summary="Opinar sobre un aula o una comisión")
def crear_resena(r: ResenaNueva):
    if not (r.aula or r.materia_id):
        raise HTTPException(422, "Indicá al menos un aula o una materia")
    if r.usuario_id and not usuarios.obtener(r.usuario_id):
        raise HTTPException(404, f"No existe el usuario '{r.usuario_id}'")
    if r.carrera_id:
        c = _carrera(r.carrera_id)
        if r.materia_id and r.materia_id not in c.materias:
            raise HTTPException(422, f"La materia '{r.materia_id}' no está en {c.nombre}")
    return usuarios.crear_resena(r)


@app.delete("/resenas/{rid}", tags=["Reseñas"], status_code=204, summary="Borrar una reseña")
def borrar_resena(rid: str):
    if not usuarios.borrar_resena(rid):
        raise HTTPException(404, f"No existe la reseña '{rid}'")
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
# Mi plan: el camino elegido en cada carrera
# ------------------------------------------------------------------ #
class PlanElegido(BaseModel):
    preferencias: Preferencias = Field(default_factory=Preferencias)
    materias: list[Fija] = Field(min_length=1, max_length=200,
                                 description="Dónde va cada materia. Si dos se superponen, queda la primera de la lista")


def _seguir(u: dict, c: datos.Carrera, p: PlanElegido) -> dict:
    return seguir(c, usuarios.cursadas(u) & set(c.materias), p.preferencias, p.materias)


def _plan_guardado(carrera_id: str, u: dict) -> dict:
    c = _carrera(carrera_id)
    guardado = (u.get("planes") or {}).get(carrera_id)
    if not guardado:
        raise HTTPException(404, f"Todavía no elegiste un camino para {c.nombre}")
    return {**_seguir(u, c, PlanElegido(**guardado)), "guardado_en": guardado["guardado_en"]}


@app.get("/yo/planes/{carrera_id}", tags=["Mi plan"], summary="Mi plan, al día con lo que ya cursé y la última oferta")
def ver_plan(carrera_id: str, u: dict = Depends(sesion.usuario_actual)):
    return _plan_guardado(carrera_id, u)


@app.put("/yo/planes/{carrera_id}", tags=["Mi plan"],
         summary="Guardar el camino elegido o un cambio (mover una materia, otra comisión)")
def guardar_plan(carrera_id: str, p: PlanElegido, u: dict = Depends(sesion.usuario_actual)):
    c = _carrera(carrera_id)
    _resolver_ids(c, [f.id for f in p.materias])
    res = _seguir(u, c, p)
    guardado = {"preferencias": p.preferencias.model_dump(), "materias": res["materias"], "guardado_en": usuarios.ahora()}
    usuarios.modificar(u["id"], lambda x: x.setdefault("planes", {}).__setitem__(carrera_id, guardado))
    return {**res, "guardado_en": guardado["guardado_en"]}


@app.delete("/yo/planes/{carrera_id}", tags=["Mi plan"], status_code=204, summary="Borrar mi plan de esa carrera")
def borrar_plan(carrera_id: str, u: dict = Depends(sesion.usuario_actual)):
    usuarios.modificar(u["id"], lambda x: x.get("planes", {}).pop(carrera_id, None))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/yo/planes/{carrera_id}/excel", tags=["Mi plan"], summary="Mi plan en Excel",
         response_class=Response, responses={200: {"content": {XLSX: {}}}})
def plan_excel(carrera_id: str, u: dict = Depends(sesion.usuario_actual)):
    return Response(exportar(_plan_guardado(carrera_id, u)), media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="mi-plan-{carrera_id}.xlsx"'})


# ------------------------------------------------------------------ #
# Scraping
# ------------------------------------------------------------------ #
def requiere_admin(x_admin_token: str | None = Header(None, description="Valor de ADMIN_TOKEN del .env")):
    """Protege los endpoints que disparan el scraping (son lentos y le pegan al sitio de la UNGS)."""
    esperado = config.admin_token()
    if not esperado:
        raise HTTPException(503, "Scraping deshabilitado: definí ADMIN_TOKEN en el .env para usarlo")
    if not x_admin_token or not secrets.compare_digest(x_admin_token, esperado):
        raise HTTPException(401, "Falta el header X-Admin-Token o es incorrecto")


class PedidoScrapingCarreras(BaseModel):
    filtro: str | None = Field(None, description="Solo carreras cuyo nombre o URL contenga este texto (ej. sistemas)")
    url_carreras: str | None = Field(None, description="Por defecto URL_CARRERAS del .env")


class PedidoScrapingPeriodo(BaseModel):
    url_pdf: str | None = Field(None, description="PDF de la oferta; si falta se busca en URL_PERIODO")
    url_periodo: str | None = None
    anio: int | None = Field(None, ge=2000, le=2100)
    semestre: int | None = Field(None, ge=1, le=2)
    forzar: bool = Field(False, description="Reprocesar aunque el PDF no haya cambiado o la oferta parezca incompleta")


@app.post("/scraping/carreras", tags=["Scraping"], status_code=202, dependencies=[Depends(requiere_admin)],
          summary="Ejecuta extractor-carreras.py en segundo plano (requiere X-Admin-Token)")
def scrapear_carreras(p: PedidoScrapingCarreras | None = None):
    p = p or PedidoScrapingCarreras()
    if not scraping.lanzar("carreras", scraping.trabajo_carreras, p.filtro, p.url_carreras):
        raise HTTPException(409, "Ya hay un scraping de carreras en curso")
    return {"mensaje": "Scraping de carreras iniciado", "estado": "/scraping/estado"}


@app.post("/scraping/periodo", tags=["Scraping"], status_code=202, dependencies=[Depends(requiere_admin)],
          summary="Ejecuta extractor-periodo.py y leer-periodo.py en segundo plano (requiere X-Admin-Token)")
def scrapear_periodo(p: PedidoScrapingPeriodo | None = None):
    p = p or PedidoScrapingPeriodo()
    if not scraping.lanzar("periodo", scraping.trabajo_periodo, p.url_pdf, p.url_periodo, p.anio, p.semestre, p.forzar):
        raise HTTPException(409, "Ya hay un scraping del período en curso")
    return {"mensaje": "Scraping del período iniciado", "estado": "/scraping/estado"}


@app.get("/scraping/estado", tags=["Scraping"], summary="Estado y salida de los últimos scrapings")
def estado_scraping():
    return scraping.estado()
