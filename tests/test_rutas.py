"""Mis rutas: guardar caminos, armar una propia, ajustarlas a mano y elegir una."""
import json

import pytest

SISTEMAS = "licenciatura-en-sistemas"
RUTAS = f"/yo/rutas/{SISTEMAS}"


@pytest.fixture
def h(cliente, request):
    r = cliente.post("/auth/registro", json={"nombre": "Ana", "email": f"{request.node.name.replace('_', '')}@example.com",
                                             "clave": "clave-de-ana", "carreras": [SISTEMAS]})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def materias(plan):
    return [{"id": m["id"], "anio": s["anio"], "semestre": s["semestre"], "comision": m["clave"]}
            for s in plan["semestres"] for m in s["materias"] if not m["continuacion"]]


def crear(cliente, h, **ruta):
    r = cliente.post(RUTAS, headers=h, json=ruta)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def camino(cliente):
    return cliente.post(f"/carreras/{SISTEMAS}/planificar", json={}).json()["planes"][0]


@pytest.fixture
def ruta(cliente, h, camino):
    """El primer camino, ya guardado."""
    return crear(cliente, h, nombre="Camino crítico", materias=materias(camino))


def cambiar(cliente, h, ruta, **cambios):
    r = cliente.put(f"{RUTAS}/{ruta['id']}", headers=h, json=cambios)
    assert r.status_code == 200, r.text
    return r.json()


def mover(cliente, h, ruta, mid, **cambio):
    actual = next(m for m in ruta["materias"] if m["id"] == mid)
    return cambiar(cliente, h, ruta, materias=[{**actual, **cambio}, *sin(ruta, mid)])


def sin(ruta, mid):
    return [m for m in ruta["materias"] if m["id"] != mid]


def lugar(ruta, mid):
    return next(((m["anio"], m["semestre"]) for m in ruta["materias"] if m["id"] == mid), None)


def test_guardar_y_volver_a_ver(cliente, h, camino, ruta):
    r = cliente.get(f"{RUTAS}/elegida", headers=h).json()
    assert r["id"] == ruta["id"] and r["elegida"] and r["avisos"] == []
    assert sorted(materias(r["planes"][0]), key=str) == sorted(materias(camino), key=str)
    assert cliente.get("/yo", headers=h).json()["rutas"] == {SISTEMAS: ruta["id"]}
    assert cliente.get(f"{RUTAS}/elegida/excel", headers=h).content[:2] == b"PK"


def test_varias_rutas_y_elegir_una(cliente, h, camino, ruta):
    def elegida():
        return cliente.get("/yo", headers=h).json()["rutas"].get(SISTEMAS)

    otra = crear(cliente, h, nombre="Camino crítico", materias=materias(camino), elegir=False)
    assert otra["nombre"] == "Camino crítico (2)" and elegida() == ruta["id"] and len(otra["rutas"]) == 2
    assert cliente.put(f"{RUTAS}/{otra['id']}/elegir", headers=h).json()["elegida"] and elegida() == otra["id"]
    mover(cliente, h, otra, "programacion-i", anio=2028)                    # cambiar una no toca la otra
    assert cliente.get(f"{RUTAS}/{ruta['id']}", headers=h).json()["materias"] == ruta["materias"]
    assert cambiar(cliente, h, ruta, nombre=" Tranqui ")["nombre"] == "Tranqui"
    assert [r["nombre"] for r in cliente.get(RUTAS, headers=h).json()] == ["Tranqui", "Camino crítico (2)"]
    assert cliente.delete(f"{RUTAS}/{otra['id']}", headers=h).status_code == 204 and elegida() == ruta["id"]
    assert cliente.delete(f"{RUTAS}/{ruta['id']}", headers=h).status_code == 204 and elegida() is None
    assert cliente.get(f"{RUTAS}/elegida", headers=h).status_code == 404


def test_armar_una_propia(cliente, h):
    r = crear(cliente, h, preferencias={"inicio_anio": 2027, "inicio_semestre": 1, "max_materias": 4})
    assert r["materias"] == [] and r["planes"][0]["semestres"] == [] and len(r["planes"][0]["sin_ubicar"]) == 37
    assert cliente.get(f"{RUTAS}/{r['id']}/excel", headers=h).content[:2] == b"PK"              # vacía también se exporta
    pasos = 0
    while pasos < 5:                                                         # agrega la primera que ofrece cada semestre
        s = r["proximo"]
        libre = next(p for p in s["pendientes"] if p["disponible"] and p["se_dicta"])
        r = cambiar(cliente, h, r, materias=[{"id": libre["id"], "anio": s["anio"], "semestre": s["semestre"]}, *r["materias"]])
        pasos += 1
        assert r["avisos"] == [] and len(r["materias"]) == pasos              # solo lo que se agregó: nada se suma solo
        assert lugar(r, libre["id"]) == (s["anio"], s["semestre"])
    propias = r["materias"]
    r = cambiar(cliente, h, r, completar=True)
    assert r["planes"][0]["sin_ubicar"] == [] and r["planes"][0]["finaliza"] and r["avisos"] == []
    assert all(m in r["materias"] for m in propias)                           # completar respeta lo elegido


def test_sacar_una_materia(cliente, h, ruta):
    r = cambiar(cliente, h, ruta, materias=sin(ruta, "programacion-iii"))
    fuera = {m["id"] for m in r["planes"][0]["sin_ubicar"]}
    assert "programacion-iii" in fuera and "programacion-ii" not in fuera
    assert any("le falta" in a and "Programación III" in a and "Quedó sin ubicar" in a for a in r["avisos"])
    r = cliente.get(f"{RUTAS}/{ruta['id']}", headers=h).json()
    assert r["avisos"] == [] and {m["id"] for m in r["planes"][0]["sin_ubicar"]} == fuera         # no vuelve sola


def test_probar_un_cambio_sin_guardarlo(cliente, h, ruta):
    def guardada():
        return cliente.get(f"{RUTAS}/{ruta['id']}", headers=h).json()

    antes, menos = guardada(), sin(ruta, "programacion-iii")
    r = cambiar(cliente, h, ruta, materias=menos, guardar=False)
    assert r["avisos"] and "programacion-iii" in {m["id"] for m in r["planes"][0]["sin_ubicar"]}
    assert r["rutas"][0]["sin_ubicar"] == len(r["planes"][0]["sin_ubicar"])      # el resumen acompaña lo que se ve
    assert guardada() == antes
    r = cambiar(cliente, h, ruta, materias=r["materias"])                         # guardar lo que se probó no mueve nada más
    assert r["avisos"] == [] and guardada()["materias"] == r["materias"] != antes["materias"]


def test_postergar_corre_las_que_dependen_y_lo_avisa(cliente, h, ruta):
    antes = lugar(ruta, "programacion-i")
    despues = (antes[0] + 1, antes[1])
    r = mover(cliente, h, ruta, "programacion-i", anio=despues[0], comision=None)
    assert lugar(r, "programacion-i") == despues
    assert lugar(r, "programacion-ii") > despues                    # la correlativa se corrió sola
    assert any(a.startswith("Programación II no va") and "le falta Programación I" in a for a in r["avisos"])
    assert cliente.get(f"{RUTAS}/{ruta['id']}", headers=h).json()["avisos"] == []      # quedó guardada con los cambios


def test_lo_que_no_se_puede_se_explica(cliente, h, ruta):
    inicio = ruta["inicio"]
    r = mover(cliente, h, ruta, "programacion-iii", anio=inicio["anio"], semestre=inicio["semestre"])
    assert lugar(r, "programacion-iii") > (inicio["anio"], inicio["semestre"])
    assert any(a.startswith("Programación III no va") and "le falta Programación II" in a for a in r["avisos"])
    r = mover(cliente, h, r, "taller-de-tesina-de-licenciatura", anio=2035, semestre=2)
    assert any("inscripción abre solo en el 1° semestre" in a for a in r["avisos"])


def test_elegir_comision(cliente, h, ruta):
    oferta = {m["id"]: m["comisiones"] for m in cliente.get(f"/carreras/{SISTEMAS}/oferta").json()["materias"]}
    mid, otra = next((m["id"], c["clave"]) for m in ruta["materias"] for c in oferta.get(m["id"], []) if c["clave"] != m["comision"])
    r = mover(cliente, h, ruta, mid, comision=otra)
    assert next(m["comision"] for m in r["materias"] if m["id"] == mid) == otra
    r = mover(cliente, h, r, mid, comision="COM-99 · Lunes 8 a 10")
    assert any("ya no está la comisión COM-99" in a for a in r["avisos"])


def test_se_pone_al_dia_con_lo_cursado(cliente, h, ruta):
    primero = ruta["planes"][0]["semestres"][0]
    cursadas = [m["id"] for m in primero["materias"]]
    cliente.put("/yo/cursadas", headers=h, json={"carrera_id": SISTEMAS, "materias": cursadas})
    r = cliente.get(f"{RUTAS}/elegida", headers=h).json()
    assert r["avisos"] == [] and r["planes"][0]["semestres"][0]["etiqueta"] != primero["etiqueta"]
    assert not {m["id"] for m in r["materias"]} & set(cursadas)


def test_lo_que_ya_paso_y_no_se_curso_se_reubica(cliente, h, ruta):
    r = mover(cliente, h, ruta, "programacion-i", anio=2020)
    assert lugar(r, "programacion-i")[0] >= ruta["inicio"]["anio"]
    assert any("ese semestre ya pasó" in a for a in r["avisos"])


def test_las_cuentas_de_la_version_anterior_se_conservan(cliente, h, camino):
    """Antes había un archivo JSON por usuario, y al principio un solo plan por carrera."""
    from api import config, datos, sesion, usuarios
    from db import db
    if db.motor().dialect.name != "sqlite":
        pytest.skip("solo se importan en SQLite")
    config.USUARIOS_DIR.mkdir(exist_ok=True)
    comun = {"nombre": "Eva", "clave": sesion.cifrar("clave-de-eva"), "carreras": [SISTEMAS], "preferencias": {},
             "materias": {"programacion-i": {"estado": "aprobada", "nota": 7.5}}, "sesiones": {}}
    plan = {"preferencias": {}, "materias": materias(camino), "guardado_en": "2026-12-23T13:00:00+00:00"}
    for u in ({**comun, "id": "aaaaaaaaaaaa", "email": "eva@example.com", "planes": {SISTEMAS: plan}},
              {**comun, "id": "bbbbbbbbbbbb", "email": "eva2@example.com",
               "rutas": {SISTEMAS: {"elegida": "2", "lista": [{"id": "1", "nombre": "A", **plan}, {"id": "2", "nombre": "B", **plan}]}}},
              {"id": "cccccccccccc", "nombre": "Sin clave", "email": "vieja@example.com"}):
        (config.USUARIOS_DIR / f"{u['id']}.json").write_text(json.dumps(u), encoding="utf-8")
    config.RESENAS_JSON.write_text(json.dumps([{"id": "r1", "usuario_id": "aaaaaaaaaaaa", "aula": "1", "puntaje": 5},
                                               {"id": "r2", "usuario_id": "no-existe", "aula": "1", "puntaje": 4}]), encoding="utf-8")
    assert usuarios.importar_json() == 2 and usuarios.importar_json() == 0            # una sola vez
    assert len(cliente.get("/resenas", params={"aula": "1"}).json()) == 2 and datos.leer_dato("json_importado")

    def ver(email):
        r = cliente.post("/auth/login", json={"email": email, "clave": "clave-de-eva"}).json()
        eva = {"Authorization": f"Bearer {r['token']}"}
        return r["usuario"], cliente.get(f"{RUTAS}/elegida", headers=eva).json(), eva

    yo, r, eva = ver("eva@example.com")
    assert yo["rutas"] == {SISTEMAS: "1"} and "planes" not in yo and yo["materias"]["programacion-i"]["nota"] == 7.5
    assert r["nombre"] == "Mi plan" and r["materias"]
    cliente.delete(f"{RUTAS}/1", headers=eva)
    assert cliente.get(RUTAS, headers=eva).json() == []                       # borrada, no reaparece
    assert ver("eva2@example.com")[1]["nombre"] == "B"


def test_ruta_invalida(cliente, h):
    m = {"id": "programacion-i", "anio": 2027, "semestre": 1}
    assert cliente.post(RUTAS, json={"materias": [m]}).status_code == cliente.get(RUTAS).status_code == 401
    for mala in ({"materias": [{**m, "id": "nada"}]}, {"materias": [{**m, "semestre": 3}]}, {"nombre": "  "}, {"nombre": "x" * 61}):
        assert cliente.post(RUTAS, headers=h, json=mala).status_code == 422, mala
    assert cliente.post("/yo/rutas/nada", headers=h, json={}).status_code == 404
    for metodo in ("get", "delete", "put"):
        assert cliente.request(metodo, f"{RUTAS}/nada", headers=h, json={} if metodo == "put" else None).status_code == 404
    for _ in range(20):
        crear(cliente, h)
    assert cliente.post(RUTAS, headers=h, json={}).status_code == 422                # tope
