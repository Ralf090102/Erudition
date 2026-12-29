"""Eval 6 of v23/13: Stops with one changed note and starts, on a vault of 1,000 notes with a remote on the same disk,
of several installed versions in turns. STOP_PROGRAMS: JSON of name -> path of an `erudition`."""
import datetime as dt
import json
import os
import statistics
import subprocess
import sys
import time

import test_hook_inputs
from conftest import approve
from test_hook_inputs import MANIFEST, git, write

from erudition import hook_account

PROGRAMS = json.loads(os.environ["STOP_PROGRAMS"])
TIMES = int(os.environ.get("STOP_TIMES", "10"))
SHARED = "[git_sync]\nenabled = true\n\n" + MANIFEST
WAITS = float(os.environ.get("STOP_REMOTE_WAITS", "0"))
"""How long the remote thinks before it answers a fetch."""
TODAY = f"Daily/{dt.date.today()}.md"


def test_times(tmp_path, monkeypatch, capsys):
    world = test_hook_inputs.build(tmp_path, monkeypatch, capsys)
    vault, remote = world.vault, tmp_path / "remote.git"
    write(vault / "System/machines.toml", SHARED.format(code=(tmp_path / "code").as_posix()))
    write(vault / ".gitattributes", "Daily/** merge=union\n")
    write(vault / ".gitignore", "CURRENT.md\nDashboard.md\nSystem/Installed.md\n.erudition/\n")
    write(vault / TODAY, "## Log\n")
    write(vault / "Memory/MEMORY.md", "")
    write(tmp_path / "home/.claude-acme/settings.json", "{}\n")
    for n in range(960):
        links = " ".join(f"[[Note {(n * k + 7) % 960}]]" for k in range(1, 6))
        write(vault / f"{f'01-Projects/P{n % 40}' if n % 5 == 0 else f'02-Areas/A{n % 60}'}/Note {n}.md",
              f"---\ntype: note\n---\n\n# Note {n}\n\n{links}\n" + "Some text of the note, a line.\n" * 40)
    for n in range(8):
        repo = tmp_path / f"code/Repo{n}"
        repo.mkdir(parents=True)
        git(repo, "init", "-q")
        git(repo, "remote", "add", "origin", f"https://github.com/me/Repo{n}.git")
    approve(vault)
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    git(vault, "init", "-q", "-b", "main")
    git(vault, "remote", "add", "origin", str(remote))
    for name, value in (("user.name", "T"), ("user.email", "t@example.com"), ("commit.gpgsign", "false"), ("core.autocrlf", "false")):
        git(vault, "config", name, value)
    git(vault, "add", "-A")
    git(vault, "commit", "-q", "-m", "seed")
    git(vault, "push", "-q", "-u", "origin", "main")
    if WAITS:
        waits = tmp_path / "waits"
        waits.write_text(f'#!/bin/sh\nsleep {WAITS}\nexec git-upload-pack "$@"\n', encoding="utf-8")
        waits.chmod(0o755)
        git(vault, "config", "remote.origin.uploadpack", waits.as_posix())
    hook_account.refresh_deny_rules(vault)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    note = vault / "02-Areas/A1/Note 1.md"
    took: dict[tuple[str, str], list[float]] = {}

    def run(name, hook, n, **given):
        scope = ["--scope", world.viewer] if world.viewer != "personal" else []
        stdin = json.dumps(world.stdin(cwd=str(vault), session_id=f"{name}-{hook}-{n}", **given))
        began = time.perf_counter()
        done = subprocess.run([*([PROGRAMS[name]] if isinstance(PROGRAMS[name], str) else PROGRAMS[name]), *([] if not isinstance(PROGRAMS[name], str) else ["hook"]), hook, *scope], input=stdin, capture_output=True, text=True, encoding="utf-8", timeout=60)
        ms = (time.perf_counter() - began) * 1000
        assert done.returncode == 0 and "Traceback" not in done.stderr, done.stderr
        return ms, done.stdout

    said = {}
    for viewer in ("personal", "acme"):
        world.viewer = viewer
        if viewer == "acme":
            monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "home/.claude-acme"))
        note = vault / ("02-Areas/A1/Note 1.md" if viewer == "personal" else "01-Projects/my-app/Plans.md")
        for n in range(-1, TIMES):
            for name in PROGRAMS:
                for hook in ("stop", "session-start"):
                    if hook == "stop":
                        write(note, f"# Note 1\n\nChanged {n} by {name}.\n")
                    ms, said[viewer, hook, name] = run(name, hook, n, **({"source": "startup"} if hook == "session-start" else {}))
                    if n >= 0:
                        took.setdefault((viewer, hook, name), []).append(ms)
                    time.sleep(0.5 + 2 * WAITS if hook == "session-start" else 0)
    first = next(iter(PROGRAMS))
    with capsys.disabled():
        print(f"\n{sys.platform}, load {os.getloadavg()[0]:.1f}, {TIMES} each in turns" if hasattr(os, "getloadavg") else "")
        for (viewer, hook, name), ms in took.items():
            base = statistics.median(took[viewer, hook, first])
            print(f"{viewer:9}{hook:14}{name:12} median {statistics.median(ms):5.0f} ms  least {min(ms):5.0f}  most {max(ms):5.0f}  {statistics.median(ms) / base:4.0%}")
