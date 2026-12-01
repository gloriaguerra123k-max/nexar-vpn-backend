#!/usr/bin/env bash
# Camino "tengo una PC encendida": levanta el backend en localhost y le pone
# un túnel público de Cloudflare por delante (gratis, sin IP pública, sin
# abrir puertos). La app se conecta al https://*.trycloudflare.com que sale.
#
# Requisitos en esa PC: python3, pip, y cloudflared.
#   - pip install websockets
#   - cloudflared:  https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/
set -euo pipefail
cd "$(dirname "$0")"

python3 - <<'PY'
import sys
try:
    import websockets  # noqa
except ImportError:
    sys.exit("Falta 'websockets'. Instalá con:  pip install websockets")
PY

if ! command -v cloudflared >/dev/null 2>&1; then
    echo "Falta 'cloudflared'. Instalalo desde:" >&2
    echo "  https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/" >&2
    exit 1
fi

# Backend en localhost (WS plano); cloudflared termina TLS en el borde.
python3 ws-vpn-backend.py --host 127.0.0.1 --port 8765 &
BACKEND_PID=$!
cleanup() { kill "$BACKEND_PID" 2>/dev/null || true; }
trap cleanup EXIT INT TERM

sleep 1
echo "Backend arriba en ws://127.0.0.1:8765 — arrancando túnel de Cloudflare..."
echo "Anotá la URL  https://xxxx.trycloudflare.com  que aparece abajo y usala en la app"
echo "(Host=xxxx.trycloudflare.com  Puerto=443  SNI=ídem  Host HTTP=ídem  path=/)"
echo "---------------------------------------------------------------------------"
exec cloudflared tunnel --url http://localhost:8765
