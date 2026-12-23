#!/usr/bin/env bash
# Envío de emails, para el código de "Olvidé mi contraseña":
#
#     bash despliegue/correo.sh                      pregunta los datos, manda una prueba, los guarda y reinicia
#     bash despliegue/correo.sh prueba yo@mail.com   manda una prueba con lo que ya está configurado
set -euo pipefail
cd "$(dirname "$0")/.."
.venv/bin/python src/api/correo.py "$@"
[ $# -eq 0 ] || exit 0
bash despliegue/reiniciar.sh
echo "Listo: \"Olvidé mi contraseña\" ya manda el código por email."
