"""A manifest and lock written by this version, with one grant suggestion of
each kind accepted, still load in erudition-mcp 0.7.3 (v7 ticket 04, Q3).

Marked `compat` and left out of the default run: `pytest -m compat`. It
fetches 0.7.3 with `uv` into an isolated environment and runs it from a
fresh temp folder with `python -I`, so the local package is never imported.
Without `uv` or the network it skips; with ERUDITION_REQUIRE_COMPAT=1 (CI)
a skip is a failure."""

from __future__ import annotations

import os
import shutil
import subprocess
import tomllib

import pytest
from test_suggest import Answers, make, zone_notes

from erudition import access, access_cli
from erudition.manifest import load_manifest

pytestmark = pytest.mark.compat

OLD_VERSION = "0.7.3"
UV_TIMEOUT_SECONDS = 600

CHECK = f"""
import sys
from pathlib import Path

import erudition
from erudition import access
from erudition.manifest import load_manifest

assert erudition.__version__ == "{OLD_VERSION}", erudition.__version__
vault = Path(sys.argv[1])
manifest = load_manifest(vault)
lock = access.load_lock(vault)
assert isinstance(lock, access.AccessTable), lock
line = access.approval_line(vault, manifest)
assert line is None, line
print("erudition", erudition.__version__, "loaded the manifest and lock")
"""


def _unavailable(reason: str) -> None:
    if os.environ.get("ERUDITION_REQUIRE_COMPAT") == "1":
        pytest.fail(f"compat check required but unavailable: {reason}")
    pytest.skip(reason)


def _old(code: str, *args: str, cwd) -> subprocess.CompletedProcess:
    uv = shutil.which("uv")
    if uv is None:
        _unavailable("uv is not installed")
    environ = {k: v for k, v in os.environ.items() if not k.startswith(("ERUDITION_", "CLAUDE_", "VIRTUAL_ENV"))}
    return subprocess.run(
        [uv, "run", "--no-project", "--isolated", "--with", f"erudition-mcp=={OLD_VERSION}",
         "python", "-I", "-c", code, *args],
        cwd=cwd, capture_output=True, text=True, encoding="utf-8", env=environ, timeout=UV_TIMEOUT_SECONDS,
    )


def test_a_lock_with_accepted_suggestions_loads_in_0_7_3(tmp_path, monkeypatch):
    world = make(tmp_path, monkeypatch, files={"Shared/Alpha/Alpha.md": "# Alpha\n\n[[One]] [[Linked]]\n"})
    monkeypatch.setattr(access_cli.sys.stdin, "isatty", lambda: True, raising=False)
    answers = Answers("y", "y")
    access_cli.suggest_zone(world.vault, "shared/alpha", ask=answers)
    assert len(answers.prompts) == 2
    assert "Notes/Linked.md" in zone_notes(world, "shared/alpha")
    assert load_manifest(world.vault).access.accounts["acme"].allows("shared/beta", "read")
    access_cli.approve(world.vault, yes=True)
    assert tomllib.loads((world.vault / access.LOCK_PATH).read_text(encoding="utf-8"))["schema"] == access.SCHEMA

    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    probe = _old("import erudition; print(erudition.__version__)", cwd=elsewhere)
    if probe.returncode != 0:
        _unavailable(f"can't fetch erudition-mcp=={OLD_VERSION}: {probe.stderr.strip()[-500:]}")
    result = _old(CHECK, str(world.vault), cwd=elsewhere)
    print(result.stdout, end="")
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"erudition {OLD_VERSION} loaded the manifest and lock" in result.stdout
