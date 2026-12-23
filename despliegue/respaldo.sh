#!/usr/bin/env bash
# Copia toda la base a un archivo y conserva los últimos 14:  bash despliegue/respaldo.sh [carpeta]
# Sirve para cualquier base: el respaldo es siempre un archivo SQLite. Se restaura con src/db/db.py copiar (ver DESPLIEGUE.md).
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
CARPETA="${1:-$HOME/respaldos-rutas}"
mkdir -p "$CARPETA"
ARCHIVO="$CARPETA/rutas-$(date +%F-%H%M%S).db"
.venv/bin/python src/db/db.py copiar "sqlite:///$ARCHIVO" >/dev/null
find "$CARPETA" -maxdepth 1 -name 'rutas-*.db' -printf '%f\n' | sort -r | tail -n +15 | while read -r viejo; do rm -- "$CARPETA/$viejo"; done
echo "Respaldo: $ARCHIVO"
