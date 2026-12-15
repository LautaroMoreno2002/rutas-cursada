"""Modelos SQLAlchemy que mapean las tablas de src/db/sql/ (PostgreSQL / Supabase).

En PostgreSQL las tablas se crean con los scripts SQL (python src/db/db.py): estos
modelos NO las crean, sólo las usan. Con SQLite (modo demo, sin base configurada)
sí se crean con Base.metadata.create_all.

Ver el DER y la explicación de cada tabla en src/db/README.md.
"""
from datetime import date, datetime, time, timezone

from sqlalchemy import (
    JSON, Boolean, Date, DateTime, Enum, ForeignKey, Integer, Numeric, SmallInteger, String,
    Text, Time,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

DIAS = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
# Tipo ENUM public.dia_semana (01_tablas.sql); create_type=False: lo crea el script
DiaSemana = Enum(*DIAS, name="dia_semana", create_type=False, native_enum=True)
JSONB_O_JSON = JSON().with_variant(JSONB(), "postgresql")


def ahora() -> datetime:
    return datetime.now(timezone.utc)


# ============================================================
# BLOQUE 1 · CARRERAS Y PLANES DE ESTUDIO
# ============================================================

class Carrera(Base):
    __tablename__ = "carrera"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(150), unique=True)
    url: Mapped[str] = mapped_column(String(255), unique=True)
    duracion: Mapped[str | None] = mapped_column(String(30))
    titulo_oficial: Mapped[str | None] = mapped_column(String(200))
    modalidad: Mapped[str | None] = mapped_column(String(30))

    ambitos: Mapped[list["CarreraAmbito"]] = relationship(
        cascade="all, delete-orphan", order_by="CarreraAmbito.orden", passive_deletes=True)
    planes: Mapped[list["PlanEstudios"]] = relationship(
        back_populates="carrera", cascade="all, delete-orphan", passive_deletes=True)

    @property
    def plan_vigente(self) -> "PlanEstudios | None":
        return next((p for p in self.planes if p.vigente), None)


class CarreraAmbito(Base):
    __tablename__ = "carrera_ambito"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    carrera_id: Mapped[int] = mapped_column(ForeignKey("carrera.id", ondelete="CASCADE"))
    orden: Mapped[int] = mapped_column(SmallInteger)
    descripcion: Mapped[str] = mapped_column(Text)


class PlanEstudios(Base):
    __tablename__ = "plan_estudios"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    carrera_id: Mapped[int] = mapped_column(ForeignKey("carrera.id", ondelete="CASCADE"))
    resolucion: Mapped[str | None] = mapped_column(String(100))
    resolucion_url: Mapped[str | None] = mapped_column(String(500))
    anio: Mapped[int | None] = mapped_column(SmallInteger)
    carga_horaria_total: Mapped[int | None] = mapped_column(SmallInteger)
    cantidad_asignaturas: Mapped[int | None] = mapped_column(SmallInteger)
    vigente: Mapped[bool] = mapped_column(Boolean, default=True)

    carrera: Mapped[Carrera] = relationship(back_populates="planes")
    materias: Mapped[list["Materia"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan", order_by="Materia.orden", passive_deletes=True)
    itinerarios: Mapped[list["Itinerario"]] = relationship(
        cascade="all, delete-orphan", order_by="Itinerario.semestre_inicio", passive_deletes=True)


class Materia(Base):
    """Una materia tal como figura en UN plan de estudios."""
    __tablename__ = "materia"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_estudios_id: Mapped[int] = mapped_column(ForeignKey("plan_estudios.id", ondelete="CASCADE"))
    nombre: Mapped[str] = mapped_column(String(200))
    orden: Mapped[int] = mapped_column(SmallInteger)
    regimen: Mapped[str | None] = mapped_column(String(20))
    carga_horaria_semanal: Mapped[int | None] = mapped_column(SmallInteger)
    carga_horaria_total: Mapped[int | None] = mapped_column(SmallInteger)
    requisito_adicional: Mapped[str | None] = mapped_column(String(255))

    plan: Mapped[PlanEstudios] = relationship(back_populates="materias")
    correlativas: Mapped[list["Correlativa"]] = relationship(
        foreign_keys="Correlativa.materia_id", cascade="all, delete-orphan", passive_deletes=True)
    actividades: Mapped[list["Actividad"]] = relationship(secondary="materia_actividad", viewonly=True)

    @property
    def es_anual(self) -> bool:
        return bool(self.regimen and "anual" in self.regimen.lower())


class Correlativa(Base):
    """Para cursar materia_id hay que tener correlativa_id."""
    __tablename__ = "correlativa"
    materia_id: Mapped[int] = mapped_column(ForeignKey("materia.id", ondelete="CASCADE"), primary_key=True)
    correlativa_id: Mapped[int] = mapped_column(ForeignKey("materia.id", ondelete="CASCADE"), primary_key=True)


class Itinerario(Base):
    __tablename__ = "itinerario"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_estudios_id: Mapped[int] = mapped_column(ForeignKey("plan_estudios.id", ondelete="CASCADE"))
    titulo: Mapped[str] = mapped_column(String(200))
    semestre_inicio: Mapped[int] = mapped_column(SmallInteger)
    semestres: Mapped[list["ItinerarioSemestre"]] = relationship(
        cascade="all, delete-orphan", order_by="ItinerarioSemestre.orden", passive_deletes=True)


class ItinerarioSemestre(Base):
    __tablename__ = "itinerario_semestre"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    itinerario_id: Mapped[int] = mapped_column(ForeignKey("itinerario.id", ondelete="CASCADE"))
    orden: Mapped[int] = mapped_column(SmallInteger)
    anio: Mapped[int] = mapped_column(SmallInteger)
    semestre: Mapped[int] = mapped_column(SmallInteger)
    materias: Mapped[list["ItinerarioMateria"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)


class ItinerarioMateria(Base):
    __tablename__ = "itinerario_materia"
    itinerario_semestre_id: Mapped[int] = mapped_column(
        ForeignKey("itinerario_semestre.id", ondelete="CASCADE"), primary_key=True)
    materia_id: Mapped[int] = mapped_column(ForeignKey("materia.id", ondelete="CASCADE"), primary_key=True)


# ============================================================
# BLOQUE 2 · OFERTA POR SEMESTRE
# ============================================================

class Actividad(Base):
    """Catálogo de actividades con el código de la universidad (A0452)."""
    __tablename__ = "actividad"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo: Mapped[str] = mapped_column(String(10), unique=True)
    nombre: Mapped[str] = mapped_column(String(255))


class MateriaActividad(Base):
    """Puente entre los bloques: qué actividad(es) cumplen una materia del plan."""
    __tablename__ = "materia_actividad"
    materia_id: Mapped[int] = mapped_column(ForeignKey("materia.id", ondelete="CASCADE"), primary_key=True)
    actividad_id: Mapped[int] = mapped_column(ForeignKey("actividad.id", ondelete="CASCADE"), primary_key=True)


class Semestre(Base):
    """Semestre lectivo del calendario (2026 · 2) con su oferta de comisiones."""
    __tablename__ = "semestre"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    anio: Mapped[int] = mapped_column(SmallInteger)
    numero: Mapped[int] = mapped_column(SmallInteger)
    fecha_inicio: Mapped[date | None] = mapped_column(Date)
    fecha_fin: Mapped[date | None] = mapped_column(Date)
    url_pdf: Mapped[str | None] = mapped_column(String(500))
    fecha_extraccion: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)

    comisiones: Mapped[list["Comision"]] = relationship(
        back_populates="semestre", cascade="all, delete-orphan", passive_deletes=True)

    @property
    def nombre(self) -> str:
        return f"{self.numero}° semestre {self.anio}"


class Comision(Base):
    __tablename__ = "comision"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    semestre_id: Mapped[int] = mapped_column(ForeignKey("semestre.id", ondelete="CASCADE"))
    actividad_id: Mapped[int] = mapped_column(ForeignKey("actividad.id", ondelete="RESTRICT"))
    nombre: Mapped[str] = mapped_column(String(30))
    instancia: Mapped[str | None] = mapped_column(String(40))

    semestre: Mapped[Semestre] = relationship(back_populates="comisiones")
    actividad: Mapped[Actividad] = relationship(lazy="joined")
    docentes: Mapped[list["Docente"]] = relationship(secondary="comision_docente", lazy="selectin")
    horarios: Mapped[list["Horario"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", passive_deletes=True,
        order_by="(Horario.dia, Horario.hora_inicio)")


class Docente(Base):
    __tablename__ = "docente"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), unique=True)


class ComisionDocente(Base):
    __tablename__ = "comision_docente"
    comision_id: Mapped[int] = mapped_column(ForeignKey("comision.id", ondelete="CASCADE"), primary_key=True)
    docente_id: Mapped[int] = mapped_column(ForeignKey("docente.id", ondelete="RESTRICT"), primary_key=True)


class Edificio(Base):
    __tablename__ = "edificio"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(60), unique=True)


class Aula(Base):
    __tablename__ = "aula"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(60), unique=True)
    edificio_id: Mapped[int | None] = mapped_column(ForeignKey("edificio.id", ondelete="RESTRICT"))
    edificio: Mapped[Edificio | None] = relationship(lazy="joined")


class TipoClase(Base):
    __tablename__ = "tipo_clase"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(40), unique=True)


class Horario(Base):
    """Una fila del PDF: un día y horario de una comisión en un aula."""
    __tablename__ = "horario"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    comision_id: Mapped[int] = mapped_column(ForeignKey("comision.id", ondelete="CASCADE"))
    dia: Mapped[str | None] = mapped_column(DiaSemana)
    hora_inicio: Mapped[time | None] = mapped_column(Time)
    hora_fin: Mapped[time | None] = mapped_column(Time)
    tipo_clase_id: Mapped[int | None] = mapped_column(ForeignKey("tipo_clase.id", ondelete="RESTRICT"))
    aula_id: Mapped[int | None] = mapped_column(ForeignKey("aula.id", ondelete="RESTRICT"))
    fecha_inicio: Mapped[date | None] = mapped_column(Date)
    fecha_fin: Mapped[date | None] = mapped_column(Date)
    compartido_con: Mapped[str | None] = mapped_column(String(255))

    tipo_clase: Mapped[TipoClase | None] = relationship(lazy="joined")
    aula: Mapped[Aula | None] = relationship(lazy="joined")

    @property
    def dia_numero(self) -> int | None:
        return DIAS.index(self.dia) + 1 if self.dia else None

    @property
    def desde(self) -> int | None:
        return self.hora_inicio.hour * 60 + self.hora_inicio.minute if self.hora_inicio else None

    @property
    def hasta(self) -> int | None:
        return self.hora_fin.hour * 60 + self.hora_fin.minute if self.hora_fin else None


# ============================================================
# BLOQUE 3 · ALUMNOS (05_alumnos.sql)
# ============================================================

ESTADOS_MATERIA = ("cursando", "aprobada")  # "pendiente" = sin fila


class Alumno(Base):
    __tablename__ = "alumno"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(190), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    carrera_id: Mapped[int | None] = mapped_column(ForeignKey("carrera.id", ondelete="SET NULL"))
    preferencias: Mapped[dict | None] = mapped_column(JSONB_O_JSON)
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)

    carrera: Mapped[Carrera | None] = relationship()
    materias: Mapped[list["AlumnoMateria"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)


class AlumnoMateria(Base):
    __tablename__ = "alumno_materia"
    alumno_id: Mapped[int] = mapped_column(ForeignKey("alumno.id", ondelete="CASCADE"), primary_key=True)
    materia_id: Mapped[int] = mapped_column(ForeignKey("materia.id", ondelete="CASCADE"), primary_key=True)
    estado: Mapped[str] = mapped_column(String(10))
    nota: Mapped[float | None] = mapped_column(Numeric(4, 2, asdecimal=False))
    comision_id: Mapped[int | None] = mapped_column(ForeignKey("comision.id", ondelete="SET NULL"))
    actualizado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora, onupdate=ahora)

    comision: Mapped[Comision | None] = relationship()
