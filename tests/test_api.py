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
    assert len(d["itinerarios"]) == 2 and len(d["ambitos_desempeno"]) == 5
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
# Reseñas
# ------------------------------------------------------------------ #
def test_resenas_y_aulas(cliente):
    def cuenta(email):
        r = cliente.post("/auth/registro", json={"nombre": "Ana", "email": email, "clave": "clave-de-ana", "carreras": ["licenciatura-en-sistemas"]})
        return {"Authorization": f"Bearer {r.json()['token']}"}

    h, otra = cuenta("resena1@example.com"), cuenta("resena2@example.com")
    r = cliente.post("/resenas", headers=h, json={"aula": "7114", "puntaje": 4, "comentario": "Buena ventilación"})
    assert r.status_code == 201
    cliente.post("/resenas", headers=otra, json={"aula": "7114", "puntaje": 2})
    assert cliente.post("/resenas", json={"aula": "7114", "puntaje": 1}).status_code == 401          # hay que ingresar
    assert cliente.post("/resenas", headers=h, json={"puntaje": 3}).status_code == 422
    assert cliente.post("/resenas", headers=h, json={"aula": "7114", "puntaje": 9}).status_code == 422
    aula = next(a for a in cliente.get("/aulas").json() if a["aula"] == "7114")
    assert aula["resenas"] == 2 and aula["puntaje_promedio"] == 3.0
    rid = r.json()["id"]
    assert cliente.delete(f"/resenas/{rid}").status_code == 401
    assert cliente.delete(f"/resenas/{rid}", headers=otra).status_code == 404                        # es de otra persona
    assert cliente.delete(f"/resenas/{rid}", headers=h).status_code == 204
    quedan = cliente.get("/resenas", params={"aula": "7114"}).json()
    assert len(quedan) == 1 and "usuario_id" not in quedan[0]
    cliente.delete("/yo", headers=otra)
    assert len(cliente.get("/resenas", params={"aula": "7114"}).json()) == 1                         # sin la cuenta, la opinión queda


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


def test_plan_avisa_lo_que_no_se_puede_ubicar(cliente, aprobadas_lautaro):
    p = cliente.post(f"{C}/planificar", json={"aprobadas": aprobadas_lautaro, "preferencias": {
        "turnos": ["noche"], "sabado_cualquier_turno": False}}).json()["planes"][0]
    # Informática y Sociedad solo se dicta sábado a la mañana -> no se puede ubicar
    assert [m["nombre"] for m in p["sin_ubicar"]] == ["Informática y Sociedad"]


TESINA = "taller-de-tesina-de-licenciatura"


def test_anuales_solo_en_el_primer_semestre(cliente, aprobadas_lautaro):
    listas = aprobadas_lautaro + ["proyecto-profesional-ii", "bases-de-datos-ii"]   # correlativas de la tesina
    for inicio in (1, 2):
        res = cliente.post(f"{C}/planificar", json={"aprobadas": listas, "preferencias": {
            "inicio_anio": 2027, "inicio_semestre": inicio, "trabaja": True}}).json()
        for p in res["planes"]:
            partes = [(s["semestre"], m) for s in p["semestres"] for m in s["materias"] if m["id"] == TESINA]
            assert [(sem, m["continuacion"]) for sem, m in partes] == [(1, False), (2, True)]
            assert all((m["dias"], m["horarios_texto"]) == ("Jueves", "18 a 22") for _, m in partes)
            if inicio == 2:
                fila = next(x for x in p["semestres"][0]["pendientes"] if x["id"] == TESINA)
                assert not fila["disponible"] and fila["correlativas_faltantes"] == ["Anual: se inscribe en el 1° semestre"]

    # la oferta cargada es de un 2° semestre: no está para inscribirse
    of = cliente.get(f"{C}/oferta").json()
    assert [m["id"] for m in of["solo_primer_semestre"]] == [TESINA]
    assert of["solo_primer_semestre"][0]["comisiones"][0]["clases"][0]["dia_nombre"] == "Jueves"
    assert TESINA not in [m["id"] for m in of["materias"] + of["sin_oferta"]]
    g = cliente.get(f"{C}/correlativas", params={"aprobadas": listas}).json()
    assert next(n for n in g["nodos"] if n["id"] == TESINA)["estado"] == "bloqueada"


def test_anuales_con_oferta_de_primer_semestre(cliente, admin):
    cliente.put("/oferta/periodo", headers=admin, json={"anio": 2027, "semestre": 1})
    try:
        of = cliente.get(f"{C}/oferta").json()
        assert of["solo_primer_semestre"] == [] and TESINA in [m["id"] for m in of["materias"]]
    finally:
        cliente.put("/oferta/periodo", headers=admin, json={"anio": 2026, "semestre": 2})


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


def test_validaciones(cliente, admin):
    assert cliente.post(f"{C}/planificar", json={"aprobadas": ["Materia Inventada"]}).status_code == 422
    assert cliente.post(f"{C}/planificar", json={"preferencias": {"turnos": ["madrugada"]}}).status_code == 422
    assert cliente.put("/oferta/periodo", headers=admin, json={"anio": 2027, "semestre": 3}).status_code == 422
    assert cliente.put("/oferta/periodo", json={"anio": 2027, "semestre": 1}).status_code == 401


def test_nombres_parecidos_no_se_confunden():
    from api.normalizacion import clave, mejor_coincidencia

    def buscar(nombre, *plan):
        return mejor_coincidencia(nombre, {clave(p): p for p in plan})
    assert buscar("QUÍMICA ORGÁNICA", "Química Inorgánica") is None
    assert buscar("INTRODUCCIÓN A LA FÍSICA", "Introducción a la Logística") is None
    assert buscar("METODOLOGÍA DE LA INVESTIGACIÓN CUANTITATIVA", "Metodología de la Investigación Cualitativa") is None
    assert buscar("INGLÉS LECTOCOMPRENSIÓN I", "Inglés Lectocompensión I") == "Inglés Lectocompensión I"


# ------------------------------------------------------------------ #
# Prioridad, horarios exactos y fecha para recibirse
# ------------------------------------------------------------------ #
def _pedir(cliente, **prefs):
    return cliente.post(f"{C}/planificar", json={"preferencias": prefs})


def test_horarios_por_dia(cliente):
    libres = {1: ("08:00", "12:00"), 3: ("17:30", "22:00"), 5: ("08:00", "22:00")}
    horarios = [{"dia": d, "desde": a, "hasta": b} for d, (a, b) in libres.items()]
    r = _pedir(cliente, horarios=horarios, turnos=["tarde"], dias=[2]).json()     # los horarios mandan
    clases = [c for s in r["planes"][0]["semestres"] for m in s["materias"] for c in m["clases"] if c["inicio"]]
    assert clases
    for c in clases:
        desde, hasta = libres[c["dia"]]
        assert desde <= c["inicio"] and c["fin"] <= hasta
    assert _pedir(cliente, horarios=[{"dia": 1, "desde": "20:00", "hasta": "18:00"}]).status_code == 422
    assert _pedir(cliente, horarios=[{"dia": 1, "desde": "8", "hasta": "25:00"}]).status_code == 422


def test_prioridad_de_las_anuales():
    from api import datos
    from api.planificador import Planificador, Preferencias
    c = datos.carreras()["licenciatura-en-sistemas"]
    anual = next(m for m in c.materias.values() if m.anual)
    otra = next(m for m in c.materias.values() if not m.anual)

    def antes(prioridad):
        p = Planificador(c, set(), Preferencias(prioridad=prioridad))
        return p.prioridad(anual, "camino_critico") < p.prioridad(otra, "camino_critico")
    assert Preferencias().prioridad == "anuales"
    assert antes("anuales") and not antes("semestrales")


def test_fecha_para_recibirse(cliente):
    assert _pedir(cliente).json()["objetivo"] is None
    r = _pedir(cliente, max_materias=4, terminar_anio=2040).json()
    assert r["objetivo"]["viable"] and not r["objetivo"]["motivos"]

    o = _pedir(cliente, max_materias=4, terminar_anio=2027).json()["objetivo"]
    assert not o["viable"] and o["imposible"] and "correlativas" in o["motivos"][0]

    # con pocas materias por semestre no se llega: la sugerencia tiene que funcionar
    pedido = {"max_materias": 2, "terminar_anio": 2033, "terminar_semestre": 2}
    o = _pedir(cliente, **pedido).json()["objetivo"]
    assert not o["viable"] and "por semestre" in o["motivos"][0] and o["sugerencias"]
    for s in o["sugerencias"]:
        assert _pedir(cliente, **{**pedido, **s["cambios"]}).json()["objetivo"]["viable"], s["texto"]

    # una materia que solo se dicta un día que no puede: se sugiere ese horario
    semana = [{"dia": d, "desde": "07:00", "hasta": "23:00"} for d in range(1, 6)]
    o = _pedir(cliente, max_materias=4, terminar_anio=2033, horarios=semana).json()["objetivo"]
    assert "Informática y Sociedad" in o["motivos"][0] and "sábado de 09:00 a 13:00" in o["sugerencias"][0]["texto"]

    o = _pedir(cliente, terminar_anio=2020).json()["objetivo"]
    assert "anterior" in o["motivos"][0]
