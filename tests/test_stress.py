"""v4/04: real OS processes and real git against one temp vault.

The historical races (`index.lock`, detached processes) came from real
subprocesses on Windows, which threads in one process can't reproduce. Eight
workers append Log lines and edit one shared note through the MCP tools,
the Stop hook runs in a loop, an obsidian-git stand-in commits in a loop, and
one more worker is killed while it holds the writer lock, which the others
take over at once because its holder is dead. If the eight finish before
the victim holds the lock, a late worker started after the kill still takes
it over, so a dead holder's lock never outlives the run. Capped at 60 s; a
failure part-way stops every process the test started.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from erudition import logline

# Real processes, locks and timing: never two of this group at once under xdist (v12 D8).
pytestmark = pytest.mark.xdist_group("serial-locks")

DAY = "2026-12-05"
DAILY = "Daily/2026-12/2026-12-05.md"
MARKER = "<!--m-->"
BASE = f"---\ntype: daily\ndate: {DAY}\n---\n\n# {DAY}\n\n## Log\n-\n\n## Notes\n{MARKER}\n"
INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[log]
sources = ["manual"]
"""
MANIFEST = '[notes]\ninterface = "System/note-interface.toml"\n\n[git_sync]\nenabled = true\n'
WORKERS = 8
LINES = 20
CAP_SECONDS = 60
# The Stop hook's warnings when sync_at_stop's add or commit fails (git_utils).
GIT_FAILURES = ("git add failed", "git commit failed")

WORKER = """
import sys, time
from erudition import server
worker, lines = sys.argv[1], int(sys.argv[2])

def retried(call, ok):
    # A "locked" answer (another writer holding the lock past the wait) is
    # retried, as an agent told "Try again" would.
    for attempt in range(100):
        result = call()
        if result.startswith(ok):
            return
        time.sleep(0.05)
    sys.exit(f"worker {worker}: {result}")

for i in range(lines):
    retried(lambda: server.append_log_line("Alpha", f"w{worker}-line{i}", date="%(day)s"), "Logged")
    if i == lines // 2:
        retried(lambda: server.str_replace_in_note("%(daily)s", "%(marker)s", f"marker-w{worker}\\n%(marker)s"), "Written")
""" % {"day": DAY, "daily": DAILY, "marker": MARKER}

# Appends a few lines, then dies holding the writer lock the way a writer
# killed between its read and its write would.
VICTIM = """
import os, time
from erudition import logline, server
for i in range(5):
    server.append_log_line("Alpha", f"victim-line{i}", date="%(day)s")
with logline.vault_lock(os.environ["ERUDITION_VAULT_PATH"]):
    print("holding", flush=True)
    time.sleep(120)
""" % {"day": DAY}

OBSIDIAN_GIT = """
import subprocess, sys, time
from pathlib import Path
vault, stop = sys.argv[1], Path(sys.argv[2])
def git(*args):
    subprocess.run(["git", "-C", vault, *args], capture_output=True, timeout=30)
while not stop.exists():
    git("add", "-A")
    git("commit", "-q", "-m", "obsidian-git")
    time.sleep(0.05)
"""

STOP_LOOP = """
import subprocess, sys
from pathlib import Path
stop = Path(sys.argv[1])
while not stop.exists():
    r = subprocess.run([sys.executable, "-m", "erudition", "hook", "stop"], input="{}",
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    sys.stderr.write(r.stderr)
    if r.returncode != 0:
        sys.exit(f"stop hook exited {r.returncode}")
"""


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", timeout=30, check=True
    ).stdout


@pytest.fixture
def world(tmp_path):
    vault = tmp_path / "vault"
    for rel, text in {
        "System/machines.toml": MANIFEST,
        "System/note-interface.toml": INTERFACE,
        "Templates/Daily.md": BASE,
        DAILY: BASE,
        "01-Projects/Alpha/Alpha.md": "---\ntype: project\n---\n",
        "Memory/MEMORY.md": "",
        ".gitignore": ".erudition/\n",
    }.items():
        path = vault / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True, timeout=30)
    subprocess.run(["git", "init", "-q", "-b", "main", str(vault)], check=True, timeout=30)
    for key, value in [("user.name", "T"), ("user.email", "t@example.com"), ("commit.gpgsign", "false"), ("core.autocrlf", "false")]:
        _git(vault, "config", key, value)
    _git(vault, "add", "-A")
    _git(vault, "commit", "-q", "-m", "seed")
    _git(vault, "remote", "add", "origin", str(remote))
    _git(vault, "push", "-q", "-u", "origin", "main")

    home = tmp_path / "home"
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ERUDITION_", "CLAUDE_"))}
    env.update(
        ERUDITION_VAULT_PATH=str(vault), CLAUDE_PROJECT_DIR=str(vault), HOME=str(home), USERPROFILE=str(home),
        PYTHONIOENCODING="utf-8",
    )
    return vault, remote, env, tmp_path / "stop-flag"


def _spawn(code: str, env: dict, *args: str) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-c", code, *args], env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
    )


def _finish(proc: subprocess.Popen, deadline: float) -> tuple[int, str]:
    try:
        _, err = proc.communicate(timeout=max(1.0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        proc.kill()
        _, err = proc.communicate(timeout=10)
        return -1, f"still running at the {CAP_SECONDS} s cap\n{err}"
    return proc.returncode, err


def _kill_while_holding_the_lock(victim: subprocess.Popen) -> None:
    """Terminate the victim once it holds the writer lock, so the other
    writers must take over a lock left by a dead process."""
    assert victim.stdout is not None
    line = victim.stdout.readline().strip()
    if line != "holding":
        pytest.fail(f"the victim never held the writer lock: {line!r} {victim.communicate(timeout=10)[1][-500:]}")
    victim.terminate()
    victim.communicate(timeout=10)


@pytest.mark.stress
def test_real_processes_lose_nothing(world):
    vault, remote, env, stop_flag = world
    start = time.monotonic()
    deadline = start + CAP_SECONDS

    started: list[subprocess.Popen] = []

    def spawn(code: str, *args: str) -> subprocess.Popen:
        started.append(_spawn(code, env, *args))
        return started[-1]

    try:
        background = {
            "obsidian-git": spawn(OBSIDIAN_GIT, str(vault), str(stop_flag)),
            "stop-hook": spawn(STOP_LOOP, str(stop_flag)),
        }
        victim = spawn(VICTIM)
        workers = {f"worker {n}": spawn(WORKER, str(n), str(LINES)) for n in range(WORKERS)}

        _kill_while_holding_the_lock(victim)
        workers["worker late"] = spawn(WORKER, str(WORKERS), str(LINES))

        results = {name: _finish(proc, deadline) for name, proc in workers.items()}
        stop_flag.write_text("done", encoding="utf-8")
        results.update({name: _finish(proc, deadline) for name, proc in background.items()})
    finally:
        stop_flag.write_text("done", encoding="utf-8")
        for proc in started:
            if proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=10)
    elapsed = time.monotonic() - start

    failed = {name: err[-500:] for name, (code, err) in results.items() if code != 0}
    assert not failed, f"after {elapsed:.1f} s: {failed}"
    stop_stderr = results["stop-hook"][1]
    assert not [w for w in GIT_FAILURES if w in stop_stderr], stop_stderr[-2000:]

    final = subprocess.run(
        [sys.executable, "-m", "erudition", "hook", "stop"], input="{}", env=env,
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
    )
    assert final.returncode == 0 and not [w for w in GIT_FAILURES if w in final.stderr], final.stderr

    text = (vault / DAILY).read_text(encoding="utf-8")
    assert text.startswith("---\n") and "\n## Log\n" in text and MARKER in text, f"torn Daily note:\n{text[:500]}"
    for n in range(WORKERS + 1):
        for i in range(LINES):
            assert text.count(logline.format_line("Alpha", f"w{n}-line{i}")) == 1, f"w{n}-line{i}"
        assert text.count(f"marker-w{n}\n") == 1, f"marker-w{n}"

    assert not (vault / ".git" / "index.lock").exists()
    assert sorted(p.name for p in (vault / ".erudition").glob("*.lock")) == []
    assert _git(vault, "status", "--porcelain") == ""
    assert _git(vault, "rev-parse", "HEAD") == _git(remote, "rev-parse", "main")
    assert elapsed < CAP_SECONDS, f"{elapsed:.1f} s"
