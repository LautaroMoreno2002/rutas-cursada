"""Guardado en archivos JSON (sin base de datos).

* Escritura atómica: se escribe un temporal y se reemplaza, así un corte
  a mitad de camino nunca deja un JSON roto.
* Un lock por archivo evita que dos pedidos simultáneos se pisen.
* `leer_cacheado` recarga el archivo solo si cambió en disco (por ejemplo,
  después de correr un script de scraping).
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable

_locks: dict[Path, threading.RLock] = defaultdict(threading.RLock)
_cache: dict[tuple[Path, str], tuple[float, Any]] = {}


def lock(ruta: Path) -> threading.RLock:
    return _locks[Path(ruta).resolve()]


def leer(ruta: Path, defecto: Any = None) -> Any:
    ruta = Path(ruta)
    if not ruta.exists():
        return defecto
    with lock(ruta), open(ruta, encoding="utf-8") as f:
        return json.load(f)


def escribir(ruta: Path, datos: Any) -> None:
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with lock(ruta):
        fd, tmp = tempfile.mkstemp(dir=ruta.parent, prefix=f".{ruta.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(datos, f, ensure_ascii=False, indent=2, default=str)
            os.replace(tmp, ruta)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise


def actualizar(ruta: Path, funcion: Callable[[Any], Any], defecto: Any = None) -> Any:
    """Lee, modifica y guarda dentro del mismo lock. `funcion` recibe los datos
    actuales y devuelve los nuevos."""
    with lock(ruta):
        nuevos = funcion(leer(ruta, defecto))
        escribir(ruta, nuevos)
        return nuevos


def leer_cacheado(ruta: Path, transformar: Callable[[Any], Any], nombre: str = "", defecto: Any = None) -> Any:
    """Devuelve `transformar(json)` y lo recalcula solo si el archivo cambió."""
    ruta = Path(ruta)
    mtime = ruta.stat().st_mtime if ruta.exists() else -1.0
    clave = (ruta.resolve(), nombre)
    guardado = _cache.get(clave)
    if guardado and guardado[0] == mtime:
        return guardado[1]
    valor = transformar(leer(ruta, defecto))
    _cache[clave] = (mtime, valor)
    return valor


def limpiar_cache() -> None:
    _cache.clear()
