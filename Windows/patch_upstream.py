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
    # Source is compiled and checked again before building.
    ast.parse(result)
    path.write_text(result, encoding="utf-8")
    print("Original presence engine: promotional buttons removed; local-first game resolver enabled.")

if __name__ == "__main__":
    patch(Path(sys.argv[1]) / "src/core/presence_manager.py")
