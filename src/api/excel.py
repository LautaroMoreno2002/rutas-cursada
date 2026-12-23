"""
Exporta un plan de cursada a Excel con el mismo formato que
RUTAS_SEMESTRE_2_O_MAS_MATERIAS.xlsx:

  Por cada semestre un bloque:
    fila 1  "2° SEMESTRE 2026" (A:G combinadas)
    fila 2  Hora | Lunes | Martes | Miércoles | Jueves | Viernes | Sábado
            ... | Cursar | Disp | Materias | Dias | Horarios | HS | Correlativas
    filas   07:00 ... 23:00, 0:00 con la grilla semanal coloreada por materia
  y a la derecha la tabla de materias pendientes del semestre.
"""
from __future__ import annotations

from datetime import datetime, time
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

FUENTE = "Calibri"
FINO = Side(style="thin")
BORDE = Border(left=FINO, right=FINO, top=FINO, bottom=FINO)
BORDE_LATERAL = Border(left=FINO, right=FINO)
CENTRO = Alignment(horizontal="center", vertical="center", wrap_text=True)

# Paleta de materias (mismos tonos que el Excel original + complementarios)
COLORES = [
    ("FFFF0000", "FFFFFFFF"),  # rojo
    ("FF4A86E8", "FFF3F3F3"),  # azul
    ("FFFF9900", "FF000000"),  # naranja
    ("FF00FF00", "FF000000"),  # verde
    ("FF00FFFF", "FF000000"),  # cian
    ("FF9900FF", "FFFFFFFF"),  # violeta
    ("FFFFFF00", "FF000000"),  # amarillo
    ("FFE06666", "FFFFFFFF"),
    ("FF6AA84F", "FFFFFFFF"),
    ("FF8E7CC3", "FFFFFFFF"),
]
FILL_GRILLA = PatternFill("solid", fgColor="FFDBE5F1")
FILL_HORA_HDR = PatternFill("solid", fgColor="FF953734")
FILL_DIA_HDR = PatternFill("solid", fgColor="FF4F81BD")
FILL_TABLA_HDR = PatternFill("solid", fgColor="FFFF0000")
FILL_NO_DISP = PatternFill("solid", fgColor="FF9900FF")
FILL_DISP = PatternFill("solid", fgColor="FFD9EAD3")

ANCHOS = {"A": 13.29, "B": 25, "C": 23.14, "D": 25.29, "E": 23.43, "F": 21, "G": 24.71, "H": 11.43,
          "I": 7.43, "J": 5.5, "K": 34.14, "L": 18, "M": 18.43, "N": 5.14, "O": 52}
DIAS = ["Lunes ", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
HORAS = list(range(7, 24))  # 7:00 ... 23:00 y luego 0:00
COLUMNAS_TABLA = ["Cursar", "Disp", "Materias", "Dias", "Horarios", "HS", "Correlativas"]


def _f(size=13, bold=True, color=None):
    return Font(name=FUENTE, size=size, bold=bold, color=color)


def _bloque(ws, fila: int, semestre: dict) -> int:
    """Escribe un bloque de semestre a partir de `fila`. Devuelve la próxima fila libre."""
    # --- título
    ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=7)
    c = ws.cell(fila, 1, semestre["etiqueta"])
    c.font, c.alignment = _f(18), CENTRO
    c.fill = PatternFill("solid", fgColor="FFFFFFFF")
    if semestre.get("fuente_oferta") != "real":
        nota = {"estimada": "Horarios estimados con la última oferta publicada de este semestre",
                "sin_datos": "Sin oferta publicada: horarios a confirmar"}.get(semestre.get("fuente_oferta"), "")
        n = ws.cell(fila, 9, nota)
        n.font = Font(name=FUENTE, size=10, italic=True, color="FF7F7F7F")

    # --- encabezados
    h = fila + 1
    c = ws.cell(h, 1, "Hora")
    c.font, c.fill, c.alignment = _f(18, False, "FFFFFFFF"), FILL_HORA_HDR, CENTRO
    for j, d in enumerate(DIAS, start=2):
        c = ws.cell(h, j, d)
        c.font, c.fill, c.alignment = _f(18), FILL_DIA_HDR, CENTRO
    for j, t in enumerate(COLUMNAS_TABLA, start=9):
        c = ws.cell(h, j, t)
        c.font, c.fill, c.alignment, c.border = _f(13, True, "FFFFFFFF"), FILL_TABLA_HDR, CENTRO, BORDE

    # --- grilla vacía
    primera = h + 1
    for i, hora in enumerate(HORAS + [0]):
        r = primera + i
        c = ws.cell(r, 1, time(hora, 0) if hora else datetime(1900, 1, 1))
        c.number_format, c.font, c.alignment = "h:mm", _f(14, False), CENTRO
        for col in range(2, 8):
            g = ws.cell(r, col)
            g.fill, g.border, g.alignment = FILL_GRILLA, BORDE_LATERAL, CENTRO

    # --- materias del semestre en la grilla
    colores = {}
    for k, m in enumerate(semestre["materias"]):
        colores[m["id"]] = COLORES[k % len(COLORES)]
        bg, fg = colores[m["id"]]
        for hr in m["clases"]:
            if not hr.get("dia") or hr["dia"] > 6 or not hr.get("inicio"):
                continue
            ini_h = int(hr["inicio"][:2])
            fin_h, fin_m = int(hr["fin"][:2]), int(hr["fin"][3:])
            fin_slot = fin_h + (1 if fin_m else 0)
            for hora in range(ini_h, fin_slot):
                if hora not in HORAS:
                    continue
                cel = ws.cell(primera + HORAS.index(hora), hr["dia"] + 1)
                texto = m["nombre"] + (f" ({hr['aula']})" if hr.get("aula") and hora == ini_h else "")
                cel.value = texto
                cel.fill = PatternFill("solid", fgColor=bg)
                cel.font, cel.border, cel.alignment = _f(13, True, fg), BORDE, CENTRO

    # --- tabla de pendientes
    r = primera
    for p in semestre["pendientes"]:
        valores = [
            p["cursar"], "SI" if p["disponible"] else "NO", p["nombre"], p["dias"], p["horarios"],
            p["carga_semanal"], "" if p["disponible"] else " - ".join(p["correlativas_faltantes"]),
        ]
        if p["id"] in colores:
            bg, fg = colores[p["id"]]
        elif not p["disponible"]:
            bg, fg = "FF9900FF", "FFFFFFFF"
        else:
            bg, fg = "FFD9EAD3", "FF000000"
        for j, v in enumerate(valores, start=9):
            c = ws.cell(r, j, v)
            c.fill = PatternFill("solid", fgColor=bg)
            c.font, c.border = _f(13, True, fg), BORDE
            c.alignment = Alignment(horizontal="center" if j in (9, 10, 14) else "left",
                                    vertical="center", wrap_text=j == 15)
        r += 1

    # materias sin horario (virtuales asincrónicas o a confirmar)
    sin_grilla = [m for m in semestre["materias"] if not any(h.get("inicio") for h in m["clases"])]
    if sin_grilla:
        c = ws.cell(primera + len(HORAS) + 1, 2, "Sin franja horaria: " + ", ".join(m["nombre"] for m in sin_grilla))
        c.font = Font(name=FUENTE, size=11, italic=True)

    alto = max(len(HORAS) + 1, len(semestre["pendientes"]))
    return primera + alto + 2  # una fila en blanco entre bloques


def _hoja_camino(wb: Workbook, titulo: str, plan: dict, primera: bool):
    ws = wb.active if primera else wb.create_sheet()
    ws.title = titulo[:31]
    for col, ancho in ANCHOS.items():
        ws.column_dimensions[col].width = ancho
    fila = 1
    for s in plan["semestres"]:
        fila = _bloque(ws, fila, s)
    if plan.get("sin_ubicar"):
        c = ws.cell(fila, 1, "No se pudieron ubicar: " + ", ".join(m["nombre"] for m in plan["sin_ubicar"]))
        c.font = _f(12, True, "FFFF0000")
    ws.sheet_view.zoomScale = 70
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def _hoja_resumen(wb: Workbook, resultado: dict, indices: list[int]):
    ws = wb.create_sheet("Resumen")
    av = resultado["avance"]
    ws["A1"] = resultado["carrera"].get("nombre", "")
    ws["A1"].font = _f(16)
    ws["A2"] = (f"Avance: {av['materias_aprobadas']}/{av['materias_totales']} materias "
                f"({av['porcentaje_materias']}%) · {av['horas_aprobadas']}/{av['horas_totales']} hs "
                f"({av['porcentaje_horas']}%)")
    fila = 4
    for i in indices:
        plan = resultado["planes"][i]
        ws.cell(fila, 1, f"Camino {i + 1}: {plan['descripcion']}").font = _f(13)
        ws.cell(fila, 6, f"{plan['cantidad_semestres']} semestres · finaliza {plan.get('finaliza') or '-'}")
        fila += 1
        for j, t in enumerate(["Semestre", "Materia", "Comisión", "Días", "Horarios", "HS"], start=1):
            c = ws.cell(fila, j, t)
            c.font, c.fill, c.border = _f(11, True, "FFFFFFFF"), FILL_DIA_HDR, BORDE
        fila += 1
        for s in plan["semestres"]:
            for m in s["materias"]:
                vals = [s["etiqueta"], m["nombre"] + (" (anual, 2° parte)" if m["continuacion"] else ""),
                        m["comision"], m["dias"], m["horarios_texto"], m["carga_semanal"]]
                for j, v in enumerate(vals, start=1):
                    ws.cell(fila, j, v).border = BORDE
                fila += 1
        fila += 1
    for col, w in zip("ABCDEF", (22, 45, 14, 24, 24, 6)):
        ws.column_dimensions[col].width = w


def exportar(resultado: dict, indices: list[int] | None = None) -> bytes:
    """`resultado` es lo que devuelve planificador.planificar(). Devuelve el .xlsx en bytes."""
    indices = indices if indices is not None else list(range(len(resultado["planes"])))
    wb = Workbook()
    for n, i in enumerate(indices):
        titulo = "Camino Materias" if n == 0 else f"Camino Materias ({i + 1})"
        _hoja_camino(wb, titulo, resultado["planes"][i], primera=n == 0)
    _hoja_resumen(wb, resultado, indices)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


__all__ = ["exportar", "get_column_letter"]
