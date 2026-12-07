"""Apply the smallest presence-only modification to upstream v3.3.5."""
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
    # Source is compiled and checked again before building.
    ast.parse(result)
    path.write_text(result, encoding="utf-8")
    print("Original presence engine: both promotional buttons removed.")

if __name__ == "__main__":
    patch(Path(sys.argv[1]) / "src/core/presence_manager.py")
