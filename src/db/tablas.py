"""
Tablas de la base. Sirven igual en SQLite, MySQL/MariaDB y PostgreSQL, y se crean solas (ver db.py).

  1. Carreras y planes    carrera, materia, correlativa, itinerario
  2. Oferta por período   periodo, actividad, comision, horario
  3. Estudiantes          usuario, sesion, usuario_materia, ruta, resena
  4. Funcionamiento       dato, intento

Los ids de carreras y materias son los mismos de la web (licenciatura-en-sistemas, programacion-iii).
Las fechas y horas de los registros van en UTC, como texto ISO: se ordenan y comparan igual en las tres bases.
"""
from sqlalchemy import (JSON, Boolean, Column, Float, ForeignKey, ForeignKeyConstraint, Index, Integer, MetaData,
                        String, Table, Text)
from sqlalchemy.dialects.mysql import MEDIUMTEXT

metadata = MetaData()

# En MySQL, distingue mayúsculas y acentos (como las otras dos): "jose@..." y "josé@..." son cuentas distintas
MYSQL = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_bin"}

TextoLargo = Text().with_variant(MEDIUMTEXT(), "mysql", "mariadb")      # TEXT de MySQL corta en 64 KB


def _fk(destino: str) -> ForeignKey:
    return ForeignKey(destino, ondelete="CASCADE")


# ------------------------------------------------------------------ #
# 1. Carreras y planes de estudio
# ------------------------------------------------------------------ #
carrera = Table(
    "carrera", metadata,
    Column("id", String(150), primary_key=True),
    Column("orden", Integer, nullable=False),
    Column("nombre", String(255), nullable=False),
    Column("url", String(500)),
    Column("duracion", String(100)),
    Column("titulo", String(255)),
    Column("modalidad", String(100)),
    Column("ambitos", JSON, nullable=False),            # lista de textos
    Column("error", Text),                              # si la página no se pudo leer
    **MYSQL)

materia = Table(
    "materia", metadata,
    Column("carrera_id", String(150), _fk("carrera.id"), primary_key=True),
    Column("id", String(150), primary_key=True),
    Column("orden", Integer, nullable=False),           # orden en el plan
    Column("nombre", String(255), nullable=False),
    Column("regimen", String(50)),                      # Semestral, Anual, Bimestral
    Column("carga_semanal", Integer),
    Column("carga_total", Integer),
    Column("requiere_cantidad", Integer),               # "14 (catorce) materias de la carrera"
    Column("itinerario", Integer),                      # semestre sugerido
    **MYSQL)

# Para cursar materia_id hay que tener correlativa_id regularizada o aprobada. Las dos son del mismo plan.
correlativa = Table(
    "correlativa", metadata,
    Column("carrera_id", String(150), primary_key=True),
    Column("materia_id", String(150), primary_key=True),
    Column("correlativa_id", String(150), primary_key=True),
    Column("orden", Integer, nullable=False),
    ForeignKeyConstraint(["carrera_id", "materia_id"], ["materia.carrera_id", "materia.id"], ondelete="CASCADE"),
    ForeignKeyConstraint(["carrera_id", "correlativa_id"], ["materia.carrera_id", "materia.id"], ondelete="CASCADE"),
    **MYSQL)

itinerario = Table(
    "itinerario", metadata,
    Column("carrera_id", String(150), _fk("carrera.id"), primary_key=True),
    Column("orden", Integer, primary_key=True, autoincrement=False),
    Column("titulo", String(255)),
    Column("semestres", JSON, nullable=False),          # [{orden, anio, semestre, materias: [{id, nombre}]}]
    **MYSQL)

# ------------------------------------------------------------------ #
# 2. Oferta por período. Se guardan todos los que se importen y uno solo es el vigente: con ese se arman las rutas
# ------------------------------------------------------------------ #
periodo = Table(
    "periodo", metadata,
    Column("id", String(6), primary_key=True),          # 2026-2: en orden alfabético van del más viejo al más nuevo
    Column("anio", Integer, nullable=False),
    Column("semestre", Integer, nullable=False),
    Column("vigente", Boolean, unique=True),            # sí o vacío, nunca "no": así la base no deja que haya dos
    Column("url_pdf", String(500)),
    Column("sha256", String(64)),                       # del PDF, para saber si cambió
    Column("actualizado_en", String(40)),
    **MYSQL)

actividad = Table(
    "actividad", metadata,
    Column("periodo_id", String(6), _fk("periodo.id"), primary_key=True),
    Column("id", String(255), primary_key=True),
    Column("orden", Integer, nullable=False),
    Column("codigo", String(50), nullable=False),       # A0452
    Column("nombre", String(300), nullable=False),
    Column("inicio_dictado", String(50)),
    Column("fin_dictado", String(50)),
    Column("modalidad", String(100)),
    **MYSQL)

comision = Table(
    "comision", metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("periodo_id", String(6), nullable=False),
    Column("actividad_id", String(255), nullable=False),
    Column("codigo", String(100), nullable=False),      # COM-01
    Column("docentes", JSON, nullable=False),           # lista de nombres
    ForeignKeyConstraint(["periodo_id", "actividad_id"], ["actividad.periodo_id", "actividad.id"], ondelete="CASCADE"),
    Index("ix_comision_actividad", "periodo_id", "actividad_id"),
    **MYSQL)

horario = Table(
    "horario", metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("comision_id", Integer, _fk("comision.id"), nullable=False, index=True),
    Column("dia", Integer),                             # 1 = lunes ... 6 = sábado. Vacío si es asincrónica
    Column("inicio", String(5)),                        # 18:00
    Column("fin", String(5)),
    Column("tipo", String(100)),
    Column("aula", String(100)),
    Column("edificacion", String(150)),
    Column("compartido_con", Text),
    **MYSQL)

# ------------------------------------------------------------------ #
# 3. Estudiantes
# ------------------------------------------------------------------ #
usuario = Table(
    "usuario", metadata,
    Column("id", String(32), primary_key=True),
    Column("nombre", String(120), nullable=False),
    Column("email", String(254), nullable=False, unique=True),
    Column("clave", String(255), nullable=False),       # cifrada: nunca la contraseña
    Column("foto", TextoLargo),                         # data:image/jpeg;base64,...
    Column("anios_regularidad", Integer),
    Column("carreras", JSON, nullable=False),           # ids, en el orden en que las eligió
    Column("preferencias", JSON, nullable=False),
    Column("admin", Boolean),                           # administra la web (ver usuarios.py)
    Column("desactivado", Boolean),                     # no puede ingresar
    Column("clave_temporal", Boolean),                  # se la dio quien administra: al ingresar tiene que elegir otra
    Column("ultimo_ingreso", String(40)),
    Column("recuperar", JSON),                          # código cifrado para cambiar la contraseña
    Column("creado_en", String(40)),
    Column("actualizado_en", String(40)),
    **MYSQL)

sesion = Table(
    "sesion", metadata,
    Column("usuario_id", String(32), _fk("usuario.id"), primary_key=True),
    Column("huella", String(64), primary_key=True),     # hash del token
    Column("vence", String(40), nullable=False),
    **MYSQL)

# Sin clave foránea a materia: si la UNGS cambia un plan, lo que el estudiante cargó no se pierde
usuario_materia = Table(
    "usuario_materia", metadata,
    Column("usuario_id", String(32), _fk("usuario.id"), primary_key=True),
    Column("materia_id", String(150), primary_key=True),
    Column("estado", String(20), nullable=False),       # aprobada, regular, cursando, libre
    Column("nota", Float(53)),
    Column("anio", Integer),
    Column("semestre", Integer),
    Column("comision", String(300)),
    **MYSQL)

ruta = Table(
    "ruta", metadata,
    Column("usuario_id", String(32), _fk("usuario.id"), primary_key=True),
    Column("carrera_id", String(150), primary_key=True),
    Column("id", String(32), primary_key=True),
    Column("orden", Integer, nullable=False),
    Column("elegida", Boolean, nullable=False),
    Column("nombre", String(100), nullable=False),
    Column("preferencias", JSON),
    Column("materias", JSON, nullable=False),           # [{id, anio, semestre, comision}]
    Column("guardado_en", String(40)),
    **MYSQL)

resena = Table(
    "resena", metadata,
    Column("id", String(32), primary_key=True),
    Column("usuario_id", String(32), ForeignKey("usuario.id", ondelete="SET NULL")),
    Column("carrera_id", String(150)),
    Column("materia_id", String(150)),
    Column("comision", String(300)),
    Column("aula", String(60)),
    Column("puntaje", Integer, nullable=False),
    Column("comentario", Text),
    Column("creado_en", String(40)),
    Index("ix_resena_aula", "aula"),
    **MYSQL)

# ------------------------------------------------------------------ #
# 4. Funcionamiento
# ------------------------------------------------------------------ #
# Un solo renglón por tema: estado del scraping, qué archivos ya se cargaron
dato = Table(
    "dato", metadata,
    Column("clave", String(50), primary_key=True),
    Column("valor", JSON),
    **MYSQL)

# Contraseñas equivocadas por email, para frenar a quien las prueba de a miles
intento = Table(
    "intento", metadata,
    Column("email", String(254), primary_key=True),
    Column("cantidad", Integer, nullable=False),
    Column("desde", String(40), nullable=False),
    **MYSQL)
