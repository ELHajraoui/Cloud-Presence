"""Platform-independent detector and resolver tests, using observed-window fixtures."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / ("Windows" if (root / "Windows").is_dir() else "CloudPresenceWindows")))
from cloud_session import CloudSession, Snapshot, Window, parse_title, select_title
from game_resolver import GameResolver, match_apps


class TitleTests(unittest.TestCase):
    def test_all_window_candidates_not_first_lobby(self):
        windows = (Window("GeForce NOW", True), Window("Overwatch® on GeForce NOW"))
        self.assertEqual(select_title(windows), "Overwatch")

    def test_title_formats(self):
        for title in ("Where Winds Meet - GeForce NOW", "GeForce NOW — Where Winds Meet",
                      "Where Winds Meet via GeForce NOW", "Where Winds Meet"):
            self.assertEqual(parse_title(title)[0], "Where Winds Meet")
        self.assertEqual(parse_title("NieR: Automata Game of the YoRHa Edition")[0],
                         "NieR: Automata Game of the YoRHa Edition")

    def test_lobby_and_errors(self):
        for title in ("GeForce NOW", "NVIDIA GeForce NOW", "GeForce NOW - Games",
                      "Settings - GeForce NOW", "Application Launch failed - GeForce NOW",
                      "Problem Detected", "", None):
            self.assertIsNone(parse_title(title), title)

    def test_ambiguous_windows(self):
        windows = (Window("Overwatch"), Window("Marvel Rivals"))
        self.assertIsNone(select_title(windows))
        self.assertEqual(select_title(windows, "Overwatch"), "Overwatch")

    def test_foreground_and_known_game(self):
        self.assertEqual(select_title((Window("Unknown dialog", True), Window("Overwatch")),
                                      known=lambda x: x == "Overwatch"), "Overwatch")
        self.assertEqual(select_title((Window("Overwatch"), Window("Marvel Rivals", True))),
                         "Marvel Rivals")


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "history.jsonl"
        self.t = 0
        self.snap = Snapshot(False)
        self.session = CloudSession(self.path, snapshot=lambda: self.snap,
                                    clock=lambda: self.t, wall=lambda: 1000 + self.t)
    def tearDown(self):
        self.tmp.cleanup()
    def poll(self, t, *titles, running=True, readable=True):
        self.t = t
        self.snap = Snapshot(running, tuple(Window(x) for x in titles), readable)
        return self.session.poll()
    def records(self):
        return [json.loads(x) for x in self.path.read_text().splitlines()] if self.path.exists() else []

    def test_switch_and_lobby_write_once(self):
        self.assertEqual(self.poll(0, "Overwatch - GeForce NOW"), "Overwatch")
        self.assertEqual(self.session.started_at, 1000)
        self.poll(10, "Overwatch")
        self.assertEqual(self.poll(20, "Marvel Rivals - GeForce NOW"), "Marvel Rivals")
        self.poll(30, "Marvel Rivals")
        self.assertIsNone(self.poll(40, "GeForce NOW"))
        self.poll(50, "GeForce NOW")
        self.assertEqual([(r["game"], r["observed_seconds"]) for r in self.records()],
                         [("Overwatch", 10), ("Marvel Rivals", 10)])

    def test_temporary_window_loss_keeps_timestamp(self):
        self.poll(0, "Overwatch")
        self.poll(10, "Overwatch")
        self.assertEqual(self.poll(20, readable=False), "Overwatch")
        self.assertEqual(self.poll(24, "Overwatch"), "Overwatch")
        self.assertEqual(self.session.started_at, 1000)
        self.assertEqual(self.records(), [])

    def test_stale_window_never_persists(self):
        self.poll(0, "Overwatch")
        self.assertEqual(self.poll(10), "Overwatch")
        self.assertIsNone(self.poll(20))
        self.assertEqual(self.records()[0]["observed_seconds"], 0)
        self.assertIsNone(self.poll(30))

    def test_close_is_immediate(self):
        self.poll(0, "Overwatch")
        self.poll(10, "Overwatch")
        self.assertIsNone(self.poll(11, running=False))
        self.assertEqual(self.records()[0]["end_reason"], "client closed")

    def test_quit_logs_without_double_record(self):
        self.poll(0, "Where Winds Meet")
        self.poll(10, "Where Winds Meet")
        self.session.finish()
        self.session.finish()
        self.assertEqual(len(self.records()), 1)
        self.assertEqual(self.records()[0]["observed_seconds"], 10)


class ResolverTests(unittest.TestCase):
    def test_windows_and_mac_share_resolver(self):
        games = {"Overwatch": {"client_id": "356875221078245376"}}
        resolver = GameResolver(games, lambda _: None, lambda _: None)
        self.assertEqual(resolver.resolve("Overwatch®")["client_id"], games["Overwatch"]["client_id"])
        self.assertEqual(str(resolver.resolve("NieR: Automata Game of the YoRHa Edition")["steam_appid"]),
                         "524220")
    def test_ambiguous_app_ids_rejected(self):
        self.assertIsNone(match_apps("Overwatch", [
            {"name": "Overwatch", "id": "123"}, {"name": "Overwatch", "id": "456"}
        ]))
    def test_delayed_match_avoids_blocking(self):
        jobs = []
        resolver = GameResolver({}, lambda _: None,
                                lambda _: {"client_id": "123"}, start_worker=jobs.append)
        self.assertIsNone(resolver.resolve("New Game"))
        self.assertIsNone(resolver.resolve("New Game"))
        self.assertEqual(len(jobs), 1)
        jobs[0]()
        self.assertEqual(resolver.resolve("New Game")["client_id"], "123")


if __name__ == "__main__":
    unittest.main()
