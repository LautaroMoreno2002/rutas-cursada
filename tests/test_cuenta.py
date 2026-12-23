"""Registro, sesión y datos del estudiante."""
from datetime import datetime, timedelta, timezone
from itertools import count

import pytest
from sqlalchemy import select, update

from db import db, tablas as t

SISTEMAS = "licenciatura-en-sistemas"
_n = count()


@pytest.fixture
def cuenta(cliente):
    """Una cuenta nueva por test: (headers con el token, datos del registro)."""
    datos = {"nombre": "Ana", "email": f"ana{next(_n)}@example.com", "clave": "clave-de-ana", "carreras": [SISTEMAS],
             "preferencias": {"trabaja": True, "turnos": ["noche"], "max_materias": 2}}
    r = cliente.post("/auth/registro", json=datos)
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}, datos


def en_la_base(uid) -> str:
    """Todo lo guardado de ese usuario, como texto."""
    with db.leer() as con:
        return str([con.execute(select(x).where((x.c.id if x is t.usuario else x.c.usuario_id) == uid)).all()
                    for x in (t.usuario, t.sesion, t.usuario_materia, t.ruta)])


def test_registro_guarda_todo_menos_la_clave(cliente, cuenta):
    h, datos = cuenta
    yo = cliente.get("/yo", headers=h).json()
    assert yo["nombre"] == "Ana" and yo["carreras"] == [SISTEMAS] and yo["preferencias"]["turnos"] == ["noche"]
    assert "clave" not in yo and "sesiones" not in yo
    assert datos["email"] in en_la_base(yo["id"])
    assert datos["clave"] not in en_la_base(yo["id"])                      # cifrada
    assert h["Authorization"].split(".")[1] not in en_la_base(yo["id"])    # el token tampoco queda


def test_registro_invalido(cliente, cuenta):
    base = {**cuenta[1], "email": "otra@example.com"}
    assert cliente.post("/auth/registro", json={**base, "email": cuenta[1]["email"].upper()}).status_code == 409
    for cambio in ({"clave": "corta"}, {"email": "no-es-email"}, {"nombre": "  "}, {"carreras": []},
                   {"preferencias": {"turnos": ["madrugada"]}}):
        assert cliente.post("/auth/registro", json={**base, **cambio}).status_code == 422, cambio
    assert cliente.post("/auth/registro", json={**base, "carreras": ["nada"]}).status_code == 404


def test_ingresar_y_salir(cliente, cuenta):
    _, datos = cuenta
    mal = cliente.post("/auth/login", json={"email": datos["email"], "clave": "otra-clave"})
    nadie = cliente.post("/auth/login", json={"email": "nadie@example.com", "clave": "otra-clave"})
    assert mal.status_code == nadie.status_code == 401 and mal.json() == nadie.json()   # no revela si el email existe

    r = cliente.post("/auth/login", json={"email": f" {datos['email'].upper()} ", "clave": datos["clave"]})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert cliente.get("/yo", headers=h).status_code == 200
    assert cliente.post("/auth/salir", headers=h).status_code == 204
    assert cliente.get("/yo", headers=h).status_code == 401
    assert cliente.get("/yo", headers=cuenta[0]).status_code == 200                      # la otra sesión sigue


@pytest.mark.parametrize("metodo,ruta", [
    ("get", "/yo"), ("patch", "/yo"), ("delete", "/yo"), ("put", "/yo/clave"), ("put", "/yo/foto"),
    ("put", "/yo/preferencias"), ("put", "/yo/cursadas"), ("put", "/yo/materias"), ("put", "/yo/materias/algebra-lineal"),
    ("delete", "/yo/materias/algebra-lineal"), ("get", "/yo/avance")])
def test_sin_sesion_no_se_accede(cliente, cuenta, metodo, ruta):
    uid = cliente.get("/yo", headers=cuenta[0]).json()["id"]
    for token in (None, "x", f"{uid}.", f"{uid}.inventado", "../../etc.x"):
        h = {"Authorization": f"Bearer {token}"} if token else {}
        assert cliente.request(metodo, ruta, headers=h).status_code == 401
    assert cliente.get("/usuarios").status_code == 401                     # solo quien administra (test_administrar.py)


def test_sesion_vencida(cliente, cuenta):
    uid = cliente.get("/yo", headers=cuenta[0]).json()["id"]
    with db.escribir() as con:
        con.execute(update(t.sesion).where(t.sesion.c.usuario_id == uid).values(vence="2020-01-01T00:00:00+00:00"))
    assert cliente.get("/yo", headers=cuenta[0]).status_code == 401


def test_cambiar_clave_cierra_las_otras_sesiones(cliente, cuenta):
    h, datos = cuenta
    assert cliente.put("/yo/clave", headers=h, json={"actual": "mal", "nueva": "clave-nueva"}).status_code == 422
    r = cliente.put("/yo/clave", headers=h, json={"actual": datos["clave"], "nueva": "clave-nueva"})
    assert cliente.get("/yo", headers=h).status_code == 401
    assert cliente.get("/yo", headers={"Authorization": f"Bearer {r.json()['token']}"}).status_code == 200
    assert cliente.post("/auth/login", json={"email": datos["email"], "clave": datos["clave"]}).status_code == 401


def test_cambiar_datos(cliente, cuenta):
    h, _ = cuenta
    otro = cliente.post("/auth/registro", json={**cuenta[1], "email": f"otro{next(_n)}@example.com"}).json()["usuario"]
    assert cliente.patch("/yo", headers=h, json={"nombre": " Ana Paz "}).json()["nombre"] == "Ana Paz"
    assert cliente.patch("/yo", headers=h, json={"email": otro["email"]}).status_code == 409
    assert cliente.patch("/yo", headers=h, json={"email": cuenta[1]["email"]}).status_code == 200   # el propio
    assert cliente.patch("/yo", headers=h, json={"carreras": []}).status_code == 422
    assert cliente.patch("/yo", headers=h, json={"carreras": ["nada"]}).status_code == 404
    p = cliente.put("/yo/preferencias", headers=h, json={"dias": [1, 2], "max_materias": 4}).json()["preferencias"]
    assert p["dias"] == [1, 2] and p["max_materias"] == 4


def test_foto(cliente, cuenta):
    h, _ = cuenta
    foto = "data:image/jpeg;base64,/9j/4AAQSkZJRg=="
    assert cliente.put("/yo/foto", headers=h, json={"foto": foto}).json()["foto"] == foto
    for mala in ("https://example.com/a.jpg", "data:image/svg+xml;base64,PHN2Zz4=", "data:image/png;base64,abc",
                 "data:image/png;base64," + "A" * 400_000):
        assert cliente.put("/yo/foto", headers=h, json={"foto": mala}).status_code == 422
    assert cliente.put("/yo/foto", headers=h, json={"foto": None}).json()["foto"] is None


def test_cursadas_y_avance(cliente, cuenta):
    h, _ = cuenta

    def informar(materias):
        return cliente.put("/yo/cursadas", headers=h, json={"carrera_id": SISTEMAS, "materias": materias})

    # aprobada con nota: informar cursadas no le pisa el detalle
    cliente.put("/yo/materias/algebra-lineal", headers=h, json={"estado": "aprobada", "nota": 8})
    m = informar(["algebra-lineal", "Programación I"]).json()["materias"]
    assert m["algebra-lineal"]["nota"] == 8 and m["programacion-i"]["estado"] == "regular"
    assert cliente.get("/yo/avance", headers=h).json()[0]["materias_aprobadas"] == 2   # regularizada también cuenta
    assert set(informar(["programacion-i"]).json()["materias"]) == {"programacion-i"}  # reemplaza la lista
    assert informar(["Materia Inventada"]).status_code == 422
    assert cliente.put("/yo/materias/no-existe", headers=h, json={}).status_code == 422
    assert cliente.delete("/yo/materias/programacion-i", headers=h).json()["materias"] == {}
    assert cliente.delete("/yo/materias/programacion-i", headers=h).status_code == 404


def test_borrar_cuenta(cliente, cuenta):
    h, datos = cuenta
    assert cliente.delete("/yo", headers=h).status_code == 204
    assert cliente.get("/yo", headers=h).status_code == 401
    assert cliente.post("/auth/registro", json=datos).status_code == 201    # el email queda libre


def test_recuperar_la_clave(cliente, cuenta, monkeypatch):
    from api import correo, sesion, usuarios
    h, datos = cuenta
    enviados = []
    monkeypatch.setattr(correo, "enviar", lambda destino, asunto, texto: enviados.append((destino, texto)))

    def restablecer(codigo, nueva="clave-nueva"):
        return cliente.post("/auth/restablecer", json={"email": datos["email"], "codigo": codigo, "nueva": nueva})

    assert restablecer("ABCD-2345").status_code == 422                                    # nadie lo pidió
    existe = cliente.post("/auth/olvide", json={"email": datos["email"].upper()})
    nadie = cliente.post("/auth/olvide", json={"email": "nadie@example.com"})
    assert existe.status_code == nadie.status_code == 202 and existe.json() == nadie.json()
    cliente.post("/auth/olvide", json={"email": datos["email"]})
    assert [d for d, _ in enviados] == [datos["email"]]                                   # uno por minuto, y a nadie más
    assert datos["nombre"] not in enviados[0][1]                                          # es texto libre: no viaja
    codigo = next(x.strip() for x in enviados[0][1].splitlines() if x.startswith("    "))

    yo = cliente.get("/yo", headers=h).json()
    assert "recuperar" not in yo and codigo.replace("-", "") not in en_la_base(yo["id"])
    assert restablecer("ABCD-2345").status_code == 422 and restablecer(codigo, "corta").status_code == 422
    r = restablecer(codigo.lower().replace("-", " "))
    assert r.status_code == 200 and "recuperar" not in r.json()["usuario"]
    assert cliente.get("/yo", headers=h).status_code == 401                               # cierra las otras sesiones
    assert cliente.get("/yo", headers={"Authorization": f"Bearer {r.json()['token']}"}).status_code == 200
    assert restablecer(codigo).status_code == 422                                         # sirve una sola vez

    otro = sesion.nuevo_codigo(yo["id"])
    usuarios.modificar(yo["id"], lambda u: u["recuperar"].update(vence="2020-01-01T00:00:00+00:00"))
    assert restablecer(otro).status_code == 422                                           # vencido


def test_no_mas_de_cinco_codigos_por_dia(cliente, cuenta):
    from api import sesion, usuarios
    uid = cliente.get("/yo", headers=cuenta[0]).json()["id"]

    def atrasar(**tiempo):      # como si los pedidos se hubieran hecho antes
        antes = (datetime.now(timezone.utc) - timedelta(**tiempo)).isoformat()
        usuarios.modificar(uid, lambda u: u["recuperar"].update(pedidos=[antes] * len(u["recuperar"]["pedidos"])))

    for _ in range(sesion.CODIGOS_POR_DIA):
        assert sesion.nuevo_codigo(uid) and not sesion.nuevo_codigo(uid)                  # uno por minuto
        atrasar(minutes=2)
    assert not sesion.nuevo_codigo(uid)
    atrasar(hours=25)
    assert sesion.nuevo_codigo(uid)


def test_notas_y_finales(cliente, cuenta):
    h, _ = cuenta

    def notas():
        a = cliente.get("/yo/avance", headers=h).json()[0]
        return a["aprobadas"], a["finales_pendientes"], a["promedio"]

    assert notas() == (0, 0, None)
    cliente.put("/yo/cursadas", headers=h, json={"carrera_id": SISTEMAS, "materias": ["programacion-i"]})
    m = cliente.put("/yo/cursadas", headers=h, json={"carrera_id": SISTEMAS, "estado": "aprobada",
                                                     "materias": ["programacion-i", "algebra-lineal"]}).json()["materias"]
    assert m["programacion-i"]["estado"] == "regular" and m["algebra-lineal"]["estado"] == "aprobada"   # solo las nuevas
    assert cliente.put("/yo/materias/algebra-lineal", headers=h, json={"estado": "aprobada", "nota": 3}).status_code == 422
    cliente.put("/yo/materias/algebra-lineal", headers=h, json={"estado": "aprobada", "nota": 7})
    assert notas() == (1, 1, 7)
    m = cliente.put("/yo/aprobadas", headers=h, json={"carrera_id": SISTEMAS}).json()["materias"]
    assert m["programacion-i"]["estado"] == "aprobada" and m["algebra-lineal"]["nota"] == 7
    cliente.put("/yo/materias/programacion-i", headers=h, json={"estado": "aprobada", "nota": 8})
    assert notas() == (2, 0, 7.5)
    assert cliente.patch("/yo", headers=h, json={"anios_regularidad": 2}).json()["anios_regularidad"] == 2
    assert cliente.patch("/yo", headers=h, json={"anios_regularidad": 0}).json()["anios_regularidad"] == 0


def test_muchas_claves_equivocadas(cliente, cuenta):
    h, datos = cuenta
    ingresar = lambda clave: cliente.post("/auth/login", json={"email": datos["email"], "clave": clave}).status_code  # noqa: E731
    assert [ingresar("mal") for _ in range(9)] == [401] * 9 and ingresar(datos["clave"]) == 200     # al acertar vuelve a cero
    assert [ingresar("mal") for _ in range(10)] == [401] * 10
    assert ingresar(datos["clave"]) == ingresar("mal") == 429
    assert cliente.get("/yo", headers=h).status_code == 200                                         # las sesiones abiertas siguen
    with db.escribir() as con:
        con.execute(update(t.intento).values(desde="2020-01-01T00:00:00+00:00"))
    assert ingresar(datos["clave"]) == 200


def test_pedidos_a_la_vez_no_se_pisan(cliente, cuenta):
    from concurrent.futures import ThreadPoolExecutor
    h, datos = cuenta
    ids = [m["id"] for m in cliente.get(f"/carreras/{SISTEMAS}/materias").json()][:16]
    with ThreadPoolExecutor(8) as hilos:
        r = list(hilos.map(lambda i: cliente.put(f"/yo/materias/{i}", headers=h, json={"estado": "aprobada"}).status_code, ids))
        altas = list(hilos.map(lambda _: cliente.post("/auth/registro", json={**datos, "email": "a.la.vez@example.com"}).status_code, range(6)))
    assert r == [200] * 16 and set(cliente.get("/yo", headers=h).json()["materias"]) == set(ids)
    assert sorted(altas) == [201] + [409] * 5


def test_foto_grande_y_textos_con_simbolos(cliente, cuenta):
    h, _ = cuenta
    foto = "data:image/jpeg;base64," + "A" * 280_000
    assert cliente.put("/yo/foto", headers=h, json={"foto": foto}).status_code == 200
    assert cliente.patch("/yo", headers=h, json={"nombre": "Ñandú 🎓 O'Neil"}).json()["nombre"] == "Ñandú 🎓 O'Neil"
    assert cliente.get("/yo", headers=h).json()["foto"] == foto


def test_el_acento_en_el_email_no_es_la_misma_cuenta(cliente, cuenta):
    _, datos = cuenta
    otro = datos["email"].replace("ana", "aná")
    assert cliente.post("/auth/login", json={"email": otro, "clave": datos["clave"]}).status_code == 401
    assert cliente.post("/auth/login", json={"email": datos["email"].upper(), "clave": datos["clave"]}).status_code == 200


def test_la_web_y_la_api_salen_de_la_misma_direccion(cliente):
    r = cliente.get("/")
    assert r.status_code == 200 and "<!doctype html>" in r.text.lower() and r.headers["X-Frame-Options"] == "DENY"
    assert cliente.get("/js/app.js").status_code == 200 and cliente.get("/docs").status_code == 200
    assert cliente.get("/../src/api/config.py").status_code == cliente.get("/.env").status_code == 404


def test_guardar_varias_materias_juntas(cliente, cuenta):
    h, _ = cuenta

    def guardar(**cambios):
        return cliente.put("/yo/materias", headers=h, json={"carrera_id": SISTEMAS, "cambios": cambios})

    detalle = {"estado": "aprobada", "nota": 8, "anio": 2025, "semestre": 1}
    m = guardar(**{"programacion-i": detalle, "algebra-lineal": {"estado": "regular"}}).json()["materias"]
    assert m["programacion-i"]["nota"] == 8 and m["algebra-lineal"]["estado"] == "regular"
    # solo toca las que se mandan, y null la quita
    m = guardar(**{"algebra-lineal": None}).json()["materias"]
    assert set(m) == {"programacion-i"} and m["programacion-i"]["anio"] == 2025
    # si una está mal, no se guarda ninguna
    assert guardar(**{"programacion-i": None, "no-existe": {}}).status_code == 422
    assert guardar(**{"algebra-lineal": {}, "programacion-i": {"estado": "aprobada", "nota": 2}}).status_code == 422
    assert set(cliente.get("/yo", headers=h).json()["materias"]) == {"programacion-i"}
