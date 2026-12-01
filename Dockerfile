# Backend WSS de NexarVPN — imagen lista para Fly.io / Render / cualquier VPS.
FROM python:3.12-slim

WORKDIR /app

# Sin compilación de C: websockets trae wheels para Linux.
RUN pip install --no-cache-dir websockets==12.0

COPY ws-vpn-backend.py /app/ws-vpn-backend.py

# La plataforma inyecta PORT y enruta 443 (TLS, terminado en el edge) -> PORT.
# Bind en 0.0.0.0 para que el balanceador del cloud pueda alcanzarlo.
ENV HOST=0.0.0.0
EXPOSE 8765

CMD ["python3", "/app/ws-vpn-backend.py"]
