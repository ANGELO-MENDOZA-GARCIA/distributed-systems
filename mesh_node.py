#!/usr/bin/env python3
"""
mesh_node.py - Nodo de chat mesh con reconexión automática, peers dinámicos
y túnel TCP opcional vía 'bore' (gratis, sin tarjeta) o 'ngrok' (pyngrok).

Uso típico con bore:
  python mesh_node.py --name angelo --listen-port 9000 \
      --peers-file peers_angelo.json --bore

El archivo peers_<nombre>.json se relee cada 10s:
  {
    "diego": "bore.pub:54321",
    "jorge": "bore.pub:23456"
  }
"""
import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import threading

try:
    from pyngrok import ngrok, conf
    PYNGROK_AVAILABLE = True
except ImportError:
    PYNGROK_AVAILABLE = False

PEERS_RELOAD_INTERVAL = 10.0


class MeshNode:
    def __init__(self, name, listen_port, peers_file,
                 use_ngrok=False, ngrok_token=None,
                 use_bore=False, bore_server="bore.pub"):
        self.name = name
        self.listen_port = listen_port
        self.peers_file = peers_file
        self.peers = {}                 # nombre -> (host, port)
        self.connections = {}           # writer -> nombre del peer
        self.tasks = {}                 # nombre -> asyncio.Task (connector)
        self.lock = asyncio.Lock()

        # túneles
        self.use_ngrok = use_ngrok
        self.ngrok_token = ngrok_token
        self.ngrok_tunnel = None
        self.use_bore = use_bore
        self.bore_server = bore_server
        self.bore_proc = None
        self.public_addr = None

        self._load_peers(silent=True)

    # ---------------- túneles ----------------
    def _start_ngrok(self):
        if not self.use_ngrok:
            return None
        if not PYNGROK_AVAILABLE:
            print("[!] --ngrok solicitado pero pyngrok no está instalado.")
            return None
        token = self.ngrok_token or os.environ.get("NGROK_AUTHTOKEN")
        if token:
            conf.get_default().auth_token = token
        try:
            self.ngrok_tunnel = ngrok.connect(self.listen_port, "tcp")
            public_url = self.ngrok_tunnel.public_url  # 'tcp://host:port'
            hostport = public_url.split("://", 1)[1]
            self.public_addr = hostport
            print(f"[*] ngrok TCP: {public_url}")
            print(f'[*] Comparte:  "{self.name}": "{hostport}"')
            return hostport
        except Exception as e:
            print(f"[!] Error iniciando ngrok: {e}")
            return None

    def _stop_ngrok(self):
        if self.ngrok_tunnel is not None:
            try:
                ngrok.disconnect(self.ngrok_tunnel.public_url)
                ngrok.kill()
            except Exception:
                pass
            self.ngrok_tunnel = None

    def _start_bore(self):
        if not self.use_bore:
            return None
        cmd = ["bore", "local", str(self.listen_port), "--to", self.bore_server]
        try:
            self.bore_proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1,
            )
        except FileNotFoundError:
            print("[!] 'bore' no está en PATH. Instálalo o añade ~/.local/bin.")
            return None
        except Exception as e:
            print(f"[!] Error lanzando bore: {e}")
            return None

        def _reader():
            try:
                for line in self.bore_proc.stdout:
                    line = line.rstrip()
                    if not line:
                        continue
                    m = re.search(r"([A-Za-z0-9._-]+):(\d+)", line)
                    if m and "Listening at" in line:
                        self.public_addr = f"{m.group(1)}:{m.group(2)}"
                        print(f"[*] bore TCP: {self.public_addr}")
                        print(f'[*] Comparte:  "{self.name}": "{self.public_addr}"')
                    else:
                        print(f"[bore] {line}")
            except Exception:
                pass

        threading.Thread(target=_reader, daemon=True).start()
        return self.public_addr

    def _stop_bore(self):
        if self.bore_proc is not None:
            try:
                self.bore_proc.terminate()
                try:
                    self.bore_proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.bore_proc.kill()
            except Exception:
                pass
            self.bore_proc = None

    # ---------------- peers ----------------
    def _load_peers(self, silent=False):
        try:
            with open(self.peers_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            if not silent:
                print(f"[!] No existe {self.peers_file}, créalo con {{}}")
            return
        except json.JSONDecodeError as e:
            print(f"[!] JSON inválido en {self.peers_file}: {e}")
            return

        new = {}
        for peer_name, addr in data.items():
            if peer_name == self.name:
                continue
            if ":" not in addr:
                print(f"[!] addr inválida para {peer_name}: {addr}")
                continue
            host, port = addr.rsplit(":", 1)
            try:
                new[peer_name] = (host, int(port))
            except ValueError:
                print(f"[!] puerto inválido para {peer_name}: {addr}")
                continue
        self.peers = new

    async def _watch_peers(self):
        await asyncio.sleep(1.0)
        while True:
            await asyncio.sleep(PEERS_RELOAD_INTERVAL)
            old = dict(self.peers)
            self._load_peers(silent=True)
            for pname, addr in self.peers.items():
                if pname not in old:
                    print(f"[~] Nuevo peer en config: {pname} = {addr[0]}:{addr[1]}")
                    self._start_connector(pname, addr[0], addr[1])
                elif old[pname] != addr:
                    print(f"[~] Cambió {pname}: {old[pname]} -> {addr}")
                    self._restart_connector(pname, addr[0], addr[1])
            for pname in old:
                if pname not in self.peers:
                    print(f"[~] Peer eliminado de config: {pname}")
                    self._stop_connector(pname)

    # ---------------- broadcast ----------------
    async def broadcast(self, text, exclude=None):
        async with self.lock:
            targets = list(self.connections.items())
        dead = []
        for w, _ in targets:
            if w is exclude:
                continue
            try:
                w.write((text + "\n").encode())
                await w.drain()
            except Exception:
                dead.append(w)
        for w in dead:
            await self._drop(w)

    async def _drop(self, writer):
        async with self.lock:
            name = self.connections.pop(writer, None)
        if name is not None:
            print(f"[-] Desconectado: {name}")
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass
            await self.broadcast(f"*** {name} se desconectó ***")

    # ---------------- servidor ----------------
    async def handle_incoming(self, reader, writer):
        try:
            line = await asyncio.wait_for(reader.readline(), timeout=10)
        except asyncio.TimeoutError:
            writer.close()
            return
        if not line:
            writer.close()
            return
        peer_name = line.decode(errors="replace").strip() or "anon"
        async with self.lock:
            self.connections[writer] = peer_name
        print(f"[+] Entrante conectado: {peer_name}")
        await self.broadcast(f"*** {peer_name} se unió ***", exclude=writer)
        await self._read_loop(reader, writer, peer_name)

    async def _read_loop(self, reader, writer, peer_name):
        try:
            while True:
                data = await reader.readline()
                if not data:
                    break
                msg = data.decode(errors="replace").rstrip()
                if not msg or msg.startswith(f"{self.name}: "):
                    continue
                print(f"{msg}")
                await self.broadcast(msg, exclude=writer)
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            await self._drop(writer)

    # ---------------- connectors ----------------
    def _start_connector(self, pname, host, port):
        if pname in self.tasks and not self.tasks[pname].done():
            return
        self.tasks[pname] = asyncio.create_task(self._connector(pname, host, port))

    def _stop_connector(self, pname):
        t = self.tasks.pop(pname, None)
        if t:
            t.cancel()

    def _restart_connector(self, pname, host, port):
        self._stop_connector(pname)
        for w, n in list(self.connections.items()):
            if n == pname:
                asyncio.create_task(self._drop(w))
        self._start_connector(pname, host, port)

    async def _connector(self, pname, host, port):
        label = f"{pname}({host}:{port})"
        while True:
            try:
                print(f"[~] Conectando a {label} ...")
                reader, writer = await asyncio.open_connection(host, port)
                writer.write((self.name + "\n").encode())
                await writer.drain()
                async with self.lock:
                    self.connections[writer] = pname
                print(f"[+] Conectado a {label}")
                await self._read_loop(reader, writer, pname)
            except (ConnectionRefusedError, OSError, asyncio.TimeoutError) as e:
                print(f"[!] {label} no disponible ({e.__class__.__name__}). Reintento 5s")
            except asyncio.CancelledError:
                return
            except Exception as e:
                print(f"[!] Error con {label}: {e}. Reintento 5s")
            await asyncio.sleep(5)

    # ---------------- arranque ----------------
    async def run(self):
        server = await asyncio.start_server(self.handle_incoming, "0.0.0.0", self.listen_port)
        print(f"[*] Nodo '{self.name}' escuchando en 0.0.0.0:{self.listen_port}")

        loop = asyncio.get_event_loop()
        if self.use_ngrok:
            await loop.run_in_executor(None, self._start_ngrok)
        if self.use_bore:
            await loop.run_in_executor(None, self._start_bore)

        print(f"[*] Peers iniciales: {self.peers or '(ninguno)'}")
        print(f"[*] Escribe un mensaje y Enter. '/quit' para salir.\n")

        for pname, (h, p) in self.peers.items():
            self._start_connector(pname, h, p)

        watcher = asyncio.create_task(self._watch_peers())
        stdin_task = asyncio.create_task(self._stdin_loop())

        try:
            async with server:
                await asyncio.gather(server.serve_forever(), watcher, stdin_task)
        finally:
            self._stop_ngrok()
            self._stop_bore()

    async def _stdin_loop(self):
        loop = asyncio.get_event_loop()
        while True:
            line = await loop.run_in_executor(None, sys.stdin.readline)
            if not line:
                return
            text = line.rstrip("\n")
            if text.strip() == "/quit":
                print("[*] Saliendo.")
                self._stop_ngrok()
                self._stop_bore()
                os._exit(0)
            if not text.strip():
                continue
            full = f"{self.name}: {text}"
            print(full)
            await self.broadcast(full)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--listen-port", type=int, default=9000)
    ap.add_argument("--peers-file", required=True)

    # ngrok (opcional, requiere tarjeta para TCP en free)
    ap.add_argument("--ngrok", action="store_true",
                    help="Abrir túnel TCP con ngrok vía pyngrok")
    ap.add_argument("--ngrok-token", default=None,
                    help="Token de ngrok (o usa NGROK_AUTHTOKEN)")

    # bore (recomendado: gratis, sin tarjeta, sin cuenta)
    ap.add_argument("--bore", action="store_true",
                    help="Abrir túnel TCP con bore (gratis, sin tarjeta)")
    ap.add_argument("--bore-server", default="bore.pub",
                    help="Servidor público de bore (default: bore.pub)")

    args = ap.parse_args()

    node = MeshNode(
        args.name, args.listen_port, args.peers_file,
        use_ngrok=args.ngrok, ngrok_token=args.ngrok_token,
        use_bore=args.bore, bore_server=args.bore_server,
    )
    try:
        asyncio.run(node.run())
    except KeyboardInterrupt:
        print("\n[*] Detenido.")


if __name__ == "__main__":
    main()