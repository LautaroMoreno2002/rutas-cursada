"""
Réplica de la página real de la Licenciatura en Sistemas de la UNGS
(https://www.ungs.edu.ar/carrera/licenciatura-en-sistemas, relevada el 21/12/2026):
solapas como <article> con <h1>, tabla del plan, otros requisitos, itinerarios y ámbitos.

Y filas con el formato del PDF de oferta "sin aulas" (Actividad (código) | Comisión |
Día | Horario | Tipo de clase). Las materias de 4°/5° año tienen los horarios del Excel
RUTAS_SEMESTRE_2_O_MAS_MATERIAS.xlsx; el resto son SINTÉTICOS, solo para pruebas.
"""
from html import escape
from pathlib import Path

AQUI = Path(__file__).parent

PLAN = [  # asignatura, régimen, semanal, total, correlativas (texto tal cual la web)
    ("Taller Inicial Común: Taller de Lectura y Escritura", "Semestral", 3, 48, ""),
    ("Taller Inicial Orientado: Ciencias Exactas", "Semestral", 3, 48, ""),
    ("Taller Inicial Obligatorio del Área de Matemática", "Semestral", 3, 48, ""),
    ("Introducción a la Programación", "Semestral", 6, 96, "Taller Inicial Orientado: Ciencias Exactas - Taller Inicial Obligatorio del Área de Matemática"),
    ("Introducción a la Matemática", "Semestral", 8, 128, "Taller Inicial Orientado: Ciencias Exactas - Taller Inicial Obligatorio del Área de Matemática"),
    ("Taller de Lectura y Escritura en las Disciplinas", "Semestral", 2, 32, "Taller Inicial Común: Taller de Lectura y Escritura"),
    ("Programación I", "Semestral", 8, 128, "Introducción a la Programación - Taller Inicial Común: Taller de Lectura y Escritura"),
    ("Lógica y Teoría de Números", "Semestral", 6, 96, "Introducción a la Matemática"),
    ("Organización del Computador I", "Semestral", 6, 96, "Introducción a la Programación - Taller Inicial Común: Taller de Lectura y Escritura"),
    ("Programación II", "Semestral", 6, 96, "Programación I – Introducción a la Matemática"),
    ("Álgebra Lineal", "Semestral", 8, 128, "Introducción a la Matemática - Taller Inicial Común: Taller de Lectura y Escritura"),
    ("Sistemas Operativos y Redes I", "Semestral", 6, 96, "Organización del Computador I – Programación I"),
    ("Programación III", "Semestral", 8, 128, "Programación II"),
    ("Cálculo para Computación", "Semestral", 8, 128, "Introducción a la Matemática – Álgebra Lineal"),
    ("Problemas Socioeconómicos Contemporáneos", "Semestral", 4, 64, "Taller Inicial Común: Taller de Lectura y Escritura"),
    ("Bases de Datos I", "Semestral", 8, 128, "Lógica y Teoría de Números – Programación II – Organización del Computador I"),
    ("Matemática Discreta", "Semestral", 6, 96, "Lógica y Teoría de Números –Cálculo para Computación– Álgebra Lineal"),
    ("Especificaciones y Verificación de Software", "Semestral", 6, 96, "Lógica y Teoría de Números – Programación III"),
    ("Teoría de la Computación", "Semestral", 6, 96, "Programación III- Matemática Discreta - Organización del Computador I"),
    ("Ingeniería de Software I", "Semestral", 6, 96, "Programación III"),
    ("Probabilidad y Estadística", "Semestral", 6, 96, "Cálculo para Computación– Matemática Discreta"),
    ("Proyecto Profesional I", "Semestral", 8, 128, "Problemas Socioeconómicos Contemporáneos - Taller de Lectura y Escritura en las Disciplinas <strong>-</strong> Bases de Datos I – Ingeniería de Software I – Especificaciones y Verificación de Software"),
    ("Ingeniería de Software II", "Semestral", 6, 96, "Ingeniería de Software I – Especificaciones y Verificación de Software"),
    ("Organización del Computador II", "Semestral", 6, 96, "Organización del Computador I"),
    ("Proyecto Profesional II", "Semestral", 8, 128, "Proyecto Profesional I"),
    ("Bases de Datos II", "Semestral", 8, 128, "Bases de Datos I – Programación III"),
    ("Sistemas Operativos y Redes II", "Semestral", 6, 96, "Sistemas Operativos y Redes I"),
    ("Práctica Profesional Supervisada", "Semestral", 8, 128, "Proyecto Profesional II – Bases de Datos II"),
    ("Modelado y Optimización", "Semestral", 6, 96, "Probabilidad y Estadística"),
    ("Informática y Sociedad", "Semestral", 4, 64, "Ingeniería de Software I"),
    ("Taller de Tesina de Licenciatura", "Anual", 4, 128, "Proyecto Profesional II - Bases de Datos II"),
    ("Gestión de Proyectos", "Semestral", 6, 96, "Ingeniería de Software II – Proyecto Profesional I"),
    ("Laboratorio Interdisciplinario", "Semestral", 4, 64, "14 (catorce) materias de la carrera"),
]
OTROS = [
    ("Taller de Utilitarios", "Semestral", 2, 32, ""),
    ("Inglés Lectocomprensión I", "Semestral", 3, 48, "Taller Inicial Común: Taller de Lectura y Escritura"),
    ("Inglés Lectocomprensión II", "Semestral", 3, 48, "Inglés Lectocomprensión I - Taller de Lectura y Escritura en las Disciplinas"),
    ("Inglés Lectocomprensión III", "Semestral", 3, 48, "Inglés Lectocomprensión II"),
]
ITINERARIO = {
    1: ["Taller Inicial Común: Taller de Lectura y Escritura", "Taller Inicial Obligatorio del Área de Matemática", "Taller Inicial Orientado: Ciencias Exactas"],
    2: ["Introducción a la programación", "Introducción a la matemática", "Taller de Lectura y Escritura en las Disciplinas", "Problemas Socioeconómicos Contemporáneos"],
    3: ["Programación I", "Lógica y teoría de números", "Organización del computador I"],
    4: ["Programación II", "Sistemas operativos y redes I", "Álgebra lineal"],
    5: ["Programación III", "Cálculo para computación"],
    6: ["Bases de datos I", "Ingeniería de software I", "Especificación y verificación de software"],
    7: ["Proyecto profesional I", "Matemática discreta", "Organización del computador II"],
    8: ["Proyecto profesional II", "Bases de datos II", "Informática y sociedad"],
    9: ["Práctica profesional supervisada", "Ingeniería de software II", "Probabilidad y estadística"],
    10: ["Taller de tesina de licenciatura", "Sistemas operativos y redes II", "Gestión de proyectos", "Laboratorio interdisciplinario"],
    11: ["Taller de tesina de licenciatura", "Modelado y optimización", "Teoría de la computación"],
}
AMBITOS = [
    "En áreas de sistemas de empresas industriales, de servicios e instituciones del sector público.",
    ("En distintos roles ocupacionales en el desarrollo de las siguientes actividades:", [
        "Planificar, dirigir, realizar y/o evaluar proyectos de relevamiento de problemas del mundo real.",
        "Organizar, dirigir y controlar las áreas informáticas de las organizaciones.",
        "Efectuar las tareas de auditoría de los sistemas informáticos.",
        "Realizar tareas como docente universitario en informática en todos los niveles.",
    ]),
]


def fila(cols):
    return "<tr>" + "".join(f"<td>{c}</td>" for c in cols) + "</tr>"


def tabla_itinerario(titulo, inicia):
    filas = [f'<tr><th colspan="5"><span>{titulo}</span></th></tr>',
             "<tr><td>► PRIMER SEMESTRE DEL AÑO</td><td></td><td>► SEGUNDO SEMESTRE DEL AÑO</td></tr>"]
    celdas = [] if inicia == 1 else ["<td></td><td></td>"]
    for n, mats in ITINERARIO.items():
        lis = "".join(f"<li>{escape(m)}</li>" for m in mats)
        celdas.append(f"<td><h1>{n}</h1></td><td><ul>{lis}</ul></td>")
    celdas.append("<td><h2>• Licenciado/a en Sistemas</h2></td>")
    for i in range(0, len(celdas), 2):
        filas.append("<tr>" + "<td></td>".join(celdas[i:i + 2]) + "</tr>")
    return "<table>" + "".join(filas) + "</table>"


def html():
    plan = "".join(fila([escape(a), r, s, t, c]) for a, r, s, t, c in PLAN)
    otros = "".join(fila([escape(a), r, s, t, c]) for a, r, s, t, c in OTROS)
    amb = ""
    for it in AMBITOS:
        if isinstance(it, tuple):
            amb += f"<li>{it[0]}<ul>" + "".join(f"<li>{x}</li>" for x in it[1]) + "</ul></li>"
        else:
            amb += f"<li>{it}</li>"
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>Licenciatura en Sistemas - UNGS</title></head>
<body><main>
<h3>Licenciatura en Sistemas</h3>
<ul class="menu">
 <li><a href="https://www.ungs.edu.ar/carrera/licenciatura-en-sistemas">Descripción</a></li>
 <li><a href="https://www.ungs.edu.ar/carrera/licenciatura-en-sistemas/objetivos">Ámbitos de Desempeño</a></li>
 <li><a href="https://www.ungs.edu.ar/carrera/licenciatura-en-sistemas/plan-de-estudios-licenciatura-en-sistemas-2019">Plan de Estudios</a></li>
 <li><a href="https://www.ungs.edu.ar/carrera/licenciatura-en-sistemas/itinerario-licenciatura-en-sistemas-2019">Itinerario</a></li>
</ul>
<article><h1>Licenciatura en Sistemas</h1>
<h3><a href="#">Resolución (CS) Nº7016/18</a></h3>
<h2>Quienes se egresen de la Licenciatura en Sistemas podrán:</h2>
<p>Desarrollar sistemas de software o componentes de estos sistemas, participar en todas las etapas del ciclo de vida del desarrollo del programa.</p>
<ul><li><ul><li>Duración: 5 años</li><li>Título: Licenciado/a en Sistemas</li><li>Modalidad: Presencial</li></ul></li></ul>
</article>
<article style="display:none"><h1>Ámbitos de Desempeño</h1>
<h2>Por las características de su formación quienes se egresen de la Licenciatura en Sistemas podrán desempeñarse en diversos roles:</h2>
<ul>{amb}</ul></article>
<article style="display:none"><h1>Plan de Estudios</h1><h2>Licenciatura en Sistemas</h2>
<table><tbody><tr><td><strong>Asignatura</strong></td><td><strong>Régimen de cursado</strong></td><td><strong>Carga horaria semanal</strong></td><td><strong>Carga horaria total</strong></td><td><strong>Correlativas</strong></td></tr>{plan}</tbody></table>
<table><tbody><tr><td><strong>Otros requisitos académicos</strong></td></tr>{otros}</tbody></table>
<h2>Carga horaria total en horas reloj: 3392</h2><h2>Cantidad de asignaturas: 33</h2></article>
<article style="display:none"><h1>Itinerario</h1><h2>Itinerario de Licenciatura en Sistemas</h2>
{tabla_itinerario("1) INICIANDO LA CARRERA EN EL PRIMER SEMESTRE DEL AÑO", 1)}
{tabla_itinerario("2) INICIANDO LA CARRERA EN EL SEGUNDO SEMESTRE DEL AÑO", 2)}
</article></main></body></html>"""


# (nombre, código, [(comisión, [(día, horario, tipo)])])
OFERTA = [
    # --- horarios del Excel del usuario (4°/5° año, turno noche)
    ("PROYECTO PROFESIONAL II", "A0201", [("COM-01", [("Martes", "18:00 a 21:59", "Presencial"), ("Viernes", "18:00 a 21:59", "Presencial")])]),
    ("BASES DE DATOS II", "A0202", [("COM-01", [("Lunes", "18:00 a 21:59", "Presencial"), ("Jueves", "18:00 a 21:59", "Presencial")])]),
    ("INFORMÁTICA Y SOCIEDAD", "A0203", [("COM-01", [("Sábado", "09:00 a 12:59", "Presencial")])]),
    ("INGENIERÍA DE SOFTWARE II", "A0204", [("COM-01", [("Miércoles", "18:00 a 21:59", "Presencial")])]),
    ("PROBABILIDAD Y ESTADÍSTICA", "A0205", [("COM-01", [("Martes", "18:00 a 21:59", "Presencial"), ("Jueves", "18:00 a 19:59", "Presencial")]),
                                             ("COM-02", [("Lunes", "09:00 a 11:59", "Presencial"), ("Miércoles", "09:00 a 11:59", "Presencial")])]),
    ("SISTEMAS OPERATIVOS Y REDES II", "A0206", [("COM-01", [("Viernes", "18:00 a 21:59", "Presencial")])]),
    ("PRÁCTICA PROFESIONAL SUPERVISADA", "A0207", [("COM-01", [("Lunes", "18:00 a 21:59", "Presencial")])]),
    ("TALLER DE TESINA DE LICENCIATURA", "A0208", [("COM-01", [("Jueves", "18:00 a 21:59", "Presencial")])]),
    ("GESTIÓN DE PROYECTOS", "A0209", [("COM-01", [("Miércoles", "18:00 a 21:59", "Presencial")])]),
    ("MODELADO Y OPTIMIZACIÓN", "A0210", [("COM-01", [("Jueves", "18:00 a 21:59", "Presencial")])]),
    # --- SINTÉTICAS
    ("TALLER INICIAL COMÚN: TALLER DE LECTURA Y ESCRITURA", "A0001", [("COM-01", [("Lunes", "09:00 a 11:59", "Presencial")]), ("COM-02", [("Martes", "18:00 a 20:59", "Presencial")])]),
    ("TALLER INICIAL ORIENTADO: CIENCIAS EXACTAS", "A0002", [("COM-01", [("Miércoles", "09:00 a 11:59", "Presencial")]), ("COM-02", [("Jueves", "18:00 a 20:59", "Presencial")])]),
    ("TALLER INICIAL OBLIGATORIO DEL ÁREA DE MATEMÁTICA", "A0003", [("COM-01", [("Viernes", "09:00 a 11:59", "Presencial")]), ("COM-02", [("Lunes", "18:00 a 20:59", "Presencial")])]),
    ("INTRODUCCIÓN A LA PROGRAMACIÓN", "A0101", [("COM-01", [("Lunes", "14:00 a 16:59", "Presencial"), ("Miércoles", "14:00 a 16:59", "Presencial")]),
                                                 ("COM-02", [("Martes", "18:00 a 20:59", "Presencial"), ("Jueves", "18:00 a 20:59", "Presencial")])]),
    ("INTRODUCCIÓN A LA MATEMÁTICA", "A0102", [("COM-01", [("Martes", "09:00 a 12:59", "Presencial"), ("Jueves", "09:00 a 12:59", "Presencial")]),
                                               ("COM-02", [("Lunes", "18:00 a 21:59", "Presencial"), ("Miércoles", "18:00 a 21:59", "Presencial")])]),
    ("TALLER DE LECTURA Y ESCRITURA EN LAS DISCIPLINAS", "A0103", [("COM-01", [("Viernes", "18:00 a 19:59", "Presencial")])]),
    ("PROBLEMAS SOCIOECONÓMICOS CONTEMPORÁNEOS", "A0104", [("COM-01", [("Lunes", "", "Virtual - Asincrónico")]), ("COM-02", [("Sábado", "09:00 a 12:59", "Presencial")])]),
    ("PROGRAMACIÓN I", "A0111", [("COM-01", [("Lunes", "18:00 a 21:59", "Presencial"), ("Jueves", "18:00 a 21:59", "Presencial")]),
                                 ("COM-02", [("Martes", "14:00 a 17:59", "Presencial"), ("Viernes", "14:00 a 17:59", "Presencial")])]),
    ("LÓGICA Y TEORÍA DE NÚMEROS", "A0112", [("COM-01", [("Martes", "18:00 a 20:59", "Presencial"), ("Viernes", "18:00 a 20:59", "Presencial")])]),
    ("ORGANIZACIÓN DEL COMPUTADOR I", "A0113", [("COM-01", [("Miércoles", "18:00 a 20:59", "Presencial"), ("Sábado", "09:00 a 11:59", "Presencial")])]),
    ("PROGRAMACIÓN II", "A0121", [("COM-01", [("Lunes", "18:00 a 20:59", "Presencial"), ("Miércoles", "18:00 a 20:59", "Presencial")])]),
    ("ÁLGEBRA LINEAL", "A0122", [("COM-01", [("Martes", "18:00 a 21:59", "Presencial"), ("Jueves", "18:00 a 21:59", "Presencial")])]),
    ("SISTEMAS OPERATIVOS Y REDES I", "A0123", [("COM-01", [("Viernes", "18:00 a 20:59", "Presencial"), ("Sábado", "09:00 a 11:59", "Presencial")])]),
    ("PROGRAMACIÓN III", "A0131", [("COM-01", [("Martes", "18:00 a 21:59", "Presencial"), ("Viernes", "18:00 a 21:59", "Presencial")])]),
    ("CÁLCULO PARA COMPUTACIÓN", "A0132", [("COM-01", [("Lunes", "18:00 a 21:59", "Presencial"), ("Miércoles", "18:00 a 21:59", "Presencial")])]),
    ("BASES DE DATOS I", "A0141", [("COM-01", [("Lunes", "18:00 a 21:59", "Presencial"), ("Jueves", "18:00 a 21:59", "Presencial")])]),
    ("INGENIERÍA DE SOFTWARE I", "A0142", [("COM-01", [("Martes", "18:00 a 20:59", "Presencial"), ("Viernes", "18:00 a 20:59", "Presencial")])]),
    ("ESPECIFICACIONES Y VERIFICACIÓN DE SOFTWARE", "A0143", [("COM-01", [("Miércoles", "18:00 a 20:59", "Presencial"), ("Sábado", "09:00 a 11:59", "Presencial")])]),
    ("PROYECTO PROFESIONAL I", "A0151", [("COM-01", [("Lunes", "18:00 a 21:59", "Presencial"), ("Jueves", "18:00 a 21:59", "Presencial")])]),
    ("MATEMÁTICA DISCRETA", "A0152", [("COM-01", [("Martes", "18:00 a 20:59", "Presencial"), ("Viernes", "18:00 a 20:59", "Presencial")])]),
    ("ORGANIZACIÓN DEL COMPUTADOR II", "A0153", [("COM-01", [("Miércoles", "18:00 a 20:59", "Presencial"), ("Sábado", "09:00 a 11:59", "Presencial")])]),
    ("TEORÍA DE LA COMPUTACIÓN", "A0161", [("COM-01", [("Martes", "18:00 a 20:59", "Presencial"), ("Jueves", "18:00 a 20:59", "Presencial")])]),
    ("LABORATORIO INTERDISCIPLINARIO", "A0162", [("COM-01", [("Sábado", "09:00 a 12:59", "Presencial")])]),
    ("INGLÉS CON PROPÓSITOS ESPECÍFICOS I", "A0416", [("COM-05", [("Viernes", "14:00 a 16:59", "Presencial")]), ("COM-09", [("Lunes", "18:00 a 20:59", "Presencial")])]),
]


def filas_oferta():
    filas = [["Oferta Académica - Segundo Semestre 2026", None, None, None, None],
             ["Asignaturas Semestrales", None, None, None, None],
             ["Actividad", "Comisión", "Día", "Horario", "Tipo de clase"]]
    for nombre, cod, comisiones in OFERTA:
        for com, clases in comisiones:
            for i, (dia, hor, tipo) in enumerate(clases):
                filas.append([f"{nombre} ({cod})" if i == 0 else "", f"{cod} {com}" if i == 0 else "", dia, hor, tipo])
    return filas


