"""
Oferta académica real del 2° semestre 2026 para las materias de la Lic. en Sistemas
y la Tecnicatura en Informática.

Fuente: https://www.ungs.edu.ar/wp-content/uploads/2026/07/Oferta-Academica-2-2026-v03.pdf
(relevado el 22/12/2026). Los datos se leyeron del PDF de forma automática; antes de
usarlos para algo definitivo conviene contrastarlos con el PDF.

Notas sobre lo que trae el PDF:
  * Varias materias combinan clases presenciales con una parte virtual asincrónica
    ("Bimodal"). Acá solo figuran los encuentros con día y horario.
  * Las comisiones "A distancia" no tienen día ni horario.
  * El Taller de Tesina de Licenciatura NO se dicta en el 2° semestre.
  * El Laboratorio Interdisciplinario se ofrece en variantes por tema, cada una con
    su propio código (A0425, A0424, ...).

Formato: {código: (nombre, {comisión: [(día, inicio, fin, tipo), ...]})}
"""

B, P, D = "Bimodal", "Presencial", "A distancia"


def _c(*clases, tipo=P):
    return [(d, i, f, tipo) for d, i, f in clases]


def _una(dia, ini, fin, tipo=P):
    return [(dia, ini, fin, tipo)]


OFERTA = {
    # ---------------- Talleres iniciales ----------------
    "A0618": ("TALLER INICIAL COMÚN: TALLER DE LECTURA Y ESCRITURA", {f"COM-{i:02d}": _una(d, a, b) for i, (d, a, b) in enumerate([
        ("Lunes", "08:00", "09:59"), ("Lunes", "10:00", "11:59"), ("Lunes", "08:00", "09:59"), ("Lunes", "10:00", "11:59"),
        ("Martes", "08:00", "09:59"), ("Martes", "10:00", "11:59"), ("Martes", "08:00", "09:59"), ("Martes", "10:00", "11:59"),
        ("Miércoles", "08:00", "09:59"), ("Miércoles", "10:00", "11:59"), ("Jueves", "08:00", "09:59"), ("Jueves", "10:00", "11:59"),
        ("Jueves", "08:00", "09:59"), ("Jueves", "10:00", "11:59"), ("Viernes", "08:00", "09:59"), ("Viernes", "10:00", "11:59"),
        ("Sábado", "09:00", "10:59"), ("Sábado", "11:00", "12:59"), ("Lunes", "13:00", "14:59"), ("Lunes", "15:00", "16:59"),
        ("Martes", "13:00", "14:59"), ("Martes", "15:00", "16:59"), ("Miércoles", "13:00", "14:59"), ("Miércoles", "15:00", "16:59"),
        ("Miércoles", "13:00", "14:59"), ("Miércoles", "15:00", "16:59"), ("Jueves", "13:00", "14:59"), ("Jueves", "15:00", "16:59"),
        ("Viernes", "13:00", "14:59"), ("Viernes", "15:00", "16:59"), ("Lunes", "18:00", "19:59"), ("Lunes", "20:00", "21:59"),
        ("Miércoles", "18:00", "21:59"), ("Miércoles", "20:00", "21:59"), ("Jueves", "18:00", "19:59"), ("Jueves", "20:00", "21:59"),
        ("Viernes", "18:00", "19:59"), ("Viernes", "20:00", "21:59")], 1)}),
    "A0619": ("TALLER INICIAL ORIENTADO: CIENCIAS EXACTAS", {f"COM-{i:02d}": _una(d, a, b) for i, (d, a, b) in enumerate([
        ("Lunes", "08:00", "09:59"), ("Lunes", "10:00", "11:59"), ("Miércoles", "08:00", "09:59"), ("Miércoles", "10:00", "11:59"),
        ("Miércoles", "08:00", "09:59"), ("Miércoles", "10:00", "11:59"), ("Jueves", "08:00", "09:59"), ("Jueves", "10:00", "11:59"),
        ("Sábado", "09:00", "10:59"), ("Sábado", "11:00", "12:59"), ("Sábado", "09:00", "10:59"), ("Sábado", "11:00", "12:59"),
        ("Martes", "13:00", "14:59"), ("Martes", "15:00", "16:59"), ("Jueves", "13:00", "14:59"), ("Jueves", "15:00", "16:59"),
        ("Viernes", "13:00", "14:59"), ("Viernes", "15:00", "16:59"), ("Miércoles", "18:00", "19:59"), ("Miércoles", "20:00", "21:59"),
        ("Jueves", "18:00", "19:59"), ("Jueves", "20:00", "21:59"), ("Viernes", "18:00", "19:59"), ("Viernes", "20:00", "21:59"),
        ("Lunes", "10:00", "11:59"), ("Viernes", "10:00", "11:59"), ("Miércoles", "18:00", "19:59")], 1)}),
    "A0620": ("TALLER INICIAL OBLIGATORIO DEL ÁREA DE MATEMÁTICA", {f"COM-{i:02d}": _una(d, a, b) for i, (d, a, b) in enumerate([
        ("Martes", "08:00", "09:59"), ("Martes", "10:00", "11:59"), ("Martes", "08:00", "09:59"), ("Martes", "10:00", "11:59"),
        ("Jueves", "08:00", "09:59"), ("Jueves", "10:00", "11:59"), ("Viernes", "08:00", "09:59"), ("Viernes", "10:00", "11:59"),
        ("Martes", "13:00", "14:59"), ("Martes", "15:00", "16:59"), ("Miércoles", "13:00", "14:59"), ("Miércoles", "15:00", "16:59"),
        ("Lunes", "18:00", "19:59"), ("Lunes", "20:00", "21:59"), ("Martes", "18:00", "19:59"), ("Martes", "20:00", "21:59"),
        ("Martes", "18:00", "19:59"), ("Martes", "20:00", "21:59"), ("Jueves", "08:00", "09:59")], 1)}),

    # ---------------- 1° año ----------------
    "A0444": ("INTRODUCCIÓN A LA PROGRAMACIÓN", {**{f"COM-{i:02d}": _una(d, a, b, B) for i, (d, a, b) in enumerate([
        ("Miércoles", "08:00", "11:59"), ("Jueves", "13:00", "16:59"), ("Lunes", "18:00", "21:59"), ("Miércoles", "08:00", "11:59"),
        ("Lunes", "18:00", "21:59"), ("Miércoles", "13:00", "16:59"), ("Viernes", "18:00", "21:59"), ("Miércoles", "08:00", "11:59"),
        ("Martes", "08:00", "11:59"), ("Miércoles", "18:00", "21:59"), ("Lunes", "08:00", "11:59"), ("Miércoles", "13:00", "16:59"),
        ("Viernes", "13:00", "16:59"), ("Lunes", "13:00", "16:59")], 1)}, "COM-15": [(None, None, None, D)]}),
    "A0205": ("INTRODUCCIÓN A LA MATEMÁTICA", {
        **{f"COM-{i:02d}": _c(("Martes", "08:00", "11:59"), ("Jueves", "08:00", "11:59")) for i in range(1, 11)},
        **{f"COM-{i:02d}": _c(("Martes", "14:00", "17:59"), ("Jueves", "14:00", "17:59")) for i in range(11, 15)},
        **{f"COM-{i:02d}": _c(("Martes", "18:00", "21:59"), ("Jueves", "18:00", "21:59")) for i in range(15, 22)},
        **{f"COM-{i:02d}": _c(("Martes", "16:00", "19:59"), ("Jueves", "16:00", "19:59")) for i in range(22, 24)}}),
    "A0621": ("TALLER DE LECTURA Y ESCRITURA EN LAS DISCIPLINAS", {f"COM-{i:02d}": _una(d, a, b) for i, (d, a, b) in enumerate([
        ("Viernes", "08:00", "09:59"), ("Lunes", "08:00", "09:59"), ("Lunes", "10:00", "11:59"), ("Lunes", "10:00", "11:59"),
        ("Lunes", "13:00", "14:59"), ("Jueves", "08:00", "09:59"), ("Lunes", "15:00", "16:59"), ("Lunes", "18:00", "19:59"),
        ("Lunes", "20:00", "21:59"), ("Martes", "08:00", "09:59"), ("Martes", "10:00", "11:59"), ("Martes", "13:00", "14:59"),
        ("Martes", "15:00", "16:59"), ("Martes", "18:00", "19:59"), ("Martes", "20:00", "21:59"), ("Miércoles", "08:00", "09:59"),
        ("Viernes", "15:00", "16:59"), ("Miércoles", "10:00", "11:59"), ("Jueves", "13:00", "14:59"), ("Miércoles", "13:00", "14:59"),
        ("Miércoles", "15:00", "16:59"), ("Miércoles", "18:00", "19:59"), ("Miércoles", "20:00", "21:59"), ("Jueves", "08:00", "09:59"),
        ("Jueves", "10:00", "11:59"), ("Jueves", "13:00", "14:59"), ("Miércoles", "08:00", "09:59"), ("Jueves", "18:00", "19:59"),
        ("Jueves", "15:00", "16:59"), ("Viernes", "08:00", "09:59"), ("Viernes", "10:00", "11:59"), ("Viernes", "15:00", "16:59"),
        ("Viernes", "18:00", "19:59"), ("Sábado", "09:00", "10:59"), ("Sábado", "11:00", "12:59"), ("Viernes", "13:00", "14:59"),
        ("Sábado", "13:00", "14:59"), ("Sábado", "11:00", "12:59"), ("Sábado", "09:00", "10:59"), ("Miércoles", "10:00", "11:59"),
        ("Jueves", "10:00", "11:59"), ("Viernes", "13:00", "14:59"), ("Sábado", "13:00", "14:59")], 1)}),
    "A0002": ("PROBLEMAS SOCIOECONÓMICOS CONTEMPORÁNEOS", {f"COM-{i:02d}": _una(d, a, b) for i, (d, a, b) in enumerate([
        ("Lunes", "08:00", "11:59"), ("Lunes", "08:00", "11:59"), ("Lunes", "09:00", "12:59"), ("Lunes", "13:00", "16:59"),
        ("Lunes", "13:00", "16:59"), ("Lunes", "14:00", "17:59"), ("Lunes", "18:00", "21:59"), ("Lunes", "18:00", "21:59"),
        ("Martes", "08:00", "11:59"), ("Martes", "09:00", "12:59"), ("Martes", "09:00", "12:59"), ("Martes", "13:00", "16:59"),
        ("Martes", "14:00", "17:59"), ("Martes", "18:00", "21:59"), ("Martes", "18:00", "21:59"), ("Miércoles", "08:00", "11:59"),
        ("Miércoles", "09:00", "12:59"), ("Miércoles", "09:00", "12:59"), ("Miércoles", "13:00", "16:59"), ("Miércoles", "13:00", "16:59"),
        ("Miércoles", "14:00", "17:59"), ("Miércoles", "18:00", "21:59"), ("Miércoles", "18:00", "21:59"), ("Jueves", "08:00", "11:59"),
        ("Jueves", "09:00", "12:59"), ("Jueves", "13:00", "16:59"), ("Jueves", "14:00", "17:59"), ("Jueves", "18:00", "21:59"),
        ("Jueves", "18:00", "21:59"), ("Viernes", "08:00", "11:59"), ("Viernes", "09:00", "12:59"), ("Viernes", "09:00", "12:59"),
        ("Viernes", "13:00", "16:59"), ("Viernes", "16:00", "19:59"), ("Viernes", "18:00", "21:59"), ("Sábado", "09:00", "12:59"),
        ("Sábado", "09:00", "12:59")], 1)}),

    # ---------------- 2° año ----------------
    "A0450": ("PROGRAMACIÓN I", {
        "COM-01": _c(("Lunes", "10:00", "11:59"), ("Miércoles", "08:00", "11:59"), tipo=B),
        "COM-02": _c(("Lunes", "13:00", "14:59"), ("Miércoles", "13:00", "16:59"), tipo=B),
        "COM-03": _c(("Martes", "18:00", "21:59"), ("Jueves", "18:00", "19:59"), tipo=B),
        "COM-04": _c(("Martes", "18:00", "21:59"), ("Jueves", "18:00", "19:59"), tipo=B),
        "COM-05": _c(("Lunes", "10:00", "11:59"), ("Miércoles", "08:00", "11:59"), tipo=B),
        "COM-06": _c(("Lunes", "13:00", "14:59"), ("Miércoles", "13:00", "16:59"), tipo=B),
        "COM-07": _c(("Lunes", "10:00", "11:59"), ("Miércoles", "08:00", "11:59"), tipo=B),
        "COM-08": [(None, None, None, D)]}),
    "A0446": ("LÓGICA Y TEORÍA DE NÚMEROS", {f"COM-{i:02d}": _una(d, a, b, B) for i, (d, a, b) in enumerate([
        ("Jueves", "08:00", "11:59"), ("Lunes", "18:00", "21:59"), ("Viernes", "13:00", "16:59"), ("Jueves", "08:00", "11:59"),
        ("Lunes", "18:00", "21:59"), ("Viernes", "13:00", "16:59"), ("Viernes", "18:00", "21:59")], 1)}),
    "A0522": ("ORGANIZACIÓN DEL COMPUTADOR I", {f"COM-{i:02d}": _una(d, a, b, B) for i, (d, a, b) in enumerate([
        ("Viernes", "08:00", "11:59"), ("Viernes", "18:00", "21:59"), ("Jueves", "13:00", "16:59"), ("Jueves", "13:00", "16:59"),
        ("Viernes", "08:00", "11:59"), ("Jueves", "08:00", "11:59"), ("Viernes", "09:00", "12:59")], 1)}),
    "A0451": ("PROGRAMACIÓN II", {f"COM-{i:02d}": _una(d, a, b, B) for i, (d, a, b) in enumerate([
        ("Martes", "18:00", "21:59"), ("Martes", "18:00", "21:59"), ("Martes", "08:00", "11:59"), ("Martes", "13:00", "16:59"),
        ("Martes", "08:00", "11:59")], 1)}),
    "A0523": ("SISTEMAS OPERATIVOS Y REDES I", {
        "COM-01": _una("Lunes", "18:00", "21:59", B), "COM-02": _una("Lunes", "08:00", "11:59", B),
        "COM-03": _una("Lunes", "13:00", "16:59", B)}),
    "A0025": ("ÁLGEBRA LINEAL", {
        "COM-01": _c(("Martes", "08:00", "11:59"), ("Jueves", "08:00", "11:59")),
        "COM-02": _c(("Martes", "08:00", "11:59"), ("Jueves", "08:00", "11:59")),
        "COM-03": _c(("Martes", "14:00", "17:59"), ("Jueves", "14:00", "17:59")),
        "COM-04": _c(("Martes", "14:00", "17:59"), ("Jueves", "14:00", "17:59")),
        "COM-05": _c(("Martes", "18:00", "21:59"), ("Jueves", "18:00", "21:59")),
        "COM-06": _c(("Martes", "18:00", "21:59"), ("Jueves", "18:00", "21:59"))}),

    # ---------------- 3° año ----------------
    "A0452": ("PROGRAMACIÓN III", {
        "COM-01": _c(("Martes", "18:00", "21:59"), ("Jueves", "18:00", "19:59"), tipo=B),
        "COM-02": _c(("Martes", "08:00", "11:59"), ("Jueves", "10:00", "11:59"), tipo=B)}),
    "A0551": ("CÁLCULO PARA COMPUTACIÓN", {"COM-01": _c(("Miércoles", "18:00", "21:59"), ("Viernes", "18:00", "21:59"))}),
    "A0524": ("BASES DE DATOS I", {
        "COM-01": _c(("Lunes", "18:00", "21:59"), ("Sábado", "09:00", "12:59")),
        "COM-02": _c(("Lunes", "13:00", "16:59"), ("Jueves", "13:00", "16:59"))}),
    "A0527": ("INGENIERÍA DE SOFTWARE I", {
        "COM-01": _una("Miércoles", "18:00", "21:59", B), "COM-02": _una("Miércoles", "13:00", "16:59", B),
        "COM-03": _una("Viernes", "13:00", "16:59", B)}),
    "A0525": ("ESPECIFICACIONES Y VERIFICACIÓN DE SOFTWARE", {
        "COM-01": _una("Martes", "18:00", "21:59", B), "COM-02": _una("Viernes", "08:00", "11:59", B),
        "COM-03": _una("Martes", "13:00", "16:59", B)}),

    # ---------------- 4° año ----------------
    "A0528": ("PROYECTO PROFESIONAL I", {
        "COM-01": _c(("Martes", "18:00", "21:59"), ("Jueves", "18:00", "19:59"), tipo=B),
        "COM-02": _c(("Miércoles", "18:00", "21:59"), ("Viernes", "18:00", "19:59"), tipo=B)}),
    "A0234": ("MATEMÁTICA DISCRETA", {
        "COM-01": _c(("Lunes", "10:00", "11:59"), ("Jueves", "09:00", "12:59")),
        "COM-02": _c(("Lunes", "18:00", "19:59"), ("Jueves", "18:00", "21:59")),
        "COM-03": _c(("Lunes", "18:00", "19:59"), ("Jueves", "18:00", "21:59"))}),
    "A0530": ("ORGANIZACIÓN DEL COMPUTADOR II", {"COM-01": _una("Miércoles", "18:00", "21:59", B)}),
    "A0531": ("PROYECTO PROFESIONAL II", {"COM-01": _c(("Martes", "18:00", "21:59"), ("Viernes", "18:00", "21:59"))}),
    "A0532": ("BASES DE DATOS II", {"COM-01": _c(("Martes", "18:00", "21:59"), ("Jueves", "18:00", "21:59"))}),
    "A0536": ("INFORMÁTICA Y SOCIEDAD", {"COM-01": _una("Sábado", "09:00", "12:59")}),

    # ---------------- 5° año ----------------
    "A0607": ("PRÁCTICA PROFESIONAL SUPERVISADA", {"COM-01": _una("Lunes", "18:00", "21:59", B)}),
    "A0529": ("INGENIERÍA DE SOFTWARE II", {"COM-01": _una("Miércoles", "18:00", "21:59", B)}),
    "A0284": ("PROBABILIDAD Y ESTADÍSTICA", {
        "COM-01": _c(("Martes", "14:00", "16:59"), ("Jueves", "14:00", "16:59")),
        "COM-02": _c(("Martes", "18:00", "21:59"), ("Jueves", "18:00", "19:59")),
        "COM-03": _c(("Martes", "18:00", "21:59"), ("Jueves", "18:00", "19:59"))}),
    "A0533": ("SISTEMAS OPERATIVOS Y REDES II", {"COM-01": _una("Lunes", "18:00", "21:59", B)}),
    "A0538": ("GESTIÓN DE PROYECTOS", {"COM-01": _una("Miércoles", "18:00", "21:59", B)}),
    "A0535": ("MODELADO Y OPTIMIZACIÓN", {"COM-01": _una("Jueves", "18:00", "21:59", B)}),
    "A0526": ("TEORÍA DE LA COMPUTACIÓN", {"COM-01": _una("Martes", "18:00", "21:59", B)}),
    "A0425": ("LABORATORIO INTERDISCIPLINARIO: CAPACIDADES EMPRENDEDORAS", {
        "COM-01": _una("Martes", "09:00", "12:59"), "COM-02": _una("Martes", "14:00", "17:59"),
        "COM-03": _una("Miércoles", "18:00", "21:59"), "COM-04": _una("Miércoles", "18:00", "21:59")}),
    "A0424": ("LABORATORIO INTERDISCIPLINARIO: DIAGNÓSTICO AMBIENTAL", {
        "COM-01": _una("Viernes", "14:00", "17:59"), "COM-02": _una("Sábado", "09:00", "12:59")}),

    # ---------------- Otros requisitos ----------------
    "A0193": ("INGLÉS LECTOCOMPRENSIÓN I", {**{c: _una(d, a, b) for c, (d, a, b) in {
        "COM-01": ("Lunes", "09:00", "11:59"), "COM-02": ("Viernes", "09:00", "11:59"), "COM-03": ("Martes", "14:00", "16:59"),
        "COM-04": ("Martes", "18:00", "20:59"), "COM-05": ("Miércoles", "14:00", "16:59"), "COM-06": ("Miércoles", "18:00", "20:59"),
        "COM-07": ("Jueves", "14:00", "16:59"), "COM-08": ("Jueves", "18:00", "20:59"), "COM-09": ("Miércoles", "09:00", "11:59"),
        "COM-10": ("Viernes", "14:00", "16:59"), "COM-12": ("Viernes", "18:00", "20:59"), "COM-13": ("Lunes", "18:00", "20:59")}.items()},
        "COM-15": [(None, None, None, D)], "COM-16": [(None, None, None, D)]}),
    "A0194": ("INGLÉS LECTOCOMPRENSIÓN II", {
        "COM-01": _una("Lunes", "14:00", "16:59"), "COM-02": _una("Martes", "09:00", "11:59"),
        "COM-03": _una("Miércoles", "18:00", "20:59"), "COM-04": _una("Viernes", "14:00", "16:59"),
        "COM-05": [(None, None, None, D)], "COM-06": [(None, None, None, D)],
        "COM-07": _una("Viernes", "18:00", "20:59"), "COM-08": _una("Jueves", "18:00", "20:59")}),
    "A0195": ("INGLÉS LECTOCOMPRENSIÓN III", {
        "COM-01": _una("Miércoles", "18:00", "20:59"), "COM-02": [(None, None, None, D)],
        "COM-03": [(None, None, None, D)], "COM-04": _una("Martes", "18:00", "20:59")}),
    "A0017": ("TALLER DE UTILITARIOS", {
        "COM-01": _una("Viernes", "08:00", "09:59"), "COM-02": _una("Sábado", "09:00", "10:59"),
        **{f"COM-{i:02d}": [(None, None, None, D)] for i in range(3, 9)}}),
}


def filas_pdf() -> list[list[str]]:
    """Filas como las vuelca convertir_pdf_a_xlsx() del PDF "sin aulas"
    (Actividad (código) | Comisión | Día | Horario | Tipo de clase)."""
    filas = [["Oferta Académica - 2° Semestre 2026", None, None, None, None],
             ["Asignaturas Semestrales", None, None, None, None],
             ["Actividad", "Comisión", "Día", "Horario", "Tipo de clase"]]
    for codigo, (nombre, comisiones) in OFERTA.items():
        for com, clases in comisiones.items():
            vistos = set()
            for i, (dia, ini, fin, tipo) in enumerate(clases):
                if (dia, ini, fin) in vistos:
                    continue
                vistos.add((dia, ini, fin))
                horario = f"{ini} a {fin}" if ini else ""
                filas.append([f"{nombre} ({codigo})" if i == 0 else "", f"{codigo} {com}" if i == 0 else "",
                              dia or "", horario, tipo])
    return filas
