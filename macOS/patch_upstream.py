"""Patch upstream v3.3.5 for game-only macOS presence and reliable RPC."""
import ast
from pathlib import Path
import sys

# Keep the synchronous pypresence client, but own its asyncio loop on the
# Qt timer thread. Never share the connection with a background thread.
CONNECT = '''    def _connect_rpc(self, client_id: Optional[str] = None):
        import asyncio
        client_id = str(client_id or self.client_id)
        if client_id == "1095416975028650046" and self.config_manager:
            if not self.config_manager.get_setting("show_lobby_status", True):
                return
        if self.rpc is not None and self._connected_client_id == client_id:
            return
        self._disconnect_cloud_rpc()
        loop = asyncio.new_event_loop()
        rpc = None
        try:
            rpc = Presence(client_id, loop=loop, connection_timeout=2,
                           response_timeout=2)
            # connect() may replace the explicitly created loop. Run its
            # handshake directly, with a timeout on the entire exchange.
            loop.run_until_complete(asyncio.wait_for(rpc.handshake(), 3))
            self.rpc = rpc
            self._connected_client_id = client_id
            logger.info("Connected to Discord RPC: %s", client_id)
        except Exception as exc:
            logger.debug("Discord unavailable; will retry: %s", exc)
            self._close_cloud_transport(rpc, loop)
        finally:
            self._is_connecting = False

    @staticmethod
    def _close_cloud_transport(rpc, loop):
        import asyncio
        try:
            if rpc is not None:
                writer = getattr(rpc, "sock_writer", None)
                if writer is not None:
                    writer.close()
                    if not loop.is_closed():
                        try:
                            loop.run_until_complete(
                                asyncio.wait_for(writer.wait_closed(), 0.5))
                        except Exception:
                            pass
        except Exception:
            pass
        finally:
            if not loop.is_closed():
                loop.close()
            asyncio.set_event_loop(None)

    def _disconnect_cloud_rpc(self, clear=True):
        rpc = self.rpc
        self.rpc = None
        self._connected_client_id = None
        if rpc is None:
            return
        if clear:
            try:
                rpc.clear()
            except Exception as exc:
                logger.debug("Discord activity clear failed: %s", exc)
        self._close_cloud_transport(rpc, rpc.loop)
'''

CLOSE = '''    def close(self):
        self._disconnect_cloud_rpc()
        self.last_game = None
        self.current_game_start_time = None
        self.emit_presence_status()
'''

def replace_method(source, name, replacement):
    tree = ast.parse(source)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef)
               and n.name == "PresenceManager")
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef)
                  and n.name == name)
    lines = source.splitlines(keepends=True)
    lines[method.lineno - 1:method.end_lineno] = [replacement]
    return "".join(lines)

def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("Unexpected upstream source: " + old[:100])
    return source.replace(old, new, 1)

def patch(path):
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                  and n.name == "update_presence")
    assignment = next(n for n in ast.walk(method) if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == "presence_data"
                              for t in n.targets))
    value = assignment.value
    assert isinstance(value, ast.Dict)
    keys = [k.value for k in value.keys if isinstance(k, ast.Constant)]
    assert "buttons" in keys and "large_image" in keys and "start" in keys
    lines = source.splitlines(keepends=True)
    idx = keys.index("buttons")
    del lines[value.keys[idx].lineno - 1:value.values[idx].end_lineno]
    source = "".join(lines)
    source = replace_method(source, "_connect_rpc", CONNECT)
    source = replace_method(source, "close", CLOSE)
    start = source.index("            logger.debug(f\"🔄 RPC Update needed.")
    end = source.index("        # Determine Max Size settings", start)
    source = source[:start] + """            if client_id:
                self._connect_rpc(client_id)

""" + source[end:]
    source = replace_once(source, """        if not current_game:
            if self.last_game is not None:
                try:
                    if self.rpc: self.rpc.clear()
                except Exception:
                    pass
                self.last_game = None
                self.current_game_start_time = None
            self.emit_presence_status()
            return""", """        if not current_game:
            self._disconnect_cloud_rpc()
            self.last_game = None
            self.current_game_start_time = None
            self.emit_presence_status()
            return""")
    start = source.index("        except Exception as e:\n            msg = str(e).lower()", source.index("    def update_presence("))
    end = source.index("        self.last_game = dict(current_game)", start)
    source = source[:start] + """        except Exception as e:
            logger.warning("Discord RPC update failed; retry on next poll: %s", e)
            self._disconnect_cloud_rpc(clear=False)

""" + source[end:]
    # Make an unexpected detector/update exception release stale connections,
    # rather than repeatedly trying to clear a broken socket.
    start = source.index("    def check_presence(")
    end = source.index("    def find_active_game(", start)
    chunk = source[start:end]
    chunk = replace_once(chunk, """            try:
                if self.rpc: self.rpc.clear()
            except Exception:
                pass""", """            self._disconnect_cloud_rpc()""")
    source = source[:start] + chunk + source[end:]
    ast.parse(source)
    compile(source, str(path), "exec")
    path.write_text(source, encoding="utf-8")
    print("Cloud Presence: promotional buttons removed; Discord reconnect fix applied.")

if __name__ == "__main__":
    patch(Path(sys.argv[1]) / "src/core/presence_manager.py")
