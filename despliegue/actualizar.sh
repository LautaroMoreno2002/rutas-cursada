#!/usr/bin/env bash
# Trae la última versión del repo y reinicia:  bash despliegue/actualizar.sh
set -euo pipefail
cd "$(dirname "$0")/.."
NOMBRE="${NOMBRE:-rutas-cursada}"
git pull --ff-only
.venv/bin/pip install -q --disable-pip-version-check -r requirements.txt
sudo systemctl restart "$NOMBRE"
PUERTO="$(sed -n 's/^ExecStart=.*--port \([0-9]*\).*/\1/p' "/etc/systemd/system/$NOMBRE.service")"
bash despliegue/esperar.sh "$PUERTO" || { echo "No arrancó: journalctl -u $NOMBRE -n 50 --no-pager" >&2; exit 1; }
echo "Actualizado y funcionando."
