"""
API de Rutas de Cursada (FastAPI, sin base de datos: todo en archivos JSON).

    cd src
    uvicorn api.main:app --reload

Documentación interactiva: http://localhost:8000/docs
"""
from __future__ import annotations

import secrets

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from api import config, datos, scraping, usuarios
from api.excel import exportar
from api.normalizacion import clave
from api.planificador import Preferencias, avance, planificar
from api.usuarios import MateriaUsuario, ResenaNueva, UsuarioCambios, UsuarioNuevo

app = FastAPI(
    title="Rutas de Cursada UNGS",
    version="1.0.0",
    description="Carreras, correlativas, oferta de comisiones, datos del estudiante y planificación "
                "de la cursada. Los datos salen de los scripts de src/scrapper y se guardan en JSON.",
    openapi_tags=[
        {"name": "Carreras", "description": "Plan de estudios, correlativas, itinerarios y ámbitos"},
        {"name": "Oferta", "description": "Comisiones, días y horarios del período"},
        {"name": "Usuarios", "description": "Materias aprobadas, notas y preferencias"},
        {"name": "Reseñas", "description": "Opiniones de aulas y comisiones"},
        {"name": "Planificación", "description": "Caminos por semestre y exportación a Excel"},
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


def _usuario(uid: str) -> dict:
    u = usuarios.obtener(uid)
    if not u:
        raise HTTPException(404, f"No existe el usuario '{uid}'")
    return u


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
        "usuarios": len(usuarios.listar()),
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
                       aprobadas: list[str] = Query([], description="ids o nombres"),
                       usuario_id: str | None = None):
    c = _carrera(carrera_id)
    ok = _resolver_ids(c, aprobadas)
    if usuario_id:
        ok |= usuarios.aprobadas(_usuario(usuario_id)) & set(c.materias)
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
        elif set(m.correlativas) <= ok and (m.requiere_cantidad or 0) <= len(ok):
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
    return {
        "periodo": datos.periodo_actual(),
        "materias": [{"id": m.id, "nombre": m.nombre, "comisiones": [x.a_dict() for x in of[m.id]]}
                     for m in c.materias.values() if m.id in of],
        "sin_oferta": [{"id": m.id, "nombre": m.nombre} for m in c.materias.values() if m.id not in of],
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
# Usuarios
# ------------------------------------------------------------------ #
@app.get("/usuarios", tags=["Usuarios"], summary="Listado de usuarios")
def listar_usuarios():
    return usuarios.listar()


@app.post("/usuarios", tags=["Usuarios"], status_code=201, summary="Crear usuario")
def crear_usuario(datos_in: UsuarioNuevo):
    if datos_in.carrera_id:
        _carrera(datos_in.carrera_id)
    return usuarios.crear(datos_in)


@app.get("/usuarios/{uid}", tags=["Usuarios"], summary="Usuario con sus materias y preferencias")
def ver_usuario(uid: str):
    return _usuario(uid)


@app.patch("/usuarios/{uid}", tags=["Usuarios"], summary="Modificar nombre, email o carrera")
def cambiar_usuario(uid: str, cambios: UsuarioCambios):
    valores = cambios.model_dump(exclude_unset=True)
    if valores.get("carrera_id"):
        _carrera(valores["carrera_id"])
    _usuario(uid)
    return usuarios.modificar(uid, lambda u: u.update(valores))


@app.delete("/usuarios/{uid}", tags=["Usuarios"], status_code=204, summary="Borrar usuario")
def borrar_usuario(uid: str):
    if not usuarios.borrar(uid):
        raise HTTPException(404, f"No existe el usuario '{uid}'")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _carrera_de(u: dict) -> datos.Carrera:
    if not u.get("carrera_id"):
        raise HTTPException(422, "El usuario no tiene carrera asignada (PATCH /usuarios/{id} con carrera_id)")
    return _carrera(u["carrera_id"])


@app.put("/usuarios/{uid}/materias/{materia_id}", tags=["Usuarios"],
         summary="Registrar una materia (aprobada, regular, cursando o libre) con nota")
def registrar_materia(uid: str, materia_id: str, m: MateriaUsuario):
    c = _carrera_de(_usuario(uid))
    mid = next(iter(_resolver_ids(c, [materia_id])))
    return usuarios.modificar(uid, lambda u: u.setdefault("materias", {}).__setitem__(mid, m.model_dump()))


class MateriasLote(BaseModel):
    aprobadas: list[str] = Field(description="ids o nombres de materias")
    incluir_correlativas: bool = Field(True, description="Marca también las correlativas como aprobadas")


@app.post("/usuarios/{uid}/materias/aprobadas", tags=["Usuarios"], summary="Marcar varias materias aprobadas")
def aprobar_varias(uid: str, lote: MateriasLote):
    c = _carrera_de(_usuario(uid))
    ids = _resolver_ids(c, lote.aprobadas)
    if lote.incluir_correlativas:
        pila = list(ids)
        while pila:
            for r in c.materias[pila.pop()].correlativas:
                if r not in ids:
                    ids.add(r)
                    pila.append(r)

    def aplicar(u):
        mats = u.setdefault("materias", {})
        for mid in ids:
            mats.setdefault(mid, {"estado": "aprobada", "nota": None, "anio": None, "semestre": None, "comision": None})
            mats[mid]["estado"] = "aprobada"

    return usuarios.modificar(uid, aplicar)


@app.delete("/usuarios/{uid}/materias/{materia_id}", tags=["Usuarios"], summary="Quitar una materia registrada")
def quitar_materia(uid: str, materia_id: str):
    u = _usuario(uid)
    if materia_id not in (u.get("materias") or {}):
        raise HTTPException(404, f"'{materia_id}' no está registrada para este usuario")
    return usuarios.modificar(uid, lambda x: x["materias"].pop(materia_id))


@app.get("/usuarios/{uid}/avance", tags=["Usuarios"], summary="Porcentaje de carrera y promedio")
def avance_usuario(uid: str):
    u = _usuario(uid)
    c = _carrera_de(u)
    notas = [v["nota"] for v in u.get("materias", {}).values() if v.get("estado") == "aprobada" and v.get("nota")]
    return {**avance(c, usuarios.aprobadas(u)),
            "promedio": round(sum(notas) / len(notas), 2) if notas else None,
            "cursando": [c.materias[k].nombre for k, v in u.get("materias", {}).items()
                         if v.get("estado") == "cursando" and k in c.materias]}


@app.put("/usuarios/{uid}/preferencias", tags=["Usuarios"], summary="Guardar preferencias de planificación")
def guardar_preferencias(uid: str, prefs: Preferencias):
    _usuario(uid)
    return usuarios.modificar(uid, lambda u: u.__setitem__("preferencias", prefs.model_dump()))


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
    if r.usuario_id:
        _usuario(r.usuario_id)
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
    aprobadas: list[str] = Field(default_factory=list, description="ids o nombres de materias aprobadas")
    usuario_id: str | None = Field(None, description="Usa las aprobadas y preferencias guardadas del usuario")
    preferencias: Preferencias | None = None


def _plan(carrera_id: str, pedido: PedidoPlan) -> dict:
    c = _carrera(carrera_id)
    aprobadas = _resolver_ids(c, pedido.aprobadas)
    prefs = pedido.preferencias
    if pedido.usuario_id:
        u = _usuario(pedido.usuario_id)
        aprobadas |= usuarios.aprobadas(u) & set(c.materias)
        if prefs is None and u.get("preferencias"):
            prefs = Preferencias(**u["preferencias"])
    return planificar(c, aprobadas, prefs or Preferencias())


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
