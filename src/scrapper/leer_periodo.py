import json
import os
import re
import sys

import pandas as pd
from dotenv import load_dotenv

load_dotenv()

# Excel generado por extractor_periodo.py y JSON de salida.
PERIODO_EXCEL_FILENAME = os.getenv("PERIODO_EXCEL_FILENAME") or "data/periodo.xlsx"
PERIODO_CON_MATERIAS_FILENAME = os.getenv("PERIODO_CON_MATERIAS_FILENAME") or "data/periodo_con_materias.json"

NO_ASIGNADO = "NO ASIGNADO"

# Filas que se repiten en cada página del PDF y no son datos
ENCABEZADOS = ["Sede Campus:", "Códig", "Oferta Académica", "Materias Semestrales", "Materias Anuales"]


def valor(celda):
    """Celda vacía -> "" (y sin espacios ni saltos de línea de más)."""
    if celda is None or (isinstance(celda, float) and pd.isna(celda)) or celda is pd.NA:
        return ""
    return re.sub(r"\s+", " ", str(celda)).strip()


def obtener_comision(comision_con_codigo):
    """'A0075-COM-01' -> 'COM-01'. Si no tiene ese formato, devuelve el texto tal cual."""
    texto = valor(comision_con_codigo)
    match = re.search(r"COM-\d+", texto)
    return match.group() if match else texto


def extraer_codigo_y_actividad(nombre_actividad):
    """
    Separa el código del nombre de la actividad.
    Ej: 'ADMINISTRACIÓN ... (A0075)' -> ('A0075', 'ADMINISTRACIÓN ...')
    """
    texto = valor(nombre_actividad)
    if not texto:
        return "", ""
    match = re.search(r"\(([^)]+)\)$", texto)
    if match:
        return match.group(1).strip(), re.sub(r"\s*\([^)]+\)$", "", texto).strip()
    return "", texto


def separar_docentes(celdas):
    """Docentes de todas las filas, sin repetir y en orden de aparición."""
    docentes = []
    for celda in celdas:
        docentes.extend(d.strip() for d in valor(celda).split(",") if d.strip())
    return list(dict.fromkeys(docentes))


def limpiar(df):
    """Pasa todo a texto, deja vacías como NA y quita los encabezados repetidos."""
    df = df.map(valor).replace("", pd.NA)
    patron = "|".join(re.escape(p) for p in ENCABEZADOS)
    es_encabezado = df.astype(str).apply(lambda fila: fila.str.contains(patron, case=False, na=False)).any(axis=1)
    return df[~es_encabezado]


def extraer_periodo_definido(df):
    """
    Período con aulas asignadas (13 columnas):
    0 código | 1 actividad | 2 comisión | 3 inicio | 4 fin | 5 día | 6 horario | 7 docentes |
    8 aula | 9 edificación | 10 compartido con | 11 tipo de clase | 12 instancia

    Estructura del JSON:
    {
        codigo_actividad, actividad, inicio_dictado, fin_dictado, instancia,
        comisiones: [
            {
                comision, docentes: [],
                dias: [{dia, horario, tipo_clase, aula, edificacion, compartido_con,
                        inicio_dictado, fin_dictado}]
            }
        ]
    }
    """
    df = limpiar(df).reindex(columns=range(13))
    # Solo filas con día u horario (descarta títulos y encabezados "Actividad" / "Día")
    df = df[df[5].notna() | df[6].notna()]
    df = df[~df[5].astype(str).str.fullmatch(r"(?i)d[ií]a", na=False)]
    # Celdas combinadas en el PDF: vienen vacías en las filas siguientes
    df[[0, 1, 2, 3, 4, 12]] = df[[0, 1, 2, 3, 4, 12]].ffill()

    resultado = []
    for (codigo, actividad), df_materia in df.groupby([0, 1], sort=False):
        materia_json = {
            "codigo_actividad": valor(codigo),
            "actividad": re.sub(r"\s*\(.*?\)\s*", " ", valor(actividad)).strip(),
            "inicio_dictado": valor(df_materia[3].iloc[0]),
            "fin_dictado": valor(df_materia[4].iloc[0]),
            "instancia": valor(df_materia[12].iloc[0]),  # la col. 11 es el tipo de clase
            "comisiones": [],
        }
        for comision, df_comision in df_materia.groupby(2, sort=False):
            materia_json["comisiones"].append({
                "comision": obtener_comision(comision),
                "docentes": separar_docentes(df_comision[7].dropna()),
                "dias": [
                    {
                        "dia": valor(fila[5]),
                        "horario": valor(fila[6]),
                        "tipo_clase": valor(fila[11]),
                        "aula": valor(fila[8]),
                        "edificacion": valor(fila[9]),
                        "compartido_con": valor(fila[10]),
                        "inicio_dictado": valor(fila[3]),
                        "fin_dictado": valor(fila[4]),
                    }
                    for _, fila in df_comision.iterrows()
                ],
            })
        resultado.append(materia_json)
    return resultado


def extraer_periodo_no_definido(df):
    """
    Período sin aulas asignadas (5 columnas, principio y mitad de año):
    0 "ACTIVIDAD (CÓDIGO)" | 1 comisión | 2 día | 3 horario | 4 modalidad

    Misma estructura que el definido, con aulas y docentes vacíos.
    Antes se agregaba la comisión una vez por cada día (quedaban repetidas):
    ahora es actividad -> comisiones -> días.
    """
    df = limpiar(df).reindex(columns=range(5))
    df = df[df[2].notna() | df[3].notna()]
    df = df[~df[2].astype(str).str.fullmatch(r"(?i)d[ií]a", na=False)]
    # Propago Actividad, Comisión y Modalidad a las filas que vienen vacías
    df[[0, 1, 4]] = df[[0, 1, 4]].ffill()

    resultado = []
    for nombre_actividad, df_materia in df.groupby(0, sort=False):
        codigo, actividad = extraer_codigo_y_actividad(nombre_actividad)
        materia_json = {
            "codigo_actividad": codigo,
            "actividad": actividad,
            "inicio_dictado": NO_ASIGNADO,
            "fin_dictado": NO_ASIGNADO,
            "instancia": "",
            "modalidad": valor(df_materia[4].iloc[0]),
            "comisiones": [],
        }
        for comision, df_comision in df_materia.groupby(1, sort=False):
            materia_json["comisiones"].append({
                "comision": obtener_comision(comision),
                "docentes": [],
                "dias": [
                    {
                        "dia": valor(fila[2]),
                        "horario": valor(fila[3]),
                        "tipo_clase": valor(fila[4]),
                        "aula": NO_ASIGNADO,
                        "edificacion": NO_ASIGNADO,
                        "compartido_con": "",
                    }
                    for _, fila in df_comision.iterrows()
                ],
            })
        resultado.append(materia_json)
    return resultado


def es_periodo_definido(df):
    """El definido tiene 13 columnas con datos; el no definido, 5 o menos."""
    columnas_con_datos = [c for c in df.columns if df[c].map(valor).ne("").any()]
    return len(columnas_con_datos) > 5


def leer_periodo_desde_dataframe(df):
    """Devuelve (materias, definido)."""
    if es_periodo_definido(df):
        return extraer_periodo_definido(df), True
    return extraer_periodo_no_definido(df), False


def leer_periodo_desde_filas(filas):
    """Para usar directamente con las filas del PDF (extractor_periodo.pdf_a_filas)."""
    df = pd.DataFrame([f for f in filas if f])
    if df.empty:
        return [], False
    return leer_periodo_desde_dataframe(df)


def guardar_json(resultado):
    carpeta = os.path.dirname(PERIODO_CON_MATERIAS_FILENAME)
    if carpeta:
        os.makedirs(carpeta, exist_ok=True)
    with open(PERIODO_CON_MATERIAS_FILENAME, "w", encoding="utf-8") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=4)
    print(f"JSON generado correctamente en {PERIODO_CON_MATERIAS_FILENAME}")


def leer_periodo():
    if not os.path.exists(PERIODO_EXCEL_FILENAME):
        sys.exit(f"❌ No existe {PERIODO_EXCEL_FILENAME}. Ejecutá antes extractor_periodo.py")

    # La primera fila del Excel son los números de columna (0..12) que escribe
    # extractor_periodo.py; los títulos y encabezados del PDF se descartan al limpiar.
    df = pd.read_excel(PERIODO_EXCEL_FILENAME)
    materias, definido = leer_periodo_desde_dataframe(df)
    print(f"Leyendo periodo {'definido' if definido else 'no definido'}: {len(materias)} actividades")
    guardar_json(materias)


if __name__ == "__main__":
    leer_periodo()
