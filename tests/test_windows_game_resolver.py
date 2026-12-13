import ast
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Windows"))
from game_resolver import GameResolver, match_apps, title_key

class ResolverTests(unittest.TestCase):
    def make(self, games=None, responses=()):
        self.now = 100
        self.jobs = []
        self.saved = []
        self.lookups = []
        vals = iter(responses)
        def lookup(name):
            self.lookups.append(name)
            return next(vals)
        return GameResolver(games if games is not None else {}, self.saved.append,
                            lookup, clock=lambda: self.now, start_worker=self.jobs.append)

    def test_nier_stale_config_offline(self):
        name = "NieR: Automata Game of the YoRHa Edition"
        r = self.make({name: {"steam_appid": None, "image": "steam"}})
        game = r.resolve(name)
        self.assertEqual(game["client_id"], "363425276300099584")
        self.assertEqual(game["steam_appid"], 524220)
        self.assertEqual(game["name"], name)
        self.assertEqual(len(self.saved), 1)
        self.assertEqual(self.jobs, [])

    def test_normalized_existing_entry(self):
        r = self.make({"Example™: Game": {"client_id": "123", "steam_appid": 45}})
        self.assertEqual(r.resolve("Example Game")["client_id"], "123")
        self.assertEqual(self.jobs, [])

    def test_keep_existing_mapping(self):
        r = self.make({"NieR:Automata": {"client_id": "100", "steam_appid": 524220}})
        self.assertEqual(r.resolve("NieR:Automata")["client_id"], "100")

    def test_async_dedup_and_retry_after_two_failures(self):
        r = self.make(responses=[None, None, {"client_id": "123"}])
        for _ in range(20):
            self.assertIsNone(r.resolve("New Game"))
        self.assertEqual(len(self.jobs), 1)
        self.jobs.pop()()
        self.assertIsNone(r.resolve("New Game"))
        self.now += 60
        self.assertIsNone(r.resolve("New Game"))
        self.jobs.pop()()
        self.assertIsNone(r.resolve("New Game"))
        self.now += 120
        r.resolve("New Game")
        self.jobs.pop()()
        self.assertEqual(r.resolve("New Game")["client_id"], "123")
        self.assertEqual(len(self.lookups), 3)

    def test_switch_game_while_lookup_pending(self):
        r = self.make({"Other": {"client_id": "555"}}, [{"client_id": "123"}])
        r.resolve("New Game")
        self.assertEqual(r.resolve("Other")["client_id"], "555")
        self.jobs.pop()()
        self.assertEqual(r.resolve("Other")["client_id"], "555")
        self.assertEqual(r.resolve("New Game")["client_id"], "123")

    def test_ambiguous_names_and_sequels(self):
        apps = [{"name": "Game 2", "id": "123"}, {"name": "Game 3", "id": "456"},
                {"name": "Game II", "aliases": ["Game 2"], "id": "789"}]
        self.assertIsNone(match_apps("Game 2", apps))
        self.assertIsNone(match_apps("Game", apps))
        self.assertEqual(match_apps("Game 3™", apps)["client_id"], "456")

    def test_lobby_not_resolved(self):
        r = self.make()
        for name in ("GeForce NOW", "NVIDIA GeForce NOW", "Games", ""):
            self.assertIsNone(r.resolve(name))
        self.assertFalse(self.jobs)

    def test_patch_removes_blocking_search_and_duplicate_match(self):
        spec = importlib.util.spec_from_file_location("windows_patch", ROOT / "Windows/patch_upstream.py")
        patch = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(patch)
        source = ROOT / "upstream/src/core/presence_manager.py"
        if not source.exists():
            self.skipTest("Pinned upstream source is not included in the installer repo")
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "presence_manager.py"
            target.write_bytes(source.read_bytes())
            patch.patch(target)
            tree = ast.parse(target.read_text())
            detector = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "find_active_game")
            names = {n.id for n in ast.walk(detector) if isinstance(n, ast.Name)}
            attrs = {n.attr for n in ast.walk(detector) if isinstance(n, ast.Attribute)}
            self.assertNotIn("find_steam_appid_by_name", names)
            self.assertNotIn("_ensure_discord_match", attrs)
            self.assertIn("resolve_detected_game", attrs)

if __name__ == "__main__":
    unittest.main()
