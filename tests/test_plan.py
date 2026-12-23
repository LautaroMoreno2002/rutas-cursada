"""Mi plan: guardar el camino elegido y ajustarlo a mano."""
import pytest

SISTEMAS = "licenciatura-en-sistemas"
RUTA = f"/yo/planes/{SISTEMAS}"


@pytest.fixture
def h(cliente, request):
    r = cliente.post("/auth/registro", json={"nombre": "Ana", "email": f"{request.node.name.replace('_', '')}@example.com",
                                             "clave": "clave-de-ana", "carreras": [SISTEMAS]})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def materias(plan):
    return [{"id": m["id"], "anio": s["anio"], "semestre": s["semestre"], "comision": m["clave"]}
            for s in plan["semestres"] for m in s["materias"] if not m["continuacion"]]


@pytest.fixture
def plan(cliente, h):
    """El primer camino, ya guardado."""
    camino = cliente.post(f"/carreras/{SISTEMAS}/planificar", json={}).json()["planes"][0]
    r = cliente.put(RUTA, headers=h, json={"materias": materias(camino)})
    assert r.status_code == 200, r.text
    return r.json()


def mover(cliente, h, plan, mid, **cambio):
    otras = [m for m in plan["materias"] if m["id"] != mid]
    actual = next(m for m in plan["materias"] if m["id"] == mid)
    r = cliente.put(RUTA, headers=h, json={"materias": [{**actual, **cambio}, *otras]})
    assert r.status_code == 200, r.text
    return r.json()


def lugar(plan, mid):
    return next((m["anio"], m["semestre"]) for m in plan["materias"] if m["id"] == mid)


def test_guardar_y_volver_a_ver(cliente, h):
    assert cliente.get(RUTA, headers=h).status_code == 404
    camino = cliente.post(f"/carreras/{SISTEMAS}/planificar", json={}).json()["planes"][0]
    cliente.put(RUTA, headers=h, json={"materias": materias(camino)})
    r = cliente.get(RUTA, headers=h).json()
    assert r["avisos"] == [] and sorted(materias(r["planes"][0]), key=str) == sorted(materias(camino), key=str)
    assert SISTEMAS in cliente.get("/yo", headers=h).json()["planes"]
    assert cliente.get(f"{RUTA}/excel", headers=h).content[:2] == b"PK"
    assert cliente.delete(RUTA, headers=h).status_code == 204 and cliente.get(RUTA, headers=h).status_code == 404


def test_postergar_corre_las_que_dependen_y_lo_avisa(cliente, h, plan):
    antes = lugar(plan, "programacion-i")
    despues = (antes[0] + 1, antes[1])
    r = mover(cliente, h, plan, "programacion-i", anio=despues[0], comision=None)
    assert lugar(r, "programacion-i") == despues
    assert lugar(r, "programacion-ii") > despues                    # la correlativa se corrió sola
    assert any(a.startswith("Programación II no va") and "le falta Programación I" in a for a in r["avisos"])
    assert cliente.get(RUTA, headers=h).json()["avisos"] == []      # quedó guardado con los cambios


def test_lo_que_no_se_puede_se_explica(cliente, h, plan):
    inicio = plan["inicio"]
    r = mover(cliente, h, plan, "programacion-iii", anio=inicio["anio"], semestre=inicio["semestre"])
    assert lugar(r, "programacion-iii") > (inicio["anio"], inicio["semestre"])
    assert any(a.startswith("Programación III no va") and "le falta Programación II" in a for a in r["avisos"])
    r = mover(cliente, h, r, "taller-de-tesina-de-licenciatura", anio=2035, semestre=2)
    assert any("inscripción abre solo en el 1° semestre" in a for a in r["avisos"])


def test_elegir_comision(cliente, h, plan):
    oferta = {m["id"]: m["comisiones"] for m in cliente.get(f"/carreras/{SISTEMAS}/oferta").json()["materias"]}
    mid, otra = next((m["id"], c["clave"]) for m in plan["materias"] for c in oferta.get(m["id"], []) if c["clave"] != m["comision"])
    r = mover(cliente, h, plan, mid, comision=otra)
    assert next(m["comision"] for m in r["materias"] if m["id"] == mid) == otra
    r = mover(cliente, h, r, mid, comision="COM-99 · Lunes 8 a 10")
    assert any("ya no está la comisión COM-99" in a for a in r["avisos"])


def test_se_pone_al_dia_con_lo_cursado(cliente, h, plan):
    primero = plan["planes"][0]["semestres"][0]
    cursadas = [m["id"] for m in primero["materias"]]
    cliente.put("/yo/cursadas", headers=h, json={"carrera_id": SISTEMAS, "materias": cursadas})
    r = cliente.get(RUTA, headers=h).json()
    assert r["avisos"] == [] and r["planes"][0]["semestres"][0]["etiqueta"] != primero["etiqueta"]
    assert not {m["id"] for m in r["materias"]} & set(cursadas)


def test_lo_que_ya_paso_y_no_se_curso_se_reubica(cliente, h, plan):
    r = mover(cliente, h, plan, "programacion-i", anio=2020)
    assert lugar(r, "programacion-i")[0] >= plan["inicio"]["anio"]
    assert any("ese semestre ya pasó" in a for a in r["avisos"])


def test_plan_invalido(cliente, h):
    m = {"id": "programacion-i", "anio": 2027, "semestre": 1}
    assert cliente.put(RUTA, json={"materias": [m]}).status_code == 401
    assert cliente.put(RUTA, headers=h, json={"materias": []}).status_code == 422
    assert cliente.put(RUTA, headers=h, json={"materias": [{**m, "id": "nada"}]}).status_code == 422
    assert cliente.put(RUTA, headers=h, json={"materias": [{**m, "semestre": 3}]}).status_code == 422
    assert cliente.put("/yo/planes/nada", headers=h, json={"materias": [m]}).status_code == 404
