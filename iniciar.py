"""
Levanta todo en esta computadora y abre la web en el navegador:

    python iniciar.py

Se corta con Ctrl + C.
"""
import json
import os
import sys
import threading
import time
import webbrowser
from importlib.util import find_spec
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

RAIZ = Path(__file__).resolve().parent
PUERTO = int(os.getenv("PORT") or 8000)
WEB = f"http://localhost:{PUERTO}"

abrir = build_opener(ProxyHandler({})).open     # sin proxy: es esta misma computadora


def api_lista() -> bool:
    try:
        with abrir(f"http://127.0.0.1:{PUERTO}/estado", timeout=2) as r:
            return "carreras" in json.load(r)
    except (OSError, ValueError):
        return False


def abrir_web():
    print(f"\n  Web: {WEB}\n  Si no se abre sola, abrí esa dirección en el navegador.\n", flush=True)
    webbrowser.open(WEB)


def esperar_y_abrir():
    for _ in range(120):
        if api_lista():
            return abrir_web()
        time.sleep(0.5)
    print("La API no respondió: revisá el error de arriba.", flush=True)


def main():
    os.chdir(RAIZ)
    if api_lista():
        print("Ya estaba levantada.")
        return abrir_web()
    faltan = [m for m in ("fastapi", "uvicorn", "email_validator", "openpyxl", "dotenv", "sqlalchemy")
              if not find_spec(m)]
    if faltan:
        sys.exit(f"Faltan dependencias ({', '.join(faltan)}). Corré:\n\n    python -m pip install -r requirements.txt\n")
    import uvicorn
    threading.Thread(target=esperar_y_abrir, daemon=True).start()
    uvicorn.run("app:app", port=PUERTO, reload=True, reload_dirs=["src"])


if __name__ == "__main__":
    main()
