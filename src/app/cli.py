"""Comandos de administración. Se ejecutan desde la raíz del proyecto:

    python src/manage.py importar-carreras data/carreras.json
    python src/manage.py importar-oferta data/periodo_con_materias.json [--anio 2027 --semestre 1]
    python src/manage.py vincular            # recalcula materia_actividad
    python src/manage.py demo                # carga los datos de demostración
    python src/manage.py estado              # qué hay cargado en la base

La base en PostgreSQL / Supabase se crea antes con:  python src/db/db.py
Sin DATABASE_URL se usa SQLite (data/rutas_cursada.db) y las tablas se crean solas.
"""
import argparse
import json
from pathlib import Path

from sqlalchemy import func, select

from .database import SessionLocal, engine, preparar_base
from .models import Alumno, Carrera, Comision, Materia, MateriaActividad, Semestre
from .services.importador import (
    cargar_json, cargar_meta, importar_carreras, importar_oferta, vincular_materias_actividades,
)

DEMO = Path(__file__).resolve().parent.parent / "data" / "demo"


def _mostrar(resumen: dict):
    corto = {k: (v if not isinstance(v, list) else (v[:8] + ["..."] if len(v) > 8 else v)) for k, v in resumen.items()}
    print(json.dumps(corto, ensure_ascii=False, indent=2))


def main(argv=None):
    p = argparse.ArgumentParser(prog="python src/manage.py", description="Administración de rutas-cursada")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("importar-carreras", help="carga carreras.json (extractor_carreras.py)")
    c.add_argument("archivo")
    o = sub.add_parser("importar-oferta", help="carga periodo_con_materias.json (leer_periodo.py)")
    o.add_argument("archivo")
    o.add_argument("--anio", type=int)
    o.add_argument("--semestre", type=int, choices=[1, 2])
    o.add_argument("--url-pdf")
    sub.add_parser("vincular", help="vincula materias del plan con actividades de la oferta")
    sub.add_parser("demo", help="carga los datos de demostración (no son reales)")
    sub.add_parser("estado", help="muestra qué hay cargado")
    args = p.parse_args(argv)

    preparar_base()
    print(f"Base: {engine.url.render_as_string(hide_password=True)}")
    with SessionLocal() as db:
        if args.cmd == "importar-carreras":
            _mostrar(importar_carreras(db, cargar_json(args.archivo)))
        elif args.cmd == "importar-oferta":
            meta = cargar_meta(args.archivo)
            _mostrar(importar_oferta(
                db, cargar_json(args.archivo),
                anio=args.anio or meta.get("anio"),
                numero=args.semestre or meta.get("numero"),
                url_pdf=args.url_pdf or meta.get("url_pdf"),
            ))
        elif args.cmd == "vincular":
            print(f"{vincular_materias_actividades(db)} vínculos nuevos")
            db.commit()
        elif args.cmd == "demo":
            _mostrar(importar_carreras(db, cargar_json(DEMO / "carreras.json")))
            for f in sorted(DEMO.glob("periodo_*.json")):
                _mostrar(importar_oferta(db, cargar_json(f)))
        elif args.cmd == "estado":
            contar = lambda m: db.scalar(select(func.count()).select_from(m))  # noqa: E731
            print(f"Carreras: {contar(Carrera)}  Materias: {contar(Materia)}  "
                  f"Vínculos materia-actividad: {contar(MateriaActividad)}  Alumnos: {contar(Alumno)}")
            for s in db.scalars(select(Semestre).order_by(Semestre.anio, Semestre.numero)):
                n = db.scalar(select(func.count()).select_from(Comision).where(Comision.semestre_id == s.id))
                print(f"  {s.nombre}: {n} comisiones (extraído {s.fecha_extraccion:%d/%m/%Y})")


if __name__ == "__main__":
    main()
