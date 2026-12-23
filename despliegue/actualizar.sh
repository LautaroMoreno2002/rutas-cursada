#!/usr/bin/env bash
# Trae la última versión del repo y reinicia:  bash despliegue/actualizar.sh
set -euo pipefail
cd "$(dirname "$0")/.."
git pull --ff-only
.venv/bin/pip install -q --disable-pip-version-check -r requirements.txt
bash despliegue/reiniciar.sh
echo "Actualizado y funcionando."
