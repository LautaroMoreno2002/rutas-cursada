"""Punto de entrada para publicarla: uvicorn app:app (Vercel lo encuentra solo por el nombre)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from api.main import app  # noqa: E402, F401
