#!/usr/bin/env python3
"""
ws-vpn-backend.py — peer del transporte WSS de NexarVPN.

Hace de backend al que se conecta la app por WebSocket-over-TLS (puerto 443,
opcionalmente vía Cloudflare con domain fronting). Cada mensaje binario de WS
es un frame del protocolo de multiplexación (idéntico a WsFrame.java):

    [cmd:1][streamId:4 BE][len:4 BE][payload:len]

    cmd 1 CONNECT    payload = [hostLen:2 BE][host:UTF-8][port:2 BE]
    cmd 2 CONNECTED  payload = ""               (backend acks el CONNECT)
    cmd 3 DATA       payload = bytes del stream
    cmd 4 CLOSE      payload = ""               (cerrar stream, cualquier lado)
    cmd 5 PING / 6 PONG                           streamId 0, nivel túnel

Por cada CONNECT, el backend abre un TCP a host:port y relee en ambos
sentidos como frames DATA. Es un proxy SOCKS-like sobre WebSocket: no
necesita root ni TUN, corre en cualquier VPS barato.

DEPLOY detrás de Cloudflare (lo normal, para que la app llegue por :443 con
TLS válido): Cloudflare termina el TLS y habla WS plano con el origen, así
que el backend se levanta en WS (sin certificado propio):

    pip install websockets
    python3 ws-vpn-backend.py --host 127.0.0.1 --port 8765

    # En Cloudflare: un registro DNS (p.ej. tu-host.example) en modo orange
    # (proxied) apuntando al VPS, y un *Origin Rule* / configuración de
    # WebSocket habilitada. La app se conecta a wss://tu-host.example:443 y
    # Cloudflare lo reenvía a ws://127.0.0.1:8765 de este backend.

DEPLOY directo con TLS propio (sin Cloudflare):

    python3 ws-vpn-backend.py --host 0.0.0.0 --port 443 --tls cert.pem key.pem

NOTAS
  - Cloudflare corta WebSocket idle a los ~100s; la app manda PING y este
    backend responde PONG automáticamente.
  - El backend desencripta y reenvía TODO el tráfico (no es end-to-end): el
    operador del VPS puede verlo. Es la misma advertencia que vale para
    cualquier proxy/VPN de salto único.
"""
import argparse
import asyncio
import logging
import os
import struct
import sys

try:
    import websockets
except ImportError:
    sys.stderr.write("Falta 'websockets'. Instala con:  pip install websockets\n")
    sys.exit(1)

# --- protocolo (debe coincidir exactamente con WsFrame.java) ---
CMD_CONNECT, CMD_CONNECTED, CMD_DATA, CMD_CLOSE, CMD_PING, CMD_PONG = 1, 2, 3, 4, 5, 6
HDR = 9  # cmd(1) + streamId(4) + len(4)

log = logging.getLogger("ws-vpn-backend")


def frame(cmd: int, stream_id: int, payload: bytes = b"") -> bytes:
    return struct.pack(">BII", cmd, stream_id, len(payload)) + payload


def parse(msg: bytes):
    if len(msg) < HDR:
        return None
    cmd, stream_id, length = struct.unpack(">BII", msg[:HDR])
    payload = msg[HDR:HDR + length]
    return cmd, stream_id, payload


def parse_connect(payload: bytes):
    (host_len,) = struct.unpack(">H", payload[:2])
    host = payload[2:2 + host_len].decode("utf-8")
    (port,) = struct.unpack(">H", payload[2 + host_len:4 + host_len])
    return host, port


class Stream:
    __slots__ = ("sid", "writer", "reader_task")

    def __init__(self, sid, writer, reader_task):
        self.sid = sid
        self.writer = writer
        self.reader_task = reader_task


async def relay_up(reader, ws, sid, streams, send_lock):
    """Lee del socket destino y manda frames DATA al cliente (backend→app)."""
    try:
        while True:
            data = await reader.read(16384)
            if not data:
                break
            async with send_lock:
                await ws.send(frame(CMD_DATA, sid, data))
    except (asyncio.IncompleteReadError, ConnectionResetError, OSError):
        pass
    finally:
        async with send_lock:
            try:
                await ws.send(frame(CMD_CLOSE, sid))
            except Exception:
                pass
        st = streams.pop(sid, None)
        if st and st.writer:
            try:
                st.writer.close()
            except Exception:
                pass


async def handle(ws):
    streams = {}
    send_lock = asyncio.Lock()
    peer = ws.remote_address
    log.info("conexion WSS entrante desde %s", peer)
    try:
        async for msg in ws:
            if isinstance(msg, str):
                continue  # ignoramos text frames; el protocolo es binario
            parsed = parse(msg)
            if not parsed:
                continue
            cmd, sid, payload = parsed

            if cmd == CMD_CONNECT:
                try:
                    host, port = parse_connect(payload)
                except Exception:
                    async with send_lock:
                        await ws.send(frame(CMD_CLOSE, sid))
                    continue
                log.info("CONNECT stream=%d -> %s:%d", sid, host, port)
                try:
                    reader, writer = await asyncio.open_connection(host, port)
                except Exception as e:
                    log.warning("CONNECT stream=%d fallo %s:%d: %s", sid, host, port, e)
                    async with send_lock:
                        await ws.send(frame(CMD_CLOSE, sid))
                    continue
                rt = asyncio.create_task(
                    relay_up(reader, ws, sid, streams, send_lock))
                streams[sid] = Stream(sid, writer, rt)
                async with send_lock:
                    await ws.send(frame(CMD_CONNECTED, sid))

            elif cmd == CMD_DATA:
                st = streams.get(sid)
                if st and st.writer:
                    try:
                        st.writer.write(payload)
                    except Exception:
                        streams.pop(sid, None)
                        try:
                            st.writer.close()
                        except Exception:
                            pass
                        async with send_lock:
                            await ws.send(frame(CMD_CLOSE, sid))

            elif cmd == CMD_CLOSE:
                st = streams.pop(sid, None)
                if st:
                    if st.reader_task:
                        st.reader_task.cancel()
                    try:
                        st.writer.close()
                    except Exception:
                        pass

            elif cmd == CMD_PING:
                async with send_lock:
                    await ws.send(frame(CMD_PONG, 0, payload))

            elif cmd == CMD_PONG:
                pass

            else:
                log.warning("cmd desconocido %d stream=%d", cmd, sid)

    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        log.info("conexion cerrada %s, limpiando %d streams", peer, len(streams))
        for st in streams.values():
            if st.reader_task:
                st.reader_task.cancel()
            try:
                st.writer.close()
            except Exception:
                pass
        streams.clear()


async def main():
    ap = argparse.ArgumentParser(description="Backend WSS para NexarVPN")
    # Defaults from env so esto despliega en Fly/Render/etc. sin argumentos
    # (esas plataformas inyectan PORT y esperan bind en 0.0.0.0).
    ap.add_argument("--host", default=os.getenv("HOST", "127.0.0.1"),
                    help="bind (default 127.0.0.1, o $HOST)")
    ap.add_argument("--port", type=int, default=int(os.getenv("PORT", "8765")),
                    help="puerto (default 8765, o $PORT)")
    ap.add_argument("--tls", nargs=2, metavar=("CERT", "KEY"),
                    help="arrancar en WSS con el cert y la key indicados")
    ap.add_argument("--log-level", default="INFO")
    args = ap.parse_args()
    logging.basicConfig(
        level=args.log_level.upper(),
        format="%(asctime)s %(levelname)s %(message)s")

    if args.tls:
        import ssl
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(args.tls[0], args.tls[1])
        scheme = "wss"
        serve = websockets.serve(handle, args.host, args.port, ssl=ctx,
                                 max_size=2 ** 24, ping_interval=20, ping_timeout=20)
    else:
        scheme = "ws"
        serve = websockets.serve(handle, args.host, args.port,
                                 max_size=2 ** 24, ping_interval=20, ping_timeout=20)

    log.info("backend %s://%s:%d  (CTRL+C para parar)", scheme, args.host, args.port)
    async with serve:
        await asyncio.Future()  # corre para siempre


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
