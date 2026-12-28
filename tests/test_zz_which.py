import glob, os, sys
import test_hook_loads as T
from test_hook_loads import package, world
def test_which(package, world, monkeypatch):
    seen = {"guard": set(), "prompt": set()}
    paths = [os.environ.get("PY", "/none/%s/%s") % (v, v) for v in ("3.11", "3.12", "3.13", "3.14")]
    for path in [p for p in paths if os.path.exists(p)] + [sys.executable]:
        monkeypatch.setattr(T.sys, "executable", path)
        for account in ("tundra", "personal"):
            for command in ("git status", "ls -la | head -3", "uv run pytest -q tests/test_x.py 2>&1 | tail -5"):
                g = T.guard(package, world, command, account); seen["guard"] |= T._of_python(g)
            p = T.hook(package, world, "prompt", {"session_id": "s", "prompt": "what no hint names"}, account); seen["prompt"] |= T._of_python(p)
            print("\nWHICH", os.path.basename(path), account, T._own(g) ^ T.GUARD, T._own(p) ^ T.PROMPT, g.code, p.code, p.err[-200:], sorted(T._of_python(g)))
    print("\nWHICH guard:", " ".join(sorted(seen["guard"])))
    print("WHICH prompt beyond:", " ".join(sorted(seen["prompt"] - seen["guard"])))
