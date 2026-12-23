#!/usr/bin/env bash
# Espera hasta 60 segundos a que la API responda en ese puerto
for _ in $(seq 60); do
    python3 - "${1:-8000}" <<'PY' && exit 0
import sys, urllib.request
abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
try:
    abrir(f"http://127.0.0.1:{sys.argv[1]}/estado", timeout=3).read()
except OSError:
    sys.exit(1)
PY
    sleep 1
done
exit 1
