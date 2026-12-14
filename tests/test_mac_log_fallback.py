"""Regression tests for the macOS window/log compatibility detector."""
import importlib.util
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
mac = root / ("macOS" if (root / "macOS").is_dir() else "CloudPresenceMac-Original")
sys.path.insert(0, str(mac))
# Import under an independent name so the existing Windows suite still tests Windows.
spec = importlib.util.spec_from_file_location("mac_session_detector", mac / "cloud_session.py")
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
sys.path.pop(0)

class FallbackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "console.log"
        self.history = Path(self.tmp.name) / "sessions.jsonl"
        self.fallback = module.MacLogFallback(self.path)
        self.start = time.time() - 30
        self.processes = [(10, "geforcenow", self.start)]
    def tearDown(self):
        self.tmp.cleanup()
    def append(self, text):
        with self.path.open("a", encoding="utf-8") as f:
            f.write(text + "\n")
    def test_recovers_when_window_missing(self):
        self.append('{"DRSAppName": "Overwatch"}')
        self.assertEqual(self.fallback.read(self.processes), "Overwatch")
        session = module.CloudSession(self.history, snapshot=lambda: module.Snapshot(
            True, (), False, self.fallback.read(self.processes)))
        self.assertEqual(session.poll(), "Overwatch")
        session.finish()
        self.assertIn("log fallback", json.loads(self.history.read_text())["source"])
    def test_recovers_with_lobby_window(self):
        self.append('Launch game Where Winds Meet [details]')
        session = module.CloudSession(self.history, snapshot=lambda: module.Snapshot(
            True, (module.Window("GeForce NOW"),), True, self.fallback.read(self.processes)))
        self.assertEqual(session.poll(), "Where Winds Meet")
    def test_window_wins_over_old_log(self):
        self.append('{"DRSAppName": "Overwatch"}')
        session = module.CloudSession(self.history, snapshot=lambda: module.Snapshot(
            True, (module.Window("Marvel Rivals"),), True, self.fallback.read(self.processes)))
        self.assertEqual(session.poll(), "Marvel Rivals")
    def test_switch_games(self):
        self.append('{"DRSAppName":"Overwatch"}')
        self.assertEqual(self.fallback.read(self.processes), "Overwatch")
        self.append('Launch game NieR: Automata Game of the YoRHa Edition [details]')
        self.assertEqual(self.fallback.read(self.processes), "NieR: Automata Game of the YoRHa Edition")
    def test_old_file_rejected(self):
        self.append('{"DRSAppName":"Overwatch"}')
        os.utime(self.path, (self.start-10, self.start-10))
        self.assertEqual(self.fallback.read(self.processes), "")
    def test_closed_client_does_not_replay_old_event(self):
        self.append('{"DRSAppName":"Overwatch"}')
        self.assertEqual(self.fallback.read(self.processes), "Overwatch")
        self.assertEqual(self.fallback.read([]), "")
        self.append("unrelated startup")
        restarted = [(20, "geforcenow", self.start)]
        self.assertEqual(self.fallback.read(restarted), "")
        self.append('{"DRSAppName":"Marvel Rivals"}')
        self.assertEqual(self.fallback.read(restarted), "Marvel Rivals")
    def test_streamer_exit_clears_fallback(self):
        self.append('{"DRSAppName":"Overwatch"}')
        self.assertEqual(self.fallback.read(self.processes+[(11,"geforcenowstreamer",self.start)]),"Overwatch")
        self.assertEqual(self.fallback.read(self.processes), "")
    def test_explicit_session_end(self):
        self.append('{"DRSAppName":"Overwatch"}')
        self.assertEqual(self.fallback.read(self.processes), "Overwatch")
        self.append("Streaming session ended")
        self.assertEqual(self.fallback.read(self.processes), "")
    def test_utf8_game_title(self):
        self.append('{"DRSAppName":"游戏"}')
        self.assertEqual(self.fallback.read(self.processes), "游戏")
    def test_rotation_without_game_clears(self):
        self.append('{"DRSAppName":"Overwatch"}')
        self.assertEqual(self.fallback.read(self.processes), "Overwatch")
        self.path.rename(self.path.with_suffix(".old"))
        self.path.write_text("new log")
        self.assertEqual(self.fallback.read(self.processes), "")
    def test_snapshot_permission_error_uses_log(self):
        self.append('{"DRSAppName":"Overwatch"}')
        with patch.object(module, "_mac_processes", return_value=self.processes), \
             patch.object(module, "_MAC_LOG", self.fallback), \
             patch.object(module.subprocess, "run", side_effect=module.subprocess.TimeoutExpired("osascript", 7)):
            result = module.mac_snapshot()
        self.assertTrue(result.running)
        self.assertFalse(result.readable)
        self.assertEqual(result.log_title, "Overwatch")

if __name__ == "__main__":
    unittest.main()
