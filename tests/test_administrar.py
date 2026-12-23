"""Administrar las cuentas: verlas, activarlas y desactivarlas, blanquear la contraseña y borrarlas."""
from itertools import count

import pytest

SISTEMAS = "licenciatura-en-sistemas"
CLAVE = "clave-de-prueba"
_n = count()


def ingresar(cliente, email, clave=CLAVE):
    return cliente.post("/auth/login", json={"email": email, "clave": clave})


def _registrar(cliente, nombre):
    email = f"{nombre.lower()}-{next(_n)}@example.com"
    r = cliente.post("/auth/registro", json={"nombre": nombre, "email": email, "clave": CLAVE, "carreras": [SISTEMAS]})
    assert r.status_code == 201, r.text
    return r.json()["usuario"]["id"], email, {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture
def jefa(cliente):
    """Los headers de la cuenta que administra."""
    from api import usuarios
    _, email, h = _registrar(cliente, "Jefa")
    assert usuarios.poner_admin(email)
    return h


@pytest.fixture
def ana(cliente):
    return _registrar(cliente, "Ana")


def ficha(cliente, jefa, uid):
    return next((u for u in cliente.get("/usuarios", headers=jefa).json() if u["id"] == uid), None)


def test_solo_quien_administra(cliente, jefa, ana):
    uid, _, h = ana
    pedidos = [("GET", "/usuarios"), ("PATCH", f"/usuarios/{uid}"), ("POST", f"/usuarios/{uid}/blanquear"), ("DELETE", f"/usuarios/{uid}")]
    for metodo, ruta in pedidos:
        cuerpo = {"json": {"desactivado": True}} if metodo == "PATCH" else {}
        assert cliente.request(metodo, ruta, **cuerpo).status_code == 401
        assert cliente.request(metodo, ruta, headers=h, **cuerpo).status_code == 403
    assert ficha(cliente, jefa, uid) and cliente.get("/yo", headers=h).status_code == 200


def test_la_lista_no_muestra_nada_privado(cliente, jefa, ana):
    uid, email, h = ana
    mid = cliente.get(f"/carreras/{SISTEMAS}/materias").json()[0]["id"]
    cliente.put(f"/yo/materias/{mid}", headers=h, json={"estado": "aprobada", "nota": 7})
    f = ficha(cliente, jefa, uid)
    assert set(f) == {"id", "nombre", "email", "carreras", "admin", "desactivado", "clave_temporal", "creado_en", "ultimo_ingreso",
                      "materias", "rutas"}
    assert (f["nombre"], f["email"], f["carreras"], f["materias"], f["rutas"]) == ("Ana", email, [SISTEMAS], 1, 0)
    assert f["ultimo_ingreso"] and f["creado_en"] and not f["admin"]


def test_desactivar_y_activar(cliente, jefa, ana, monkeypatch):
    from api import correo
    enviados = []
    monkeypatch.setattr(correo, "enviar", lambda *a: enviados.append(a))
    uid, email, h = ana
    assert cliente.patch(f"/usuarios/{uid}", headers=jefa, json={"desactivado": True}).json()["desactivado"]
    assert cliente.get("/yo", headers=h).status_code == 401                         # se cerró lo que tenía abierto
    r = ingresar(cliente, email)
    assert r.status_code == 403 and "desactivada" in r.json()["detail"]
    assert ingresar(cliente, email, "otra-clave").status_code == 401                # sin la contraseña no se entera
    assert cliente.post("/auth/olvide", json={"email": email}).status_code == 202 and not enviados

    assert not cliente.patch(f"/usuarios/{uid}", headers=jefa, json={"desactivado": False}).json()["desactivado"]
    assert ingresar(cliente, email).status_code == 200


def test_un_codigo_pedido_antes_no_sirve_si_la_desactivan(cliente, jefa, ana):
    from api import sesion
    uid, email, _ = ana
    codigo = sesion.nuevo_codigo(uid)
    cliente.patch(f"/usuarios/{uid}", headers=jefa, json={"desactivado": True})
    r = cliente.post("/auth/restablecer", json={"email": email, "codigo": codigo, "nueva": "clave-nueva-1"})
    assert r.status_code == 422


def test_blanquear_la_clave(cliente, jefa, ana):
    from api import sesion
    uid, email, h = ana
    for _ in range(sesion.MAX_INTENTOS):
        ingresar(cliente, email, "no-me-acuerdo")
    assert ingresar(cliente, email).status_code == 429
    temporal = cliente.post(f"/usuarios/{uid}/blanquear", headers=jefa).json()["clave"]
    assert len(temporal) == 14 and ficha(cliente, jefa, uid)["clave_temporal"]
    assert cliente.get("/yo", headers=h).status_code == 401 and ingresar(cliente, email).status_code == 401

    r = ingresar(cliente, email, temporal)
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert r.status_code == 200 and r.json()["usuario"]["clave_temporal"] and cliente.get("/yo", headers=h).json()["clave_temporal"]
    # hasta que elija la suya no puede hacer otra cosa
    assert cliente.get("/yo/avance", headers=h).status_code == 403
    assert cliente.patch("/yo", headers=h, json={"nombre": "Otra"}).status_code == 403
    assert cliente.put("/yo/clave", headers=h, json={"nueva": temporal}).status_code == 422
    r = cliente.put("/yo/clave", headers=h, json={"nueva": "la-que-eligio"})
    assert r.status_code == 200 and not r.json()["usuario"]["clave_temporal"]
    assert cliente.get("/yo/avance", headers={"Authorization": f"Bearer {r.json()['token']}"}).status_code == 200
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert cliente.put("/yo/clave", headers=h, json={"nueva": "sin-la-actual"}).status_code == 422      # ya no es temporal
    assert ingresar(cliente, email, temporal).status_code == 401 and ingresar(cliente, email, "la-que-eligio").status_code == 200


def test_corregir_el_email(cliente, jefa, ana):
    uid, email, _ = ana
    _, ocupado, _ = _registrar(cliente, "Beto")
    r = cliente.patch(f"/usuarios/{uid}", headers=jefa, json={"nombre": "Ana Paz", "email": f"Bien-{email}"})
    assert r.status_code == 200 and (r.json()["nombre"], r.json()["email"]) == ("Ana Paz", f"bien-{email}")
    assert ingresar(cliente, f"bien-{email}").status_code == 200
    assert cliente.patch(f"/usuarios/{uid}", headers=jefa, json={"email": ocupado}).status_code == 409
    assert cliente.patch(f"/usuarios/{uid}", headers=jefa, json={"email": "sin-arroba"}).status_code == 422
    # lo demás no se cambia desde acá
    cliente.patch(f"/usuarios/{uid}", headers=jefa, json={"admin": True, "clave": "x"})
    assert not ficha(cliente, jefa, uid)["admin"] and ingresar(cliente, f"bien-{email}").status_code == 200


def test_borrar_y_no_quedarse_sin_administracion(cliente, jefa, ana):
    uid = ana[0]
    assert cliente.delete(f"/usuarios/{uid}", headers=jefa).status_code == 204 and not ficha(cliente, jefa, uid)
    assert cliente.delete(f"/usuarios/{uid}", headers=jefa).status_code == 404
    yo = cliente.get("/yo", headers=jefa).json()["id"]
    for r in (cliente.delete(f"/usuarios/{yo}", headers=jefa), cliente.post(f"/usuarios/{yo}/blanquear", headers=jefa),
              cliente.patch(f"/usuarios/{yo}", headers=jefa, json={"desactivado": True})):
        assert r.status_code == 409
    assert cliente.get("/yo", headers=jefa).json()["admin"]
