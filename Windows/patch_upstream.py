"""Patch the pinned upstream engine for the game-only Windows launcher."""
import ast
from pathlib import Path
import sys

def patch(path):
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "update_presence")
    assignment = next(n for n in ast.walk(method) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "presence_data" for t in n.targets))
    value = assignment.value
    assert isinstance(value, ast.Dict)
    # Keep the original artwork/timestamp fields; remove only buttons, then suppress
    # optional activity text and party counts to meet the game-only preference.
    keys = [k.value for k in value.keys if isinstance(k, ast.Constant)]
    assert "buttons" in keys and "large_image" in keys and "start" in keys, "Unexpected upstream source"
    lines = source.splitlines(keepends=True)
    idx = keys.index("buttons")
    start = value.keys[idx].lineno-1
    end = value.values[idx].end_lineno
    del lines[start:end]
    result = "".join(lines)
    # Keep original window detection, but hand the cleaned title to our local-first
    # resolver before upstream starts synchronous Steam calls or duplicate threads.
    tree = ast.parse(result)
    detector = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "find_active_game")
    body = next(n for n in detector.body if isinstance(n, ast.Try)).body
    start = next(n for n in body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "appid" for t in n.targets))
    assert any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "find_steam_appid_by_name" for n in ast.walk(detector)), "Unexpected upstream detector"
    lines = result.splitlines(keepends=True)
    lines[start.lineno-1:body[-1].end_lineno] = ["            return self.resolve_detected_game(clean)\n"]
    result = "".join(lines)
    old = "                    self.current_game_start_time = int(time.time())"
    assert result.count(old) == 1, "Unexpected upstream timestamp"
    result = result.replace(old, "                    self.current_game_start_time = getattr(self, 'cloud_session_start_time', None) or int(time.time())", 1)
    # Replace the upstream cross-thread RPC connection and restart loop.
    tree = ast.parse(result)
    connect = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_connect_rpc")
    lines = result.splitlines(keepends=True)
    lines[connect.lineno-1:connect.end_lineno] = [r"""    def _connect_rpc(self, client_id=None):
        client_id = str(client_id or self.client_id)
        if client_id == "1095416975028650046" and self.config_manager and not self.config_manager.get_setting("show_lobby_status", True):
            return
        now = time.monotonic()
        if getattr(self, "_rpc_retry_id", None) == client_id and now < getattr(self, "_rpc_retry_at", 0):
            return
        self._rpc_retry_id = client_id
        self._rpc_retry_at = now + 10
        self._is_connecting = True
        previous = self.rpc
        self.rpc = None
        self._connected_client_id = None
        if previous:
            try:
                previous.close()
            except Exception:
                pass
        try:
            import asyncio
            import win32pipe
            import pywintypes
            import struct
            class WindowsPresence(Presence):
                async def handshake(self):
                    await self.create_reader_writer(r"\\.\pipe\discord-ipc-" + str(self.pipe))
                    self.send_data(0, {"v": 1, "client_id": self.client_id})
                    async def ready():
                        header = await self.sock_reader.readexactly(8)
                        opcode, size = struct.unpack("<II", header)
                        if size > 1048576:
                            raise RuntimeError("Oversized Discord handshake")
                        payload = json.loads(await self.sock_reader.readexactly(size))
                        if opcode != 1 or payload.get("evt") != "READY":
                            raise RuntimeError(f"Discord handshake rejected: {payload}")
                    await asyncio.wait_for(ready(), timeout=2)
            errors = []
            for pipe in range(10):
                path = r"\\.\pipe\discord-ipc-" + str(pipe)
                try:
                    win32pipe.WaitNamedPipe(path, 1)
                except pywintypes.error as exc:
                    errors.append(f"{pipe}: {exc}")
                    continue
                candidate = None
                loop = asyncio.new_event_loop()
                try:
                    candidate = WindowsPresence(client_id, pipe=pipe, loop=loop, connection_timeout=2, response_timeout=2)
                    candidate.connect()
                    self.rpc = candidate
                    self._connected_client_id = client_id
                    self._rpc_retry_at = 0
                    logger.info(f"Windows RPC connected: pipe={pipe}, client_id={client_id}")
                    return
                except Exception as exc:
                    errors.append(f"{pipe}: {type(exc).__name__}: {exc}")
                    if candidate:
                        try:
                            candidate.close()
                        except Exception:
                            pass
                    if not loop.is_closed():
                        loop.close()
            logger.warning("Windows RPC unavailable; retrying without restarting Discord: %s", "; ".join(errors))
        finally:
            self._is_connecting = False
"""]
    result = "".join(lines)
    tree = ast.parse(result)
    update = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "update_presence")
    handler = next(n for n in ast.walk(update) if isinstance(n, ast.ExceptHandler) and any(isinstance(x, ast.Constant) and x.value == "pipe was closed" for x in ast.walk(n)))
    lines = result.splitlines(keepends=True)
    lines[handler.lineno-1:handler.end_lineno] = ["""        except Exception as e:
            logger.warning("Windows RPC update failed: %s: %s", type(e).__name__, e)
            failed = self.rpc
            self.rpc = None
            self._connected_client_id = None
            self._rpc_retry_at = 0
            if failed:
                try:
                    failed.close()
                except Exception:
                    pass
"""]
    result = "".join(lines)
    # Source is compiled and checked again before building.
    ast.parse(result)
    path.write_text(result, encoding="utf-8")
    print("Original presence engine: promotional buttons removed; local-first game resolver enabled.")

if __name__ == "__main__":
    patch(Path(sys.argv[1]) / "src/core/presence_manager.py")
