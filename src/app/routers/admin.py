"""Carga de datos scrapeados. Requiere el header X-Admin-Token = ADMIN_TOKEN."""
import json
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..auth import solo_admin
from ..database import get_db
from ..models import Semestre
from ..services.importador import importar_carreras, importar_oferta, vincular_materias_actividades

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(solo_admin)])


async def _json(archivo: UploadFile):
    try:
        return json.loads((await archivo.read()).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise HTTPException(400, f"JSON inválido: {e}")


@router.post("/carreras/importar")
async def importar_carreras_endpoint(archivo: UploadFile = File(...), db: Session = Depends(get_db)):
    """Sube el carreras.json generado por extractor_carreras.py."""
    data = await _json(archivo)
    if not isinstance(data, list):
        raise HTTPException(400, "Se esperaba una lista de carreras")
    return importar_carreras(db, data)


@router.post("/oferta/importar")
async def importar_oferta_endpoint(
    archivo: UploadFile = File(..., description="PDF de comisiones o periodo_con_materias.json"),
    anio: int | None = Form(default=None),
    semestre: int | None = Form(default=None),
    url_pdf: str | None = Form(default=None),
    db: Session = Depends(get_db),
):
    """Importa (o reimporta) la oferta de un semestre, desde el PDF original o desde el JSON.
    Si no se indican año y semestre, se deducen del nombre del PDF o de url_pdf."""
    nombre = archivo.filename or ""
    if nombre.lower().endswith(".pdf"):
        from scrapper.extractor_periodo import detectar_anio_semestre, pdf_a_filas
        from scrapper.leer_periodo import leer_periodo_desde_filas

        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "periodo.pdf"
            ruta.write_bytes(await archivo.read())
            data, _ = leer_periodo_desde_filas(pdf_a_filas(ruta))
        if not (anio and semestre):
            a, s = detectar_anio_semestre(url_pdf or nombre)
            anio, semestre = anio or a, semestre or s
    else:
        data = await _json(archivo)
    try:
        return importar_oferta(db, data, anio, semestre, url_pdf)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/vincular")
def vincular(db: Session = Depends(get_db)):
    """Vuelve a vincular materias del plan con actividades de la oferta (materia_actividad)."""
    nuevos = vincular_materias_actividades(db)
    db.commit()
    return {"vinculos_nuevos": nuevos}


@router.delete("/semestres/{semestre_id}", status_code=204)
def borrar_semestre(semestre_id: int, db: Session = Depends(get_db)):
    semestre = db.get(Semestre, semestre_id)
    if semestre is None:
        raise HTTPException(404, "Semestre no encontrado")
    db.delete(semestre)
    db.commit()
