"""
Datos reales de carreras de la UNGS (relevados el 22/12/2026):

  * LISTADO: https://www.ungs.edu.ar/category/estudiar-en-la-ungs/carreras
    (nombre, tipo, instituto, modalidad, duración y URL de cada carrera)
  * TECNICATURA_INFORMATICA: plan de estudios (Res. CS 9794/25) e itinerario de
    https://www.ungs.edu.ar/carrera/tecnicatura-universitaria-en-informatica
    en el mismo formato que genera extractor-carreras.py.

La Lic. en Sistemas se genera pasando una copia de su página por extractor-carreras.py
(ver generar.py).
"""
U = "https://www.ungs.edu.ar/carrera/"

LISTADO = [
    # (tipo, nombre, instituto, modalidad, duración, slug)
    ("Ingenierías", "Ingeniería Electromecánica", "IDEI", "Presencial", "5 Años", "ingenieria-electromecanica-orientacion-automatizacion"),
    ("Ingenierías", "Ingeniería Industrial", "IDEI", "Presencial", "5 Años", "ingenieria-industrial"),
    ("Ingenierías", "Ingeniería Química", "IDEI", "Presencial", "5 Años", "ingenieria-quimica"),
    ("Licenciaturas", "Licenciatura en Administración de Empresas", "IDEI", "Presencial", "5 Años", "licenciatura-en-administracion-de-empresas"),
    ("Licenciaturas", "Licenciatura en Administración Pública", "ICO", "Presencial", "5 Años", "licenciatura-en-administracion-publica"),
    ("Licenciaturas", "Licenciatura en Comunicación", "IDH", "Presencial", "5 Años", "licenciatura-en-comunicacion"),
    ("Licenciaturas", "Licenciatura en Cultura y Lenguajes Artísticos", "IDH", "Presencial", "5 Años", "licenciatura-en-cultura-y-lenguajes-artisticos"),
    ("Licenciaturas", "Licenciatura en Ecología", "ICO", "Presencial", "5 Años", "licenciatura-en-ecologia"),
    ("Licenciaturas", "Licenciatura en Economía Industrial", "IDEI", "Presencial", "5 Años", "licenciatura-en-economia-industrial"),
    ("Licenciaturas", "Licenciatura en Economía Política", "IDEI", "Presencial", "5 Años", "licenciatura-en-economia-politica"),
    ("Licenciaturas", "Licenciatura en Educación", "IDH", "Presencial", "5 Años", "licenciatura-en-educacion"),
    ("Licenciaturas", "Licenciatura en Estudios Políticos", "IDH", "Presencial", "5 Años", "licenciatura-en-estudios-politicos"),
    ("Licenciaturas", "Licenciatura en Filosofía – Ciclo de Complementación Curricular", "ICI", "Presencial", "2 Años", "licenciatura-en-filosofia-ciclo-de-complementacion-curricular"),
    ("Licenciaturas", "Licenciatura en Logística", "IDEI", "Presencial", "5 Años", "licenciatura-en-logistica"),
    ("Licenciaturas", "Licenciatura en Política Social", "ICO", "Presencial", "5 Años", "licenciatura-en-politica-social"),
    ("Licenciaturas", "Licenciatura en Sistemas", "IDEI", "Presencial", "5 Años", "licenciatura-en-sistemas"),
    ("Licenciaturas", "Licenciatura en Sociología", "ICI", "Presencial", "5 Años", "licenciatura-en-sociologia"),
    ("Licenciaturas", "Licenciatura en Urbanismo", "ICO", "Presencial", "5 Años", "licenciatura-en-urbanismo"),
    ("Profesorados", "Profesorado Universitario de Educación Superior en Economía", "IDH", "Presencial", "5 Años", "profesorado-universitario-de-educacion-superior-en-economia"),
    ("Profesorados", "Profesorado Universitario de Educación Superior en Educación", "IDH", "Presencial", "5 Años", "profesorado-universitario-de-educacion-superior-en-educacion"),
    ("Profesorados", "Profesorado Universitario de Educación Superior en Filosofía", "IDH", "Presencial", "5 Años", "profesorado-universitario-en-filosofia"),
    ("Profesorados", "Profesorado Universitario de Educación Superior en Física", "IDH", "Presencial", "5 Años", "profesorado-universitario-en-fisica"),
    ("Profesorados", "Profesorado Universitario de Educación Superior en Geografía", "ICO", "Presencial", "5 Años", "profesorado-universitario-de-educacion-superior-en-geografia"),
    ("Profesorados", "Profesorado Universitario de Educación Superior en Historia", "IDH", "Presencial", "5 Años", "profesorado-universitario-en-historia"),
    ("Profesorados", "Profesorado Universitario de Educación Superior en Lengua y Literatura", "IDH", "Presencial", "5 Años", "profesorado-universitario-en-lengua-y-literatura"),
    ("Profesorados", "Profesorado Universitario de Educación Superior en Matemática", "IDH", "Presencial", "5 Años", "profesorado-universitario-en-matematica"),
    ("Tecnicaturas", "Tecnicatura Universitaria en Automatización y Control", "IDEI", "Presencial", "3 Años", "tecnico-universitaria-en-automatizacion-y-control"),
    ("Tecnicaturas", "Tecnicatura Universitaria en Gestión de Servicios de Salud", "ICO", "Presencial", "3 Años", "tecnicatura-universitaria-en-gestion-de-servicios-de-salud-2"),
    ("Tecnicaturas", "Tecnicatura Universitaria en Informática", "ICI", "Presencial", "3 Años", "tecnicatura-universitaria-en-informatica"),
    ("Tecnicaturas", "Tecnicatura Universitaria en Química", "ICI", "Presencial", "3 Años", "tecnicatura-universitaria-en-quimica"),
    ("Tecnicaturas", "Tecnicatura Universitaria en Sistemas de Información Geográfica", "ICO", "Presencial", "3 Años", "tecnicatura-universitaria-en-sistemas-de-informacion-geografica"),
]

INSTITUTOS = {
    "ICI": "Instituto de Ciencias", "ICO": "Instituto del Conurbano",
    "IDH": "Instituto del Desarrollo Humano", "IDEI": "Instituto de Industria",
}


def _m(asignatura, semanal, total, correlativas="", regimen="Semestral"):
    """Fila con el formato de plan_estudios de extractor-carreras.py."""
    import re
    partes = [p.strip() for p in re.split(r"\s*[-–]\s*", correlativas) if len(p.strip()) > 3]
    return {"asignatura": asignatura, "regimen_de_cursada": regimen, "carga_horaria_semanal": str(semanal),
            "carga_horaria_total": str(total), "correlativas": partes or "No tiene correlativas"}


_TALLERES = "Taller Inicial Obligatorio del Área de Matemática - Taller Inicial Orientado: Ciencias Exactas"

TECNICATURA_INFORMATICA = {
    "carrera": "Tecnicatura Universitaria en Informática",
    "url_plan_estudios": U + "tecnicatura-universitaria-en-informatica",
    "duracion": "3 años",
    "titulo_oficial": "Técnico/a Universitario en Informática",
    "modalidad": "Presencial",
    "ambitos_desempeno": [],
    "plan_estudios": [
        _m("Taller Inicial Común: Taller de Lectura y Escritura", 3, 48),
        _m("Taller Inicial Orientado: Ciencias Exactas", 3, 48),
        _m("Taller Inicial Obligatorio del Área de Matemática", 3, 48),
        _m("Introducción a la Programación", 6, 96, _TALLERES),
        _m("Introducción a la Matemática", 8, 128, _TALLERES),
        _m("Programación I", 8, 128, "Introducción a la Programación - Taller Inicial Común: Taller de Lectura y Escritura"),
        _m("Organización del Computador", 6, 96, "Introducción a la Programación - Taller Inicial Común: Taller de Lectura y Escritura"),
        _m("Inglés Lectocomprensión I *", 3, 48, _TALLERES + " - Taller Inicial Común: Taller de Lectura y Escritura"),
        _m("Programación II", 6, 96, "Programación I – Introducción a la Matemática"),
        _m("Sistemas Operativos y Redes", 6, 96, "Organización del Computador – Programación I"),
        _m("Lógica y Teoría de Números", 6, 96, "Introducción a la Matemática"),
        _m("Programación III", 8, 128, "Programación II"),
        _m("Problemas Socioeconómicos Contemporáneos", 4, 64, "Taller Inicial Común: Taller de Lectura y Escritura"),
        _m("Inglés Lectocomprensión II *", 3, 48, "Inglés Lectocomprensión I"),
        _m("Gestión y Administración de Bases de Datos", 8, 128, "Organización del Computador - Lógica y Teoría de Números - Programación II"),
        _m("Matemática Discreta", 6, 96, "Lógica y Teoría de Números"),
        _m("Ingeniería de Software", 6, 96, "Programación III"),
        _m("Laboratorio de Construcción de Software", 8, 128,
           "Gestión y Administración de Bases de Datos – Ingeniería de Software – Especificación de Software - Problemas Socioeconómicos Contemporáneos"),
        _m("Especificación de Software", 6, 96, "Lógica y Teoría de Números -Programación III"),
    ],
    "itinerario": [
        {"itinerario_titulo": t, "semestres": [
            {"orden": n, "año": (n + 1) // 2 if ini == 1 else n // 2 + 1,
             "semestre": (1 if n % 2 else 2) if ini == 1 else (2 if n % 2 else 1), "materias": mats}
            for n, mats in enumerate([
                ["Taller Inicial Común: Taller de Lectura y Escritura", "Taller Inicial obligatorio del área Matemática",
                 "Taller Inicial Orientado: Ciencias Exactas"],
                ["Introducción a la programación", "Introducción a la matemática", "Inglés lectocomprensión I"],
                ["Programación I", "Lógica y teoría de números", "Organización del computador I"],
                ["Programación II", "Sistemas operativos y redes", "Inglés lectocomprensión II"],
                ["Programación III", "Problemas socioeconómicos contemporáneos"],
                ["Gestión y administración de bases de datos", "Ingeniería de software", "Especificación de software"],
                ["Laboratorio de construcción de software", "Matemática discreta"],
            ], 1)]}
        for ini, t in ((1, "1) INICIANDO LA CARRERA EN EL PRIMER SEMESTRE DEL AÑO"),
                       (2, "2) INICIANDO LA CARRERA EN EL SEGUNDO SEMESTRE DEL AÑO"))
    ],
}
