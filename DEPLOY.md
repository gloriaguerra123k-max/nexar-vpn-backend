# Desplegar el backend de NexarVPN

La app (tu móvil) **no conecta sola**: necesita este backend corriendo en un
servidor siempre encendido. El backend es un relay TCP sobre WebSocket; sin
root, sin TUN. Una vez arriba, te da una URL `wss://...` que ponés en la app.

Elegí un camino. Los tres terminan igual: una URL `wss://TU-DOMINIO:443`.

---

## Camino A — Fly.io (recomendado, ~5 min)

Fly te da `https://<app>.fly.dev` con TLS válido y enruta 443 → tu contenedor.
Necesitás cuenta en fly.io y tener `flyctl` instalado.

```bash
# 1) descomprimí nexar-backend-deploy.zip y entrá a la carpeta
unzip nexar-backend-deploy.zip
cd nexar-backend-deploy

# 2) cambiá el nombre de la app en fly.toml (app = "...") a algo único tuyo,
#    p.ej.  nexar-vpn-juan   (Fly no permite dos apps con el mismo nombre)

# 3) logueate y desplegá
fly auth login
fly deploy          # crea la app la primera vez y la sube

# 4) anotá la URL que devuelve, p.ej.  https://nexar-vpn-juan.fly.dev
```

En la app → servidor **Tipo `ws`**:
- Host = `nexar-vpn-juan.fly.dev`
- Puerto = `443`
- SNI TLS = `nexar-vpn-juan.fly.dev`
- Host HTTP = `nexar-vpn-juan.fly.dev`  (SNI = Host → sin fronting, no hace falta)
- path = `/`

> Fly pide método de pago, pero para una app chiquita el costo es cents/mes.
> `auto_stop_machines=false` la deja siempre arriba.

---

## Camino B — Render.com (sin instalar CLI)

1. Subí esta carpeta a un repo de GitHub.
2. Render → **New → Web Service** → conectá el repo.
3. **Runtime:** Docker (detecta el `Dockerfile` solo).
4. Render te da `https://<tu-servicio>.onrender.com` con TLS.
5. En la app, misma config que el Camino A pero con el dominio de Render.

> El tier gratuito de Render duerme tras 15 min sin tráfico; para una VPN
> conviene el tier de pago (~$7/mes, siempre arriba). Para probar basta el free.

---

## Camino C — VPS propio (Hetzner, DigitalOcean, tu home server)

```bash
ssh root@tu-vps
apt-get update && apt-get install -y python3 python3-pip
pip3 install --break-system-packages websockets   # o usá un venv

# Copiá ws-vpn-backend.py al VPS y arrancalo (WS plano en 8765):
python3 ws-vpn-backend.py --host 127.0.0.1 --port 8765
```

Para que el móvil llegue por :443 con TLS válido, poné **Cloudflare** por delante
(gratis): registro DNS tipo A `tu-host` → IP del VPS, modo naranja (proxied),
WebSocket habilitado. La app entonces usa:

- Host = `tu-host.tudominio` · Puerto `443`
- SNI TLS = `tu-host.tudominio` · Host HTTP = `tu-host.tudominio` · path = `/`

Si querés **domain fronting** (SNI ≠ Host), los dos dominios deben estar bajo tu
misma cuenta de Cloudflare; el SNI es el "frente" y el Host es tu backend.
Cloudflare bloquea el fronting entre cuentas distintas desde 2018.

---

## Verificar que el backend responde

Desde cualquier máquina con `curl` (debe dar 426/400, no conexión rechazada):

```bash
curl -i https://TU-DOMINIO/      # 426 Upgrade Required = bien, el WS está vivo
```

## Si no conecta en el móvil

Abrí la app → **Ver diagnóstico**. Vas a ver línea por línea:
`TCP → TLS/upgrade (KEXINIT) → SOCKS`. Si se muere en TLS/upgrade, el backend no
está arriba o la URL/cert está mal. Si llega a SOCKS pero no hay tráfico, el
backend responde pero no puede salir a internet (firewall del VPS). Pasame ese
texto y te digo dónde está el problema.
