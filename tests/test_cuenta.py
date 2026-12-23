"""Registro, sesión y datos del estudiante."""
import json
from itertools import count

import pytest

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


def test_registro_guarda_todo_menos_la_clave(cliente, cuenta, datos_dir):
    h, datos = cuenta
    yo = cliente.get("/yo", headers=h).json()
    assert yo["nombre"] == "Ana" and yo["carreras"] == [SISTEMAS] and yo["preferencias"]["turnos"] == ["noche"]
    assert "clave" not in yo and "sesiones" not in yo
    archivo = (datos_dir / "usuarios" / f"{yo['id']}.json").read_text(encoding="utf-8")
    assert datos["clave"] not in archivo                                   # cifrada
    assert h["Authorization"].split(".")[1] not in archivo                 # el token tampoco queda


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
    ("put", "/yo/preferencias"), ("put", "/yo/cursadas"), ("put", "/yo/materias/algebra-lineal"),
    ("delete", "/yo/materias/algebra-lineal"), ("get", "/yo/avance")])
def test_sin_sesion_no_se_accede(cliente, cuenta, metodo, ruta):
    uid = cliente.get("/yo", headers=cuenta[0]).json()["id"]
    for token in (None, "x", f"{uid}.", f"{uid}.inventado", "../../etc.x"):
        h = {"Authorization": f"Bearer {token}"} if token else {}
        assert cliente.request(metodo, ruta, headers=h).status_code == 401
    assert cliente.get("/usuarios").status_code == 404                     # ya no se listan los usuarios


def test_sesion_vencida(cliente, cuenta, datos_dir):
    archivo = datos_dir / "usuarios" / f"{cliente.get('/yo', headers=cuenta[0]).json()['id']}.json"
    u = json.loads(archivo.read_text(encoding="utf-8"))
    u["sesiones"] = {k: "2020-01-01T00:00:00+00:00" for k in u["sesiones"]}
    archivo.write_text(json.dumps(u), encoding="utf-8")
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


def test_recuperar_la_clave(cliente, cuenta, datos_dir, monkeypatch):
    from api import correo, sesion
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
    codigo = next(x.strip() for x in enviados[0][1].splitlines() if x.startswith("    "))

    yo = cliente.get("/yo", headers=h).json()
    archivo = datos_dir / "usuarios" / f"{yo['id']}.json"
    assert "recuperar" not in yo and codigo.replace("-", "") not in archivo.read_text(encoding="utf-8")
    assert restablecer("ABCD-2345").status_code == 422 and restablecer(codigo, "corta").status_code == 422
    r = restablecer(codigo.lower().replace("-", " "))
    assert r.status_code == 200 and "recuperar" not in r.json()["usuario"]
    assert cliente.get("/yo", headers=h).status_code == 401                               # cierra las otras sesiones
    assert cliente.get("/yo", headers={"Authorization": f"Bearer {r.json()['token']}"}).status_code == 200
    assert restablecer(codigo).status_code == 422                                         # sirve una sola vez

    otro = sesion.nuevo_codigo(yo["id"])
    u = json.loads(archivo.read_text(encoding="utf-8"))
    u["recuperar"]["vence"] = "2020-01-01T00:00:00+00:00"
    archivo.write_text(json.dumps(u), encoding="utf-8")
    assert restablecer(otro).status_code == 422                                           # vencido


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
