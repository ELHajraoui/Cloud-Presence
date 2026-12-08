"""Local Discord IPC transport. One real, short-lived worker per game session."""
import json
import logging
import os
import select
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

log = logging.getLogger("geforce_presence")
MAX_FRAME = 1024 * 1024

def candidates():
    # The macOS desktop client uses the user's temporary directory. Never
    # remove sockets, and don't probe by opening a disposable connection.
    roots = [os.environ.get("XDG_RUNTIME_DIR"), os.environ.get("TMPDIR"),
             tempfile.gettempdir(), "/tmp", "/private/tmp"]
    seen = set()
    for root in filter(None, roots):
        for i in range(10):
            path = os.path.realpath(os.path.join(root, f"discord-ipc-{i}"))
            if path in seen:
                continue
            seen.add(path)
            try:
                info = os.stat(path)
                if stat.S_ISSOCK(info.st_mode) and info.st_uid == os.getuid():
                    yield path
            except OSError:
                continue

class DiscordIPC:
    def __init__(self, client_id):
        self.client_id = str(client_id)
        self.sock = None
        self.path = None

    def _recv(self, count, deadline):
        result = bytearray()
        while len(result) < count:
            self.sock.settimeout(max(0.001, deadline - time.monotonic()))
            part = self.sock.recv(count - len(result))
            if not part:
                raise ConnectionError("Discord closed the IPC pipe")
            result.extend(part)
        return bytes(result)

    def _send(self, opcode, payload):
        data = json.dumps(payload, separators=(",", ":")).encode()
        self.sock.settimeout(1.5)
        self.sock.sendall(struct.pack("<II", opcode, len(data)) + data)

    def _frame(self, deadline):
        opcode, size = struct.unpack("<II", self._recv(8, deadline))
        if size > MAX_FRAME:
            raise ValueError("Oversized Discord IPC frame")
        return opcode, json.loads(self._recv(size, deadline))

    def _message(self, deadline):
        while time.monotonic() < deadline:
            opcode, body = self._frame(deadline)
            if opcode == 3:
                self._send(4, body)
                continue
            if opcode == 2:
                raise ConnectionError(f"Discord closed IPC: {body.get('message','')}")
            if opcode == 1:
                return body
        raise TimeoutError("Discord IPC response timed out")

    def connect(self):
        errors = []
        deadline = time.monotonic() + 4
        for path in candidates():
            if time.monotonic() >= deadline:
                break
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                self.sock.settimeout(0.65)
                self.sock.connect(path)
                self._send(0, {"v": 1, "client_id": self.client_id})
                reply = self._message(min(deadline, time.monotonic() + 1.25))
                if reply.get("evt") != "READY":
                    raise ConnectionError(f"Discord handshake rejected: {reply.get('evt')}")
                self.path = path
                return
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errors.append(f"{os.path.basename(path)}: {exc}")
                self.close()
        raise ConnectionError("; ".join(errors) or "No active Discord IPC socket found")

    def activity(self, activity):
        nonce = uuid.uuid4().hex
        self._send(1, {"cmd": "SET_ACTIVITY", "nonce": nonce,
                       "args": {"pid": os.getpid(), "activity": activity}})
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            reply = self._message(deadline)
            if reply.get("nonce") != nonce:
                continue
            if reply.get("evt") == "ERROR" or reply.get("cmd") != "SET_ACTIVITY":
                raise ConnectionError(f"Discord rejected activity: {reply.get('data')}")
            return
        raise TimeoutError("No SET_ACTIVITY acknowledgement")

    def close(self):
        if self.sock is not None:
            self.sock.close()
            self.sock = None

def activity_payload(data):
    activity = {}
    for key in ("details", "state"):
        if data.get(key):
            activity[key] = data[key]
    assets = {k: data[k] for k in ("large_image", "large_text", "small_image", "small_text")
              if data.get(k)}
    if assets:
        activity["assets"] = assets
    if data.get("start"):
        activity["timestamps"] = {"start": data["start"]}
    if data.get("party_size"):
        activity["party"] = {"size": data["party_size"]}
    activity["instance"] = True
    return activity

def worker_main(client_id):
    """Runs before Qt imports. Pipe EOF also cleans up after parent exit."""
    ipc = DiscordIPC(client_id)
    source = os.fdopen(0, "rb", buffering=0)
    sink = os.fdopen(1, "wb", buffering=0)
    def answer(**values):
        sink.write(json.dumps(values).encode() + b"\n")
    try:
        ipc.connect()
        answer(ok=True, pid=os.getpid(), socket=os.path.basename(ipc.path))
        while True:
            ready, _, _ = select.select([source, ipc.sock], [], [])
            if source in ready:
                line = source.readline(MAX_FRAME)
                if not line:
                    break
                msg = json.loads(line)
                command = msg["command"]
                if command == "close":
                    answer(ok=True)
                    break
                if command == "clear":
                    ipc.activity(None)
                elif command == "update":
                    ipc.activity(activity_payload(msg["data"]))
                else:
                    raise ValueError("Unknown worker command")
                answer(ok=True)
            elif ipc.sock in ready:
                # Handle idle PING and detect a dead connection immediately.
                op, body = ipc._frame(time.monotonic() + 1.5)
                if op == 3:
                    ipc._send(4, body)
                elif op == 2:
                    raise ConnectionError("Discord closed the IPC session")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        try:
            answer(ok=False, error=str(exc))
        except OSError:
            pass
        return 1
    finally:
        ipc.close()
    return 0

class WorkerRPC:
    """Parent-side RPC proxy; only ever starts/stops our own helper."""
    def __init__(self, client_id, command=None, **kwargs):
        self.client_id = str(client_id)
        self.command = command
        self.proc = None
        self.buffer = bytearray()
        self.last_payload = None

    def _response(self, timeout):
        deadline = time.monotonic() + timeout
        fd = self.proc.stdout.fileno()
        while b"\n" not in self.buffer:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
                raise TimeoutError("Cloud Presence helper timed out")
            chunk = os.read(fd, 4096)
            if not chunk:
                raise ConnectionError("Cloud Presence helper exited")
            self.buffer.extend(chunk)
            if len(self.buffer) > MAX_FRAME:
                raise ValueError("Oversized helper response")
        line, _, rest = self.buffer.partition(b"\n")
        self.buffer = bytearray(rest)
        response = json.loads(line)
        if not response.get("ok"):
            raise ConnectionError(response.get("error", "Helper failed"))
        return response

    def connect(self):
        args = self.command or ([sys.executable] if getattr(sys, "frozen", False)
                                else [sys.executable, str(Path(sys.argv[0]).resolve())])
        self.proc = subprocess.Popen([*args, "--rpc-worker", self.client_id],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, bufsize=0)
        result = self._response(7)
        log.info("Discord IPC ready: client=%s worker_pid=%s socket=%s",
                 self.client_id, result["pid"], result["socket"])

    def _request(self, command, **values):
        self.proc.stdin.write(json.dumps({"command": command, **values}).encode() + b"\n")
        return self._response(3)

    def update(self, **payload):
        self._request("update", data=payload)
        if payload != self.last_payload:
            log.info("Discord acknowledged activity: client=%s game=%s worker_pid=%s",
                     self.client_id, payload.get("large_text"), self.proc.pid)
            self.last_payload = dict(payload)

    def clear(self):
        self._request("clear")
        self.last_payload = None

    def close(self):
        if self.proc is None:
            return
        proc, self.proc = self.proc, None
        try:
            proc.stdin.close()
            proc.wait(timeout=0.5)
        except (OSError, subprocess.TimeoutExpired):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        finally:
            proc.stdout.close()

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--rpc-worker":
        sys.exit(worker_main(sys.argv[2]))
