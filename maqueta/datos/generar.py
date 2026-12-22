"""
Genera los datos de la maqueta y los Excel de ejemplo.

1. Arma los JSON "fuente" con el formato exacto de los scripts del proyecto:
     fuente/carreras.json             <- extractor-carreras.py (Lic. en Sistemas) + carreras_ungs.py
     fuente/periodo_con_materias.json <- leer-periodo.py sobre las filas reales del PDF S2/2026
2. Calcula, con la API de la rama feature/api-fastapi, las respuestas que va a consumir
   el front (maqueta/datos/api/*.json) y varios escenarios de planificación.
3. Exporta esos escenarios a Excel (ejemplos-excel/*.xlsx) con el formato de la planilla.

Uso (necesita una copia de la rama feature/api-fastapi):
    git worktree add ../rutas-api feature/api-fastapi
    python maqueta/datos/generar.py ../rutas-api
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
FUENTE = AQUI / "fuente"
SALIDA_API = AQUI / "api"
SALIDA_EXCEL = RAIZ / "ejemplos-excel"

ESCENARIOS = [
    {
        "id": "ingresante-todos-los-turnos",
        "archivo": "01 Ingresante Sistemas - todos los turnos.xlsx",
        "titulo": "Ingresante a Sistemas, puede cursar en cualquier turno",
        "carrera": "licenciatura-en-sistemas",
        "aprobadas": [],
        "preferencias": {"max_materias": 4},
    },
    {
        "id": "ingresante-trabaja",
        "archivo": "02 Ingresante Sistemas - trabaja (noche y sabados).xlsx",
        "titulo": "Ingresante a Sistemas que trabaja: noche y sábados, 3 materias",
        "carrera": "licenciatura-en-sistemas",
        "aprobadas": [],
        "preferencias": {"max_materias": 3, "trabaja": True},
    },
    {
        "id": "mitad-de-carrera-manana",
        "archivo": "03 Sistemas mitad de carrera - turno manana.xlsx",
        "titulo": "Sistemas con 2° año aprobado, solo a la mañana: 4° y 5° año se dictan de noche y no se pueden ubicar",
        "carrera": "licenciatura-en-sistemas",
        "aprobadas": ["Programación II", "Lógica y Teoría de Números", "Organización del Computador I", "Álgebra Lineal",
                      "Taller de Lectura y Escritura en las Disciplinas", "Problemas Socioeconómicos Contemporáneos",
                      "Inglés Lectocomprensión I"],
        "preferencias": {"max_materias": 4, "turnos": ["manana"]},
    },
    {
        "id": "ultimo-tramo-trabaja",
        "archivo": "04 Sistemas ultimo tramo - trabaja.xlsx",
        "titulo": "Sistemas, últimas 10 materias, trabaja (noche y sábados)",
        "carrera": "licenciatura-en-sistemas",
        "pendientes": ["Proyecto Profesional II", "Bases de Datos II", "Informática y Sociedad", "Ingeniería de Software II",
                       "Probabilidad y Estadística", "Sistemas Operativos y Redes II", "Práctica Profesional Supervisada",
                       "Taller de Tesina de Licenciatura", "Gestión de Proyectos", "Modelado y Optimización"],
        "preferencias": {"max_materias": 3, "trabaja": True},
    },
    {
        "id": "tecnicatura-tarde-noche",
        "archivo": "05 Tecnicatura en Informatica - tarde y noche.xlsx",
        "titulo": "Tecnicatura en Informática con el 1° año aprobado, tarde y noche",
        "carrera": "tecnicatura-universitaria-en-informatica",
        "aprobadas": ["Introducción a la Programación", "Introducción a la Matemática", "Inglés Lectocomprensión I"],
        "preferencias": {"max_materias": 3, "turnos": ["tarde", "noche"]},
    },
]


def escribir(ruta: Path, datos, compacto: bool = True) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    texto = (json.dumps(datos, ensure_ascii=False, separators=(",", ":"), default=str) if compacto
             else json.dumps(datos, ensure_ascii=False, indent=4, default=str))
    ruta.write_text(texto, encoding="utf-8")


def main(api_dir: Path):
    datos_dir = Path(tempfile.mkdtemp(prefix="maqueta-"))
    os.environ.update(DATA_DIR=str(datos_dir), CARRERAS_FILENAME=str(datos_dir / "carreras.json"),
                      PERIODO_CON_MATERIAS_FILENAME=str(datos_dir / "periodo_con_materias.json"))
    sys.path[:0] = [str(api_dir / "src"), str(api_dir / "tests" / "fixtures"), str(FUENTE)]

    import pandas as pd
    from bs4 import BeautifulSoup

    from api.scraping import cargar_script
    from carreras_ungs import INSTITUTOS, LISTADO, TECNICATURA_INFORMATICA
    from oferta_s2_2026 import filas_pdf
    from pagina_sistemas import html as pagina_sistemas

    # ---------- 1. Fuentes con el formato de los scripts ----------
    ext = cargar_script("extractor-carreras")
    sistemas = {"carrera": "Licenciatura en Sistemas", "url_plan_estudios": "https://www.ungs.edu.ar/carrera/licenciatura-en-sistemas"}
    ext.extraer_detalle(BeautifulSoup(pagina_sistemas(), "html.parser"), sistemas)
    carreras = [sistemas, TECNICATURA_INFORMATICA]
    escribir(datos_dir / "carreras.json", carreras)

    xlsx = datos_dir / "periodo.xlsx"
    pd.DataFrame(filas_pdf()).to_excel(xlsx, index=False)
    lector = cargar_script("leer-periodo")
    lector.PERIODO_EXCEL_FILENAME = str(xlsx)
    lector.PERIODO_CON_MATERIAS_FILENAME = str(datos_dir / "periodo_con_materias.json")
    lector.leer_periodo()
    escribir(datos_dir / "periodo_meta.json", {
        "anio": 2026, "semestre": 2,
        "url_pdf": "https://www.ungs.edu.ar/wp-content/uploads/2026/07/Oferta-Academica-2-2026-v03.pdf"})

    for nombre in ("carreras.json", "periodo_con_materias.json", "periodo_meta.json"):
        (FUENTE / nombre).write_text((datos_dir / nombre).read_text(encoding="utf-8"), encoding="utf-8")

    # ---------- 2. Respuestas de la API ----------
    from fastapi.testclient import TestClient

    from api.excel import exportar
    from api.main import app
    cli = TestClient(app)

    def get(url, **kw):
        r = cli.get(url, **kw)
        r.raise_for_status()
        return r.json()

    con_plan = {c["id"]: c for c in get("/carreras")}
    listado = [{"id": slug, "nombre": nombre, "tipo": tipo, "instituto": inst, "instituto_nombre": INSTITUTOS[inst],
                "modalidad": mod, "duracion": dur, "url": f"https://www.ungs.edu.ar/carrera/{slug}",
                "plan_cargado": slug in con_plan,
                "cantidad_materias": con_plan.get(slug, {}).get("cantidad_materias")}
               for tipo, nombre, inst, mod, dur, slug in LISTADO]
    escribir(SALIDA_API / "carreras.json", listado)
    escribir(SALIDA_API / "estado.json", get("/estado"))

    for cid in con_plan:
        escribir(SALIDA_API / cid / "detalle.json", get(f"/carreras/{cid}"))
        escribir(SALIDA_API / cid / "correlativas.json", get(f"/carreras/{cid}/correlativas"))
        escribir(SALIDA_API / cid / "oferta.json", get(f"/carreras/{cid}/oferta"))

    indice = []
    SALIDA_EXCEL.mkdir(exist_ok=True)
    for esc in ESCENARIOS:
        materias = get(f"/carreras/{esc['carrera']}/materias")
        if "pendientes" in esc:
            aprobadas = [m["id"] for m in materias if m["nombre"] not in esc["pendientes"]]
        else:
            # como en la web: aprobar una materia implica sus correlativas
            por_nombre = {m["nombre"]: m for m in materias}
            por_id = {m["id"]: m for m in materias}
            aprobadas, pila = set(), [por_nombre[n]["id"] for n in esc["aprobadas"]]
            while pila:
                mid = pila.pop()
                if mid not in aprobadas:
                    aprobadas.add(mid)
                    pila += [c["id"] for c in por_id[mid]["correlativas"]]
            aprobadas = sorted(aprobadas)
        pedido = {"aprobadas": aprobadas, "preferencias": esc["preferencias"]}
        r = cli.post(f"/carreras/{esc['carrera']}/planificar", json=pedido)
        r.raise_for_status()
        resultado = r.json()
        escribir(SALIDA_API / "escenarios" / f"{esc['id']}.json", {**resultado, "pedido": pedido, "titulo": esc["titulo"]})
        (SALIDA_EXCEL / esc["archivo"]).write_bytes(exportar(resultado))
        p = resultado["planes"][0]
        indice.append({"id": esc["id"], "titulo": esc["titulo"], "carrera": esc["carrera"], "excel": esc["archivo"],
                       "avance": resultado["avance"]["porcentaje_materias"], "semestres": p["cantidad_semestres"],
                       "finaliza": p["finaliza"], "sin_ubicar": [m["nombre"] for m in p["sin_ubicar"]]})
        print(f"✔ {esc['archivo']}: {p['cantidad_semestres']} semestres, termina {p['finaliza']}")
    escribir(SALIDA_API / "escenarios" / "indice.json", indice)

    # ---------- 4. Todo junto en un .js para abrir la maqueta sin servidor ----------
    paquete = {}
    for archivo in sorted(SALIDA_API.rglob("*.json")):
        clave = archivo.relative_to(SALIDA_API).with_suffix("").as_posix()   # ej. "licenciatura-en-sistemas/detalle"
        paquete[clave] = json.loads(archivo.read_text(encoding="utf-8"))
    (AQUI / "datos.js").write_text(
        "// Generado por maqueta/datos/generar.py: respuestas de la API con datos reales de la UNGS.\n"
        "window.DATOS = " + json.dumps(paquete, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"✔ datos.js ({(AQUI / 'datos.js').stat().st_size // 1024} KB)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]).resolve())
