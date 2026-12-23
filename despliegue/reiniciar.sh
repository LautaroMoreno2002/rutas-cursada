#!/usr/bin/env bash
# Reinicia el servicio y espera a que responda:  bash despliegue/reiniciar.sh
set -euo pipefail
cd "$(dirname "$0")/.."
NOMBRE="${NOMBRE:-rutas-cursada}"
sudo systemctl restart "$NOMBRE"
PUERTO="$(sed -n 's/^ExecStart=.*--port \([0-9]*\).*/\1/p' "/etc/systemd/system/$NOMBRE.service")"
bash despliegue/esperar.sh "$PUERTO" || { echo "No arrancó: journalctl -u $NOMBRE -n 50 --no-pager" >&2; exit 1; }
