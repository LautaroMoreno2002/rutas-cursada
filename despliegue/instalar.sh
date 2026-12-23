#!/usr/bin/env bash
# Instala Rutas de Cursada en un servidor Ubuntu/Debian. Se corre desde la carpeta del repo, con tu usuario (no root):
#
#     bash despliegue/instalar.sh mi-subdominio.duckdns.org
#
# Se puede repetir sin problema: lo que ya está hecho no se toca. No modifica los otros sitios del servidor.
# Variables opcionales: PUERTO (8000), NOMBRE (rutas-cursada)
set -euo pipefail

DOMINIO="${1:-}"
PUERTO="${PUERTO:-8000}"
NOMBRE="${NOMBRE:-rutas-cursada}"
BASE="${NOMBRE//-/_}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
SERVICIO="/etc/systemd/system/$NOMBRE.service"
CADDYFILE=/etc/caddy/Caddyfile

paso() { printf '\n==> %s\n' "$*"; }
error() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -ne 0 ] || error "corrélo con tu usuario, sin sudo (lo pide solo cuando hace falta)"
[[ "$DOMINIO" =~ ^[a-z0-9-]+(\.[a-z0-9-]+)+$ ]] || error "falta el dominio. Ejemplo: bash despliegue/instalar.sh mi-subdominio.duckdns.org"
cd "$REPO"

if [ ! -f "$SERVICIO" ] && ss -Hltn "sport = :$PUERTO" | grep -q .; then
    error "el puerto $PUERTO ya lo usa otro programa. Elegí otro: PUERTO=8010 bash despliegue/instalar.sh $DOMINIO"
fi

paso "Dependencias"
python3 -c 'import ensurepip' 2>/dev/null || { sudo apt-get update -qq; sudo apt-get install -y -qq python3-venv; }
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/pip install -q --disable-pip-version-check -r requirements.txt

if [ -f .env ] && grep -q '^DATABASE_URL=' .env; then
    paso "El .env ya existe: se usa como está"
else
    [ ! -f .env ] || error "hay un .env sin DATABASE_URL: agregale esa línea (ver .env.example) y volvé a correr esto"
    URL=""
    if command -v mysql >/dev/null; then
        paso "Base y usuario de MySQL: $BASE"
        CLAVE="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
        sudo mysql <<SQL
CREATE DATABASE IF NOT EXISTS \`$BASE\` CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
CREATE USER IF NOT EXISTS '$BASE'@'localhost', '$BASE'@'127.0.0.1';
ALTER USER '$BASE'@'localhost' IDENTIFIED BY '$CLAVE', '$BASE'@'127.0.0.1' IDENTIFIED BY '$CLAVE';
GRANT ALL PRIVILEGES ON \`$BASE\`.* TO '$BASE'@'localhost', '$BASE'@'127.0.0.1';
SQL
        URL="mysql://$BASE:$CLAVE@127.0.0.1:3306/$BASE"
    else
        paso "No hay MySQL: se usa SQLite (src/data/rutas.db)"
    fi
    ( umask 077
      sed -e "s|^DATABASE_URL=.*|DATABASE_URL=$URL|" \
          -e "s|^ADMIN_TOKEN=.*|ADMIN_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')|" .env.example > .env )
fi

paso "Tablas y datos"
.venv/bin/python src/db/db.py

paso "Servicio $NOMBRE (puerto $PUERTO, solo accesible desde el propio servidor)"
sudo tee "$SERVICIO" >/dev/null <<UNIT
[Unit]
Description=Rutas de Cursada UNGS
After=network.target mysql.service

[Service]
User=$(id -un)
WorkingDirectory=$REPO
ExecStart=$REPO/.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port $PUERTO
Restart=always
RestartSec=3
MemoryMax=350M

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable -q "$NOMBRE"
sudo systemctl restart "$NOMBRE"
bash despliegue/esperar.sh "$PUERTO" || error "no arrancó. Mirá el motivo con: journalctl -u $NOMBRE -n 50 --no-pager"

if ! command -v caddy >/dev/null; then
    paso "No está Caddy: apuntá tu servidor web a http://127.0.0.1:$PUERTO"
elif grep -qE "(^|[[:space:],/])${DOMINIO//./\\.}([[:space:],:{]|$)" "$CADDYFILE"; then
    paso "El dominio ya está en $CADDYFILE"
else
    COPIA="$CADDYFILE.antes-de-$NOMBRE"
    paso "Se agrega $DOMINIO a Caddy (copia del archivo anterior: $COPIA)"
    sudo cp -p "$CADDYFILE" "$COPIA"
    printf '\n%s {\n\treverse_proxy 127.0.0.1:%s\n}\n' "$DOMINIO" "$PUERTO" | sudo tee -a "$CADDYFILE" >/dev/null
    if ! sudo caddy validate --config "$CADDYFILE" --adapter caddyfile >/dev/null 2>&1 || ! sudo systemctl reload caddy; then
        sudo cp -p "$COPIA" "$CADDYFILE"
        sudo systemctl reload caddy || true
        error "Caddy no aceptó el cambio: se dejó el archivo como estaba"
    fi
fi

paso "Listo: https://$DOMINIO"
echo "La primera vez el certificado puede tardar un minuto. Para mandar emails, completá SMTP_* en $REPO/.env y corré: sudo systemctl restart $NOMBRE"
