"""A doctor of the OLD version that begins before the NEW version's check and
ends after it, as the page's server of 0.26.2 did on Windows. Real processes,
a home and a vault of their own in a temporary folder.

    SCRATCH=<a folder> python specs/v25/evidence/olddoctor.py <old code> <old number> <new code> <new number> [back]

From the repo's root. The code is a folder that holds `erudition/` as 0.26.3
has it or later (`git archive v0.26.3`); the number is what it is to say it
is. With `back` the old version is the newer one: the machine goes back. macOS
and Linux.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

old_code, old, new_code, new = sys.argv[1:5]
sys.path.insert(0, str(Path.cwd() / "tests"))
import ui_world  # noqa: E402
from erudition.manifest import DEFAULT_MANIFEST_PATH  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="olddoctor-", dir=os.environ["SCRATCH"])).resolve()
mp = pytest.MonkeyPatch()
try:
    vault = ui_world.build(tmp, mp)
    (tmp / "home/.claude-acme").mkdir()
    ui_world.write(vault, "System/pins.toml", f'[erudition]\nversion = "{new}"\n')
    manifest = vault / DEFAULT_MANIFEST_PATH
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        "[git_sync]", '[automation]\nenabled = true\n\n[bootstrap]\nskills_dir = "System/skills"\n\n[git_sync]'), encoding="utf-8")
    ui_world.write(vault, "System/skills/recipes/SKILL.md", "---\nname: recipes\n---\n")
    programs = tmp / "bin"
    programs.mkdir()
    (programs / "claude").write_text('#!/bin/sh\nsleep "${SLOW:-0}"\nexit 1\n')
    (programs / "claude").chmod(0o755)
    for path in (vault / ".erudition/doctor").rglob("*.json"):
        path.unlink()
    home = tmp / "home/.local/share/erudition"
    env = {**os.environ, "PATH": f"{programs}:/usr/bin:/bin", "ERUDITION_HOME": str(home)}

    def code(folder: str, number: str, name: str) -> Path:
        place = tmp / name
        shutil.copytree(Path(folder) / "erudition", place / "erudition", ignore=shutil.ignore_patterns("__pycache__"))
        init = place / "erudition/__init__.py"
        init.write_text(init.read_text().replace('__version__ = "0.26.3"', f'__version__ = "{number}"'))
        assert f'"{number}"' in init.read_text()
        return place

    old_place, new_place = code(old_code, old, "old"), code(new_code, new, "new")

    def doctor(place: Path, account: str | None, slow: float = 0) -> subprocess.Popen:
        argv = [sys.executable, "-P", "-m", "erudition", "doctor", "--json", "--vault", str(vault), *(["--scope", account] if account else [])]
        return subprocess.Popen(argv, env={**env, "PYTHONPATH": str(place), "SLOW": str(slow)}, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=tmp)

    def says(what: str) -> None:
        kept = {path.stem: json.loads(path.read_text())["erudition"] for path in (vault / ".erudition/doctor").rglob("*.json")}
        ask = ("from pathlib import Path; from erudition import doctor, upgrade; import json, sys\n"
               f"vault = Path({str(vault)!r})\n"
               f"for one in upgrade.left_to_do({new!r}, vault): print('  left:', getattr(one, 'line', one))\n"
               "for account in (None, 'acme'): print('  session:', doctor.doctor_line_for(vault, account))")
        print(f"{what}\n  results by: {kept}")
        done = subprocess.run([sys.executable, "-P", "-c", ask], env={**env, "PYTHONPATH": str(new_place)}, capture_output=True, text=True, cwd=tmp)
        print(done.stdout, done.stderr, sep="", end="")

    if len(sys.argv) > 5:
        home.mkdir(parents=True)
        (home / "state.json").write_text(json.dumps({"result": "installing", "from": old, "to": new, "check": None, "at": "2026-12-31T12:00:00+08:00",
                                                     "previous": old, "held": None}))
    before = [doctor(old_place, account, slow=4) for account in (None, "acme")]
    time.sleep(1.5)
    assert all(run.poll() is None for run in before), "the old doctor is over already"
    for account in (None, "acme"):
        run = doctor(new_place, account)
        run.communicate(timeout=30)
    assert all(run.poll() is None for run in before), "the old doctor ended before the new version's check"
    says(f"after {new}'s own check, {old}'s doctor still at work:")
    for run in before:
        run.communicate(timeout=30)
    says(f"once {old}'s doctor has ended too:")
finally:
    mp.undo()
    shutil.rmtree(tmp)
