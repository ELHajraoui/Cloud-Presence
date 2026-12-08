"""Run against patched upstream with fake Discord transport; no desktop needed."""
import ast
import logging
import os
import sys
from unittest.mock import patch
from pathlib import Path
import time
from typing import Optional
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "macOS"))
import cloud_rpc

SOURCE = Path(os.environ.get("CLOUD_PRESENCE_UPSTREAM", str(Path(__file__).resolve().parents[1] / "upstream"))) / "src/core/presence_manager.py"
tree = ast.parse(SOURCE.read_text())
original = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "PresenceManager")
names = {"_connect_rpc", "_disconnect_cloud_rpc",
         "update_presence", "close", "is_same_game"}
node = ast.ClassDef(name="Manager", bases=[], keywords=[],
                    body=[n for n in original.body if isinstance(n, ast.FunctionDef)
                          and n.name in names], decorator_list=[])
module = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
events = []
online = True
fail_update = False
class FakeRPC:
    def __init__(self, client):
        self.client = client
        self.closed = False
    def connect(self):
        if not online: raise OSError("Discord not running")
        events.append(("connect", self.client))
    def update(self, **kw):
        assert not self.closed
        if fail_update: raise RuntimeError("Pipe closed")
        events.append(("update", self.client, kw))
    def clear(self):
        assert not self.closed
        events.append(("clear", self.client))
    def close(self):
        self.closed = True
        events.append(("close", self.client))
ns = dict(logger=logging.getLogger("test"), Optional=Optional,
          time=time)
exec(compile(module, str(SOURCE), "exec"), ns)
class Manager(ns["Manager"]):
    def __init__(self):
        self.rpc = None
        self._connected_client_id = None
        self._is_connecting = False
        self.last_game = None
        self.client_id = "1095416975028650046"
        self.current_game_start_time = None
        self.config_manager = self
        self.games_map = {}
        self.texts = {}
    def get_setting(self, key, default=None): return False
    def is_geforce_running(self): return True
    def close_fake_executable(self): pass
    def emit_presence_status(self): pass

A = dict(name="Game A", client_id="111", image="steam")
B = dict(name="Game B", client_id="222", image="steam")

class Tests(unittest.TestCase):
    def setUp(self):
        global online, fail_update
        online, fail_update = True, False
        events.clear()
        self.patcher = patch.object(cloud_rpc, "WorkerRPC", FakeRPC)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.m = Manager()
    def tearDown(self): self.m.close()
    def test_discord_open_first_and_switch(self):
        self.m.update_presence(A)
        old = self.m.rpc
        start = self.m.current_game_start_time
        self.m.update_presence(A)
        self.assertIs(self.m.rpc, old)
        self.assertEqual(start, self.m.current_game_start_time)
        self.m.update_presence(B)
        self.assertTrue(old.closed)
        self.assertEqual(self.m._connected_client_id, "222")
        self.assertEqual([e[:2] for e in events], [
            ("connect","111"), ("update","111"), ("update","111"),
            ("clear","111"), ("close","111"), ("connect","222"), ("update","222")])
        payload = events[-1][2]
        self.assertIn("start", payload)
        self.assertIn("large_image", payload)
        self.assertNotIn("buttons", payload)
    def test_lobby_to_same_game(self):
        self.m.update_presence(A)
        self.m.update_presence(None)
        self.assertIsNone(self.m.rpc)
        self.m.update_presence(A)
        self.assertEqual(self.m._connected_client_id, "111")
    def test_discord_starts_late(self):
        global online
        online = False
        self.m.update_presence(A)
        self.assertIsNone(self.m.rpc)
        online = True
        self.m.update_presence(A)
        self.assertEqual(self.m._connected_client_id, "111")
    def test_generic_update_failure_reconnects(self):
        global fail_update
        self.m.update_presence(A)
        start = self.m.current_game_start_time
        old = self.m.rpc
        fail_update = True
        self.m.update_presence(A)
        self.assertIsNone(self.m.rpc)
        self.assertTrue(old.closed)
        fail_update = False
        self.m.update_presence(A)
        self.assertEqual(start, self.m.current_game_start_time)
        self.assertEqual(self.m._connected_client_id, "111")
    def test_quit_cleanup(self):
        self.m.update_presence(A)
        self.m.close()
        self.assertIsNone(self.m.rpc)
        self.assertIsNone(self.m._connected_client_id)
        self.assertEqual(events[-2:], [("clear","111"),("close","111")])
if __name__ == "__main__":
    unittest.main(verbosity=2)
