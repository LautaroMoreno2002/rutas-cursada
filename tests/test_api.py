from io import BytesIO

from openpyxl import load_workbook

C = "/carreras/licenciatura-en-sistemas"


# ------------------------------------------------------------------ #
# Datos scrapeados
# ------------------------------------------------------------------ #
def test_estado(cliente):
    e = cliente.get("/estado").json()
    assert e["carreras"]["cantidad"] == 1 and e["oferta"]["actividades"] == 34
    assert e["oferta"]["periodo"]["anio"] == 2026 and e["oferta"]["periodo"]["semestre"] == 2


def test_listado_y_detalle(cliente):
    lista = cliente.get("/carreras").json()
    assert lista[0]["id"] == "licenciatura-en-sistemas" and lista[0]["cantidad_materias"] == 37
    assert cliente.get("/carreras?q=sistem").json() and not cliente.get("/carreras?q=medicina").json()
    d = cliente.get(C).json()
    assert d["duracion"] == "5 años" and d["titulo"] == "Licenciado/a en Sistemas"
    assert len(d["itinerarios"]) == 2 and len(d["ambitos_desempeno"]) == 6
    assert cliente.get("/carreras/no-existe").status_code == 404


def test_correlativas_resueltas(cliente):
    mats = {m["nombre"]: m for m in cliente.get(f"{C}/materias").json()}
    assert [c["nombre"] for c in mats["Proyecto Profesional I"]["correlativas"]] == [
        "Problemas Socioeconómicos Contemporáneos", "Taller de Lectura y Escritura en las Disciplinas",
        "Bases de Datos I", "Ingeniería de Software I", "Especificaciones y Verificación de Software"]
    assert mats["Laboratorio Interdisciplinario"]["requiere_cantidad_materias"] == 14
    assert mats["Taller de Tesina de Licenciatura"]["regimen"] == "Anual"
    m = cliente.get(f"{C}/materias/programacion-iii").json()
    assert {x["nombre"] for x in m["habilita_a"]} >= {"Bases de Datos II", "Ingeniería de Software I"}
    assert m["comisiones"][0]["clases"][0] == {
        "dia": 2, "dia_nombre": "Martes", "inicio": "18:00", "fin": "22:00", "tipo": "Presencial",
        "aula": None, "edificacion": None, "compartido_con": None}


def test_itinerario_con_nombres_distintos(cliente):
    it = cliente.get(f"{C}/itinerarios").json()[0]
    sexto = next(s for s in it["semestres"] if s["orden"] == 6)
    # "Especificación y verificación de software" (itinerario) -> materia del plan
    assert "especificaciones-y-verificacion-de-software" in [m["id"] for m in sexto["materias"]]


def test_arbol(cliente):
    g = cliente.get(f"{C}/correlativas", params={"aprobadas": ["Programación I"]}).json()
    estados = {n["id"]: n["estado"] for n in g["nodos"]}
    assert estados["programacion-i"] == "aprobada" and estados["programacion-ii"] == "bloqueada"
    assert len(g["aristas"]) == 58 and g["avance"]["materias_aprobadas"] == 1


def test_oferta_sin_comisiones_repetidas(cliente):
    """leer-periodo.py agrega la comisión una vez por día: la API las une."""
    of = cliente.get("/oferta", params={"q": "probabilidad"}).json()
    assert len(of) == 1
    coms = of[0]["comisiones"]
    assert [c["comision"] for c in coms] == ["COM-01", "COM-02"]
    assert [(x["dia"], x["inicio"], x["fin"]) for x in coms[0]["clases"]] == [(2, "18:00", "22:00"), (4, "18:00", "20:00")]
    assert cliente.get("/oferta", params={"dia": 6}).json()
    oc = cliente.get(f"{C}/oferta").json()
    assert {m["nombre"] for m in oc["sin_oferta"]} == {"Taller de Utilitarios", "Inglés Lectocomprensión I",
                                                     "Inglés Lectocomprensión II", "Inglés Lectocomprensión III"}


# ------------------------------------------------------------------ #
# Usuarios y reseñas
# ------------------------------------------------------------------ #
def test_usuario_completo(cliente, datos_dir):
    u = cliente.post("/usuarios", json={"nombre": "Lautaro", "carrera_id": "licenciatura-en-sistemas"}).json()
    uid = u["id"]
    assert (datos_dir / "usuarios" / f"{uid}.json").exists()

    r = cliente.post(f"/usuarios/{uid}/materias/aprobadas", json={"aprobadas": ["Programación III"]}).json()
    # incluye las correlativas de Programación III
    assert {"programacion-iii", "programacion-ii", "programacion-i", "introduccion-a-la-programacion"} <= set(r["materias"])

    r = cliente.put(f"/usuarios/{uid}/materias/bases-de-datos-i", json={"estado": "aprobada", "nota": 8}).json()
    assert r["materias"]["bases-de-datos-i"]["nota"] == 8
    cliente.put(f"/usuarios/{uid}/materias/Lógica y Teoría de Números", json={"estado": "aprobada", "nota": 6})
    cliente.put(f"/usuarios/{uid}/materias/ingenieria-de-software-i", json={"estado": "cursando"})

    av = cliente.get(f"/usuarios/{uid}/avance").json()
    assert av["promedio"] == 7.0 and av["cursando"] == ["Ingeniería de Software I"]
    assert av["materias_aprobadas"] >= 10

    assert cliente.put(f"/usuarios/{uid}/materias/no-existe", json={}).status_code == 422
    assert cliente.put(f"/usuarios/{uid}/materias/bases-de-datos-i", json={"nota": 11}).status_code == 422
    assert cliente.delete(f"/usuarios/{uid}/materias/ingenieria-de-software-i").status_code == 200

    cliente.put(f"/usuarios/{uid}/preferencias", json={"trabaja": True, "max_materias": 2})
    assert cliente.get(f"/usuarios/{uid}").json()["preferencias"]["max_materias"] == 2
    assert cliente.patch(f"/usuarios/{uid}", json={"nombre": "Lauti"}).json()["nombre"] == "Lauti"
    assert any(x["id"] == uid for x in cliente.get("/usuarios").json())

    assert cliente.delete(f"/usuarios/{uid}").status_code == 204
    assert cliente.get(f"/usuarios/{uid}").status_code == 404
    assert cliente.get("/usuarios/../../etc").status_code == 404


def test_resenas_y_aulas(cliente):
    r = cliente.post("/resenas", json={"aula": "7114", "puntaje": 4, "comentario": "Buena ventilación"})
    assert r.status_code == 201
    cliente.post("/resenas", json={"aula": "7114", "puntaje": 2})
    assert cliente.post("/resenas", json={"puntaje": 3}).status_code == 422
    assert cliente.post("/resenas", json={"aula": "7114", "puntaje": 9}).status_code == 422
    aula = next(a for a in cliente.get("/aulas").json() if a["aula"] == "7114")
    assert aula["resenas"] == 2 and aula["puntaje_promedio"] == 3.0
    rid = r.json()["id"]
    assert cliente.delete(f"/resenas/{rid}").status_code == 204
    assert len(cliente.get("/resenas", params={"aula": "7114"}).json()) == 1


# ------------------------------------------------------------------ #
# Planificación
# ------------------------------------------------------------------ #
def test_plan_caso_excel(cliente, aprobadas_lautaro):
    res = cliente.post(f"{C}/planificar", json={
        "aprobadas": aprobadas_lautaro, "preferencias": {"trabaja": True, "max_materias": 3}}).json()
    assert res["avance"]["porcentaje_materias"] == 73.0
    assert res["inicio"] == {"anio": 2026, "semestre": 2}
    p = res["planes"][0]
    primero = {m["nombre"] for m in p["semestres"][0]["materias"]}
    assert {"Bases de Datos II", "Proyecto Profesional II"} <= primero
    assert "Práctica Profesional Supervisada" not in primero
    assert p["semestres"][0]["fuente_oferta"] == "real" and not p["sin_ubicar"]
    # sin superposiciones y todo de noche (salvo sábado)
    for s in p["semestres"]:
        for m in s["materias"]:
            for c in m["clases"]:
                assert not c["inicio"] or c["dia"] == 6 or c["inicio"] >= "18:00"
        mats = s["materias"]
        for i, a in enumerate(mats):
            for b in mats[i + 1:]:
                for x in a["clases"]:
                    for y in b["clases"]:
                        if x["inicio"] and y["inicio"] and x["dia"] == y["dia"]:
                            assert x["fin"] <= y["inicio"] or y["fin"] <= x["inicio"], (a["nombre"], b["nombre"])
    tesina = [s["etiqueta"] for s in p["semestres"] for m in s["materias"] if m["id"] == "taller-de-tesina-de-licenciatura"]
    assert len(tesina) == 2


def test_plan_desde_cero_respeta_correlativas(cliente):
    res = cliente.post(f"{C}/planificar", json={"preferencias": {"inicio_anio": 2027, "inicio_semestre": 1,
                                                                  "max_materias": 4}}).json()
    mats = {m["id"]: m for m in cliente.get(f"{C}/materias").json()}
    for p in res["planes"]:
        hechas = set()
        for s in p["semestres"]:
            for m in s["materias"]:
                if not m["continuacion"]:
                    assert {c["id"] for c in mats[m["id"]]["correlativas"]} <= hechas, (m["nombre"], s["etiqueta"])
            hechas |= {m["id"] for m in s["materias"] if not m["anual"] or m["continuacion"]}
        assert not p["sin_ubicar"]


def test_plan_con_usuario_guardado(cliente, aprobadas_lautaro):
    uid = cliente.post("/usuarios", json={"nombre": "Prueba", "carrera_id": "licenciatura-en-sistemas"}).json()["id"]
    cliente.post(f"/usuarios/{uid}/materias/aprobadas", json={"aprobadas": aprobadas_lautaro})
    cliente.put(f"/usuarios/{uid}/preferencias", json={"turnos": ["noche"], "sabado_cualquier_turno": False})
    p = cliente.post(f"{C}/planificar", json={"usuario_id": uid}).json()["planes"][0]
    # Informática y Sociedad solo se dicta sábado a la mañana -> no se puede ubicar
    assert [m["nombre"] for m in p["sin_ubicar"]] == ["Informática y Sociedad"]


def test_excel(cliente, aprobadas_lautaro):
    r = cliente.post(f"{C}/planificar/excel?camino=1",
                     json={"aprobadas": aprobadas_lautaro, "preferencias": {"trabaja": True}})
    assert r.status_code == 200 and r.content[:2] == b"PK"
    wb = load_workbook(BytesIO(r.content))
    ws = wb["Camino Materias"]
    assert ws["A1"].value == "2° SEMESTRE 2026"
    assert [ws.cell(2, c).value for c in range(9, 16)] == ["Cursar", "Disp", "Materias", "Dias", "Horarios", "HS", "Correlativas"]
    assert ws.cell(3 + 11, 2).value == "Bases de Datos II"   # lunes 18 hs
    assert "Resumen" in wb.sheetnames


def test_validaciones(cliente):
    assert cliente.post(f"{C}/planificar", json={"aprobadas": ["Materia Inventada"]}).status_code == 422
    assert cliente.post(f"{C}/planificar", json={"preferencias": {"turnos": ["madrugada"]}}).status_code == 422
    assert cliente.post("/usuarios", json={"nombre": "x", "carrera_id": "nada"}).status_code == 404
    assert cliente.put("/oferta/periodo", json={"anio": 2027, "semestre": 3}).status_code == 422
