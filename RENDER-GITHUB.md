# Camino GitHub → Render (desde el teléfono, sin PC)

Todo se hace desde el navegador del móvil. Render construye el Dockerfile,
termina TLS en el borde (:443) y reenvía como WS plano a tu contenedor. La app
se conecta a `wss://<tu-servicio>.onrender.com:443`.

Necesitás el bundle **nexar-backend-deploy.zip** y cuenta de GitHub + Render
(gratis, Render se loguea con tu GitHub).

---

## 1) Descomprimí el bundle

Con cualquier extractor (Files de Android, ZArchiver, etc.) abrí
`nexar-backend-deploy.zip`. Adentro hay una carpeta `nexar-backend-deploy/`
con 6 archivos:

```
ws-vpn-backend.py   Dockerfile   fly.toml   render.yaml
start-cloudflared.sh   DEPLOY.md
```

Vas a subir **solo estos 6 archivos** a GitHub (el `fly.toml`, el
`start-cloudflared.sh` y el `DEPLOY.md` no los usa Render, pero no estorban;
subilos igual para que el repo quede completo).

> IMPORTANTE: los archivos van sueltos en la **raíz del repo**, NO dentro de
> una subcarpeta. El `Dockerfile` hace `COPY ws-vpn-backend.py ...` y espera
> ese archivo al lado, en la raíz.

## 2) Creá el repo en GitHub

1. Abrí `github.com` en el navegador, logueate.
2. Tocá **+** (arriba a la derecha) → **New repository**.
3. Nombre: `nexar-vpn-backend`. Marcá **Public**. **No** tildes "Add a README".
4. **Create repository**.
5. En la pantalla vacía del repo, tocá el enlace **"uploading an existing file"**.
6. Elegí / arrastrá los 6 archivos (selector de archivos del teléfono, podés
   seleccionar varios). Quedan listados abajo.
7. **Commit changes**.

## 3) Conectá Render con el blueprint

1. Abrí `render.com` → **Sign up** (botón "GitHub", autoriza).
2. Dashboard → **New +** → **Blueprint**.
3. Seleccioná el grupo y el repo `nexar-vpn-backend`.
4. Render lee `render.yaml` y crea un web service `nexar-vpn-backend` (plan
   **Free**, runtime Docker, PORT=8765).
5. Tocá **Apply** / **Create Blueprint**.
6. Esperá el build (2–4 min; la primera vez descarga la imagen de Python).
   El estado pasa `Build in progress` → `Deploying` → **Live**.

Cuando esté **Live**, arriba del servicio vas a ver la URL pública:

```
https://nexar-vpn-backend.onrender.com
```

(A veces Render le agrega un sufijo aleatorio: `nexar-vpn-backend-abcd.onrender.com`.
Anotá la URL exacta.)

## 4) Verificá que el backend responde

En una pestaña del navegador abrí esa URL. El servidor WebSocket responde a un
GET normal con **426 Upgrade Required**. Si ves eso (o cualquier respuesta del
servidor, aunque sea una página rara) → **está vivo**. Si ves "no se puede
acceder al sitio" / timeout → todavía no levantó o la URL está mal.

## 5) Configurá la app NexarVPN

Abrí la app → servidor **"WSS Cloudflare · editar"** → **Editar**:

| Campo | Valor |
|---|---|
| Tipo | `ws` |
| Host | `nexar-vpn-backend.onrender.com` *(sin `https://`)* |
| Puerto | `443` |
| WSS · SNI TLS | `nexar-vpn-backend.onrender.com` |
| WSS · Host HTTP | `nexar-vpn-backend.onrender.com` |
| WSS · path | `/` |

Guardá. (SNI = Host → sin fronting; no hace falta.)

## 6) Conectá

Tocá **CONECTAR** → Android pide consentimiento VPN → permití.

⚠️ **Primer intento tras idle:** el Free tier de Render **duerme a los 15 min**
sin tráfico. Si estaba dormido, despertarlo toma ~30–50 s. La app espera 30 s,
así que el primer toque puede time-outear. **Si falla, esperá 20 s y volvé a
tocar CONECTAR** — ya despierto conecta al toque.

Estado: *Conectando…* → **Conectado**, con contadores de subida/bajada vivos.

## Si algo falla

- **Build falla en Render:** revisá que los 6 archivos estén en la raíz del
  repo (no en subcarpeta) y que `Dockerfile` + `render.yaml` existan. Render te
  muestra el log del build.
- **"Live" pero la app no conecta:** abrí la URL en el navegador primero (paso
  4). Si no da 426, no está realmente arriba.
- **Conecta pero no navega:** el backend responde pero no sale a internet — raro
  en Render (su red sale sin filtro). Pasame el **Ver diagnóstico** de la app.

Para uso diario (sin que duerma), subí el servicio a plan **Starter** (~$7/mes)
en Render → Settings → Change Plan. Para probar hoy, el Free alcanza.
