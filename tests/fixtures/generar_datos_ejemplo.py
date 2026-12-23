"""
Genera datos de ejemplo pasando la página y el PDF de prueba por LOS SCRIPTS
DEL PROYECTO (src/scrapper), sin conectarse a internet:

  * carreras.json             <- extractor-carreras.py: extraer_detalle()
  * periodo.xlsx              <- mismas filas que vuelca convertir_pdf_a_xlsx()
  * periodo_con_materias.json <- leer-periodo.py: leer_periodo()
  * periodo_meta.json         <- 2° semestre 2026

Uso (desde la raíz del repo):
    python tests/fixtures/generar_datos_ejemplo.py              # escribe en src/data
    python tests/fixtures/generar_datos_ejemplo.py /otra/carpeta
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SRC = AQUI.parents[1] / "src"
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(AQUI))

from api.scraping import cargar_script  # noqa: E402
from pagina_sistemas import filas_oferta, html  # noqa: E402


def generar(destino: Path) -> dict[str, Path]:
    import pandas as pd
    from bs4 import BeautifulSoup

    destino.mkdir(parents=True, exist_ok=True)

    # --- Carreras, con extractor-carreras.py
    ext = cargar_script("extractor-carreras")
    carrera = {"carrera": "Licenciatura en Sistemas",
               "url_plan_estudios": "https://www.ungs.edu.ar/carrera/licenciatura-en-sistemas"}
    ext.extraer_detalle(BeautifulSoup(html(), "html.parser"), carrera)
    carreras = destino / "carreras.json"
    carreras.write_text(json.dumps([carrera], indent=4, ensure_ascii=False), encoding="utf-8")

    # --- Oferta: Excel crudo como el de convertir_pdf_a_xlsx() y lectura con leer-periodo.py
    xlsx = destino / "periodo.xlsx"
    pd.DataFrame(filas_oferta()).to_excel(xlsx, index=False)
    lector = cargar_script("leer-periodo")
    lector.PERIODO_EXCEL_FILENAME = str(xlsx)
    lector.PERIODO_CON_MATERIAS_FILENAME = str(destino / "periodo_con_materias.json")
    lector.leer_periodo()

    meta = destino / "periodo_meta.json"
    meta.write_text(json.dumps({"anio": 2026, "semestre": 2, "url_pdf": "datos de ejemplo"}, indent=2),
                    encoding="utf-8")
    return {"carreras": carreras, "periodo": destino / "periodo_con_materias.json", "meta": meta}


if __name__ == "__main__":
    salida = Path(sys.argv[1]) if len(sys.argv) > 1 else SRC / "data"
    for nombre, ruta in generar(salida).items():
        print(f"✔ {nombre}: {ruta}")
