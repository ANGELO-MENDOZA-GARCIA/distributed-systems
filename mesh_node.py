#!/usr/bin/env python3
"""
mesh_node.py - Nodo de chat mesh con deduplicación de mensajes,
prevención de conexiones duplicadas, reconexión automática y túnel TCP vía 'bore'.
"""
import argparse
import asyncio
from collections import deque
import json
import re
import subprocess
import sys
import threading
import uuid

PEERS_RELOAD_INTERVAL = 10.0
CONNECT_TIMEOUT = 5.0
WRITE_TIMEOUT = 2.0
RECONNECT_DELAY = 5.0
SEEN_CACHE_SIZE = 2000


class MeshNode:
    def __init__(self, name, listen_port, peers_file,
                 use_bore=False, bore_server="bore.pub"):
        self.name = name
        self.listen_port = listen_port
        self.peers_file = peers_file

        self.peers = {}                      # nombre -> (host, port)
        self.connections = {}                # writer -> nombre del peer
        self.peer_writers = {}               # nombre del peer -> writer activo
        self.tasks = {}                      # nombre -> asyncio.Task (connector)
        self.lock = asyncio.Lock()

        # Caché FIFO de IDs vistos para evitar broadcast storms
        self.seen_ids = set()
        self.seen_order = deque()

        # Control de apagado y entrada estándar
        self.stop_event = asyncio.Event()
        self.stdin_queue = asyncio.Queue()

        # Túnel bore
        self.use_bore = use_bore
        self.bore_server = bore_server
        self.bore_proc = None
        self.public_addr = None

        self._load_peers(silent=True)

    # ---------------- deduplicación ----------------
    def _mark_seen(self, msg_id):
        """Devuelve True si es nuevo, False si ya fue procesado."""
        if msg_id in self.seen_ids:
            return False
        self.seen_ids.add(msg_id)
        self.seen_order.append(msg_id)
        if len(self.seen_order) > SEEN_CACHE_SIZE:
            oldest = self.seen_order.popleft()
            self.seen_ids.discard(oldest)
        return True

    # ---------------- túneles ----------------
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
                    line = re.sub(r"\x1b\[[0-9;]*m", "", line)
                    m = re.search(r"listening at\s+\S*?([A-Za-z0-9._-]+):(\d+)",
                                  line, re.IGNORECASE)
                    if m:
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
            if not isinstance(addr, str) or ":" not in addr:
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
        try:
            await asyncio.sleep(1.0)
            while not self.stop_event.is_set():
                await asyncio.sleep(PEERS_RELOAD_INTERVAL)
                old = dict(self.peers)
                self._load_peers(silent=True)
                for pname, addr in self.peers.items():
                    if pname not in old:
                        print(f"[~] Nuevo peer en config: {pname} = {addr[0]}:{addr[1]}")
                        self._start_connector(pname, addr[0], addr[1])
                    elif old[pname] != addr:
                        print(f"[~] Cambió {pname}: {old[pname]} -> {addr}")
                        await self._restart_connector(pname, addr[0], addr[1])
                for pname in old:
                    if pname not in self.peers:
                        print(f"[~] Peer eliminado de config: {pname}")
                        await self._stop_connector_and_drop(pname)
        except asyncio.CancelledError:
            return

    # ---------------- gestión de conexiones ----------------
    async def _register_connection(self, writer, peer_name, initiator):
        """
        Registra una conexión garantizando como máximo 1 socket por peer.
        En empate simultáneo, gana la conexión iniciada por el nombre menor.
        """
        replaced_writer = None
        async with self.lock:
            existing = self.peer_writers.get(peer_name)
            if existing is not None and existing is not writer:
                receiver = self.name if initiator == peer_name else peer_name
                if initiator < receiver:
                    # Esta conexión gana el desempate; reemplazamos la anterior en silencio
                    replaced_writer = existing
                    self.connections.pop(existing, None)
                    self.peer_writers[peer_name] = writer
                    self.connections[writer] = peer_name
                else:
                    # La conexión existente gana; rechazamos este duplicado
                    return False
            else:
                self.peer_writers[peer_name] = writer
                self.connections[writer] = peer_name

        if replaced_writer is not None:
            await self._close_writer(replaced_writer)
        return True

    async def _close_writer(self, writer):
        try:
            writer.close()
            await asyncio.wait_for(writer.wait_closed(), timeout=1.0)
        except Exception:
            pass

    async def _drop(self, writer, notify=True):
        async with self.lock:
            name = self.connections.pop(writer, None)
            if name is not None and self.peer_writers.get(name) is writer:
                del self.peer_writers[name]
        await self._close_writer(writer)
        if name is not None:
            print(f"[-] Desconectado: {name}")
            if notify and not self.stop_event.is_set():
                await self.broadcast_packet({
                    "type": "sys",
                    "id": uuid.uuid4().hex,
                    "text": f"*** {name} se desconectó ***",
                })

    # ---------------- transporte y broadcast ----------------
    async def _send_json(self, writer, payload):
        raw = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        writer.write(raw)
        await asyncio.wait_for(writer.drain(), timeout=WRITE_TIMEOUT)

    async def broadcast_packet(self, payload, exclude=None):
        msg_id = payload.get("id")
        if msg_id:
            self._mark_seen(msg_id)

        raw = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        async with self.lock:
            targets = list(self.connections.items())

        dead = []
        for w, _ in targets:
            if w is exclude:
                continue
            try:
                w.write(raw)
                await asyncio.wait_for(w.drain(), timeout=WRITE_TIMEOUT)
            except Exception:
                dead.append(w)

        for w in dead:
            await self._drop(w)

    # ---------------- servidor ----------------
    async def handle_incoming(self, reader, writer):
        try:
            line = await asyncio.wait_for(reader.readline(), timeout=10.0)
        except (asyncio.TimeoutError, ConnectionError):
            await self._close_writer(writer)
            return
        if not line:
            await self._close_writer(writer)
            return

        peer_name = self._parse_hello(line)
        accepted = await self._register_connection(writer, peer_name, initiator=peer_name)
        if not accepted:
            await self._close_writer(writer)
            return

        print(f"[+] Entrante conectado: {peer_name}")
        await self.broadcast_packet(
            {
                "type": "sys",
                "id": uuid.uuid4().hex,
                "text": f"*** {peer_name} se unió ***",
            },
            exclude=writer,
        )
        await self._read_loop(reader, writer, peer_name)

    def _parse_hello(self, raw_line):
        text = raw_line.decode("utf-8", errors="replace").strip()
        try:
            obj = json.loads(text)
            if isinstance(obj, dict) and obj.get("type") == "hello":
                return str(obj.get("name") or "anon").strip()
        except json.JSONDecodeError:
            pass
        return text or "anon"

    async def _read_loop(self, reader, writer, peer_name):
        try:
            while not self.stop_event.is_set():
                data = await reader.readline()
                if not data:
                    break
                line = data.decode("utf-8", errors="replace").strip()
                if not line:
                    continue

                try:
                    pkt = json.loads(line)
                except json.JSONDecodeError:
                    continue

                pkt_type = pkt.get("type")
                pkt_id = pkt.get("id")
                if not pkt_id or not self._mark_seen(pkt_id):
                    continue

                if pkt_type == "msg":
                    sender = pkt.get("sender", peer_name)
                    text = pkt.get("text", "")
                    print(f"{sender}: {text}")
                    await self.broadcast_packet(pkt, exclude=writer)
                elif pkt_type == "sys":
                    print(pkt.get("text", ""))
        except (ConnectionResetError, BrokenPipeError, asyncio.CancelledError):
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

    async def _stop_connector_and_drop(self, pname):
        self._stop_connector(pname)
        async with self.lock:
            w = self.peer_writers.get(pname)
        if w is not None:
            await self._drop(w, notify=False)

    async def _restart_connector(self, pname, host, port):
        await self._stop_connector_and_drop(pname)
        self._start_connector(pname, host, port)

    async def _connector(self, pname, host, port):
        label = f"{pname}({host}:{port})"
        while not self.stop_event.is_set():
            # Si ya existe una conexión activa (entrante), no abrir duplicado
            async with self.lock:
                already_connected = pname in self.peer_writers
            if already_connected:
                await asyncio.sleep(2.0)
                continue

            try:
                print(f"[~] Conectando a {label} ...")
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(host, port),
                    timeout=CONNECT_TIMEOUT,
                )
                await self._send_json(writer, {"type": "hello", "name": self.name})

                accepted = await self._register_connection(
                    writer, pname, initiator=self.name
                )
                if not accepted:
                    await self._close_writer(writer)
                    await asyncio.sleep(2.0)
                    continue

                print(f"[+] Conectado a {label}")
                await self._read_loop(reader, writer, pname)
            except (ConnectionRefusedError, OSError, asyncio.TimeoutError) as e:
                print(f"[!] {label} no disponible ({e.__class__.__name__}). Reintento {int(RECONNECT_DELAY)}s")
            except asyncio.CancelledError:
                return
            except Exception as e:
                print(f"[!] Error con {label}: {e}. Reintento {int(RECONNECT_DELAY)}s")

            if not self.stop_event.is_set():
                await asyncio.sleep(RECONNECT_DELAY)

    # ---------------- entrada y arranque ----------------
    def _start_stdin_reader(self, loop):
        def _reader():
            try:
                for line in sys.stdin:
                    loop.call_soon_threadsafe(self.stdin_queue.put_nowait, line)
            except Exception:
                pass
            finally:
                loop.call_soon_threadsafe(self.stdin_queue.put_nowait, None)

        threading.Thread(target=_reader, daemon=True).start()

    async def _stdin_loop(self):
        try:
            while not self.stop_event.is_set():
                line = await self.stdin_queue.get()
                if line is None:
                    return
                text = line.rstrip("\r\n")
                if text.strip() == "/quit":
                    print("[*] Saliendo.")
                    self.stop_event.set()
                    return
                if not text.strip():
                    continue
                pkt = {
                    "type": "msg",
                    "id": uuid.uuid4().hex,
                    "sender": self.name,
                    "text": text,
                }
                print(f"{self.name}: {text}")
                await self.broadcast_packet(pkt)
        except asyncio.CancelledError:
            return

    async def run(self):
        sys.stdout.reconfigure(line_buffering=True)
        loop = asyncio.get_running_loop()

        server = await asyncio.start_server(self.handle_incoming, "0.0.0.0", self.listen_port)
        print(f"[*] Nodo '{self.name}' escuchando en 0.0.0.0:{self.listen_port}")

        if self.use_bore:
            await loop.run_in_executor(None, self._start_bore)

        print(f"[*] Peers iniciales: {self.peers or '(ninguno)'}")
        print("[*] Escribe un mensaje y Enter. '/quit' para salir.\n")

        self._start_stdin_reader(loop)
        for pname, (h, p) in self.peers.items():
            self._start_connector(pname, h, p)

        watcher = asyncio.create_task(self._watch_peers())
        stdin_task = asyncio.create_task(self._stdin_loop())

        try:
            await self.stop_event.wait()
        finally:
            watcher.cancel()
            stdin_task.cancel()
            for t in list(self.tasks.values()):
                t.cancel()
            async with self.lock:
                writers = list(self.connections.keys())
                self.connections.clear()
                self.peer_writers.clear()
            for w in writers:
                await self._close_writer(w)
            server.close()
            await server.wait_closed()
            self._stop_bore()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--listen-port", type=int, default=9000)
    ap.add_argument("--peers-file", required=True)
    ap.add_argument("--bore", action="store_true",
                    help="Abrir túnel TCP con bore (gratis, sin tarjeta)")
    ap.add_argument("--bore-server", default="bore.pub",
                    help="Servidor público de bore (default: bore.pub)")
    args = ap.parse_args()

    node = MeshNode(
        args.name, args.listen_port, args.peers_file,
        use_bore=args.bore, bore_server=args.bore_server,
    )
    try:
        asyncio.run(node.run())
    except KeyboardInterrupt:
        print("\n[*] Detenido.")


if __name__ == "__main__":
    main()