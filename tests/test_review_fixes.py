"""Regression tests for the bugs found in the 2026-12-05 architecture review
(B-numbers refer to the review log in the user's vault)."""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from erudition import digest, hook_digest, hooks, launch, logline, pending, state
from erudition.interface import load_interface
from erudition.logline import Draft
from erudition.manifest import AutomationSpec, Manifest
from erudition.transcript import commit_messages

INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[log]
sources = ["manual", "auto:session@*", "auto:git"]
"""


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def vault(tmp_path):
    write(tmp_path / "System/note-interface.toml", INTERFACE)
    write(tmp_path / "Templates/Daily.md", "---\ntype: daily\n---\n\n## Log\n-\n\n## Notes\n")
    return tmp_path


@pytest.fixture
def interface(vault):
    return load_interface(vault, Manifest(notes_interface="System/note-interface.toml"))


# --- B3: commit messages from PowerShell and quoted operators ----------------------


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("git commit -m @'\nAdd thing\n\nBody\n'@", ["Add thing"]),
        ('git commit -m @"\nPS double\n"@ ; git push', ["PS double"]),
        ('git commit -m "fix; tidy"', ["fix; tidy"]),
        ('git commit -m "a && b" && git push', ["a && b"]),
        ('git add -A; git commit -m "one"; git commit -m "two"', ["one", "two"]),
        ('git commit -qam "clustered"', ["clustered"]),
        ("git commit --amend --no-edit", []),
        ('git commit -m "unbalanced', []),  # never ran: the shell rejects it
    ],
)
def test_commit_messages_shells(command, expected):
    assert commit_messages(command) == expected


# --- B1: the Stop scan survives emoji on Windows ------------------------------------


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)


def test_unsafe_daily_lines_reads_emoji(vault, interface):
    from erudition.git_utils import unsafe_daily_lines

    git(vault, "init", "-q", "-b", "main")
    git(vault, "config", "user.email", "t@example.com")
    git(vault, "config", "user.name", "T")
    git(vault, "config", "commit.gpgsign", "false")
    daily = write(vault / "Daily/2026-12/2026-12-05.md", "## Log\n- [[A]] ⚠️ 📝 old (manual)\n")
    git(vault, "add", "-A")
    git(vault, "commit", "-q", "-m", "seed")
    daily.write_text(
        daily.read_text(encoding="utf-8") + "- [[A]] 📝 mailed me@example.com ⚠️ (auto:session@win) ^a1\n",
        encoding="utf-8",
    )
    assert unsafe_daily_lines(vault, interface) == ["Daily/2026-12/2026-12-05.md: line(s) match email"]


# --- B2: an unreadable Daily never costs the session its context --------------------


def test_list_pending_reports_non_utf8_daily(vault, interface):
    (vault / "Daily/2026-12").mkdir(parents=True)
    (vault / "Daily/2026-12/2026-12-05.md").write_bytes(b"## Log (pending)\n- caf\xe9\n")
    items, errors = pending.list_pending(vault, interface, today=dt.date(2026, 12, 5))
    assert items == [] and len(errors) == 1 and "2026-12-05.md" in errors[0]


def test_session_start_keeps_context_with_a_broken_daily(vault, monkeypatch, capsys):
    for name in ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "ERU_AUTOMATION"):
        monkeypatch.delenv(name, raising=False)
    write(vault / "System/machines.toml", '[notes]\ninterface = "System/note-interface.toml"\n[automation]\nenabled = true\n')
    write(vault / "Memory/threads.md", "- a thread\n")
    today = dt.date.today()
    rel = f"Daily/{today:%Y-%m}/{today:%Y-%m-%d}.md"
    (vault / rel).parent.mkdir(parents=True, exist_ok=True)
    (vault / rel).write_bytes(b"## Log (pending)\n- caf\xe9\n")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))
    monkeypatch.setattr(hook_digest, "_launch", lambda argv, v: None)
    hooks.run_hook_cli(["hook", "session-start"], stdin_text="")
    payload = json.loads(capsys.readouterr().out)
    context = payload["hookSpecificOutput"]["additionalContext"]
    assert f"⚠️ {rel}" in context


def test_resolve_skips_unreadable_daily(vault, interface, monkeypatch):
    pending.add_pending(vault, interface, Draft("A", "did", "", "auto:session@win", "a1", "2026-12-05"))
    target = vault / "Daily/2026-12/2026-12-05.md"
    broken = target.read_bytes().replace(b"did", b"d\xe9d")  # Latin-1 byte: not UTF-8
    target.write_bytes(broken)
    report = pending.resolve_pending(vault, interface, approve=["a1"], today=dt.date(2026, 12, 5))
    assert report.approved == [] and report.unknown == ["a1"]
    assert target.read_bytes() == broken

    pending.add_pending(vault, interface, Draft("A", "did", "", "auto:session@win", "b2", "2026-12-06"))
    later = vault / "Daily/2026-12/2026-12-06.md"
    listed = pending.list_pending

    def then_broken(*args, **kwargs):  # the Daily turns unreadable between the listing and the lock
        found = listed(*args, **kwargs)
        later.write_bytes(later.read_bytes().replace(b"did", b"d\xe9d"))
        return found

    monkeypatch.setattr(pending, "list_pending", then_broken)
    report = pending.resolve_pending(vault, interface, approve=["b2"], today=dt.date(2026, 12, 6))
    assert report.approved == [] and report.unreadable == ["Daily/2026-12/2026-12-06.md (UnicodeDecodeError)"]


# --- B15: edits can't break the line shape; bad DAYS is a usage error --------------


def test_edit_is_neutralised(vault, interface):
    pending.add_pending(vault, interface, Draft("A", "did", "", "auto:session@win", "a1", "2026-12-05"))
    pending.resolve_pending(
        vault, interface, edits={"a1": "[[B|alias]] used [[X]] and ^ref → done → twice"}, today=dt.date(2026, 12, 5)
    )
    text = (vault / "Daily/2026-12/2026-12-05.md").read_text(encoding="utf-8")
    assert "- [[B]] used [X] and ref → done -> twice (auto:session@win) ^a1" in text


def test_pending_list_bad_days_is_usage(capsys):
    assert pending.run(["list", "abc"]) == 2
    assert pending.run(["list", "²"]) == 2  # a digit int() rejects


# --- B6: ### sub-headings and #tags stay inside ## Log -----------------------------


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("## Log\n### Morning\n- [[A]] did (manual)\n## Notes\n", True),
        ("## Log\n#tag line\n## Notes\n", True),
        ("## Log\n-\n\n## Notes\n- note\n", False),
        ("## Log\n### Morning\n\n## Notes\n", False),
        ("## Logbook\n- x\n", False),
    ],
)
def test_has_log_lines(tmp_path, body, expected):
    assert hook_digest._has_log_lines(write(tmp_path / "d.md", body)) is expected


# --- B9: every session hook is a no-op under ERU_AUTOMATION ------------------------


@pytest.mark.parametrize("sub", ["session-start", "stop", "session-end"])
def test_session_hooks_do_nothing_in_automation(monkeypatch, capsys, sub):
    monkeypatch.setenv("ERU_AUTOMATION", "1")
    monkeypatch.setattr("erudition.config.load_config", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("config loaded")))
    assert hooks.run_hook_cli(["hook", sub], stdin_text="{}") == 0
    out = capsys.readouterr()
    assert json.loads(out.out) == {} and out.err == ""


def test_guards_stay_on_in_automation(monkeypatch, capsys):
    monkeypatch.setenv("ERU_AUTOMATION", "1")
    stdin = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push --force"}})
    assert hooks.run_hook_cli(["hook", "git-guard"], stdin_text=stdin) == 2


# --- B4: a session resumed after midnight keeps its Daily --------------------------


def test_resumed_session_keeps_its_first_day(tmp_path, vault, interface):
    root = tmp_path.parent / f"{tmp_path.name}-code"  # outside the vault
    (root / "Widget").mkdir(parents=True)
    script = write(tmp_path / "fake.py", "import sys; r=sys.stdin.read(); print('{\"what\": \"Did %d things\"}' % r.count('- p'))")
    spec = AutomationSpec(enabled=True, projects={"Widget": "Widget"}, summarizer=f'"{sys.executable}" "{script}"')
    tdir = tmp_path / "t"

    def transcript(ended, n):
        recs = [{"type": "user", "cwd": str(root / "Widget"), "timestamp": "2026-12-05T10:00:00Z",
                 "message": {"content": f"p{i}"}} for i in range(n)]
        recs.append({"type": "assistant", "cwd": str(root / "Widget"), "timestamp": ended,
                     "message": {"content": [{"type": "text", "text": "ok"}]}})
        write(tdir / "s" / "abcdefab-1111-2222-3333-444444444444.jsonl", "\n".join(json.dumps(r) for r in recs))

    ctx = digest.Context(vault=vault, interface=interface, spec=spec, projects_root=root, transcripts_dir=tdir)
    first_end = dt.datetime(2026, 12, 5, 12, 0).astimezone()
    transcript(first_end.isoformat(), 1)
    digest.run_digest(ctx, session_id="abcdefab-1111-2222-3333-444444444444")
    next_day = first_end + dt.timedelta(days=1)
    transcript(next_day.isoformat(), 2)
    report = digest.run_digest(ctx, session_id="abcdefab-1111-2222-3333-444444444444")
    assert report.updated == ["abcdefab1111"]
    first = vault / f"Daily/{first_end:%Y-%m}/{first_end:%Y-%m-%d}.md"
    assert "Did 2 things" in first.read_text(encoding="utf-8")
    assert not (vault / f"Daily/{next_day:%Y-%m}/{next_day:%Y-%m-%d}.md").exists()


# --- B7: the digest lock: kept alive, and only its owner removes it ----------------


def test_run_lock_never_removes_another_runs_lock(tmp_path):
    lock = tmp_path / ".erudition" / digest.LOCK_NAME
    with digest._run_lock(tmp_path) as held:
        assert held
        lock.write_text("someone-else", encoding="utf-8")  # a takeover happened
    assert lock.read_text(encoding="utf-8") == "someone-else"
    lock.unlink()
    with digest._run_lock(tmp_path) as held:
        assert held
    assert not lock.exists()


def test_heartbeat_touches_lock(tmp_path):
    lock = write(tmp_path / "l", "x")
    old = time.time() - 1000
    os.utime(lock, (old, old))
    ctx = digest.Context(vault=tmp_path, interface=None, spec=AutomationSpec(), projects_root=tmp_path,
                         transcripts_dir=tmp_path, lock_path=lock)
    ctx.heartbeat()
    assert time.time() - lock.stat().st_mtime < 60


# --- B14 / B8: the log lock is re-entrant and survives a stale takeover -------------


def test_log_lock_is_reentrant(tmp_path):
    path = tmp_path / "x.lock"
    with logline.file_lock(path):
        with logline.file_lock(path):
            assert path.exists()
        assert path.exists()
    assert not path.exists()


def test_stale_lock_is_taken_over(tmp_path):
    path = write(tmp_path / "x.lock", "999999")
    old = time.time() - 3600
    os.utime(path, (old, old))
    with logline.file_lock(path):
        assert path.read_text() != "999999"
    assert not path.exists() and list(tmp_path.iterdir()) == []


def test_upsert_validates(vault, interface):
    bad = logline.upsert_log_line(vault, interface, Draft("A", "x", "", "nope", "git-1", "2026-12-05"))
    assert bad.status == "refused"
    no_id = logline.upsert_log_line(vault, interface, Draft("A", "x", "", "manual", "", "2026-12-05"))
    assert no_id.message == "Refused: upsert needs an id. Nothing written."


# --- B11: the detached digest gets the hook's vault ---------------------------------


def test_launch_passes_the_vault(tmp_path):
    out = tmp_path / "seen.txt"
    vault = tmp_path / "v"
    vault.mkdir()
    code = f"import os; open(r'{out}', 'w').write(os.environ.get('ERUDITION_VAULT_PATH', ''))"
    log = write(vault / ".erudition" / launch.LOG_NAME, "".join(f"{i}\n" for i in range(300)))
    launch.launch_detached([sys.executable, "-c", code], vault)
    for _ in range(100):
        if out.exists() and out.read_text():
            break
        time.sleep(0.1)
    assert out.read_text() == str(vault)
    assert (vault / ".erudition" / launch.LOG_NAME).exists()
    assert len(log.read_text().splitlines()) == 200


def test_trim_keeps_last_lines(tmp_path):
    log = write(tmp_path / "digest.log", "".join(f"{i}\n" for i in range(500)))
    launch._trim(log)
    lines = log.read_text().splitlines()
    assert len(lines) == 200 and lines[-1] == "499"


# --- B10: .erudition/ ignores itself ------------------------------------------------


def test_workdir_ignores_itself(tmp_path):
    from erudition.dailynote import ensure_workdir as ensure

    ensure(tmp_path / ".erudition")
    assert (tmp_path / ".erudition" / ".gitignore").read_text(encoding="utf-8").splitlines()[-1] == "*"
    ensure(tmp_path / "other")
    assert not (tmp_path / "other" / ".gitignore").exists()


def test_state_save_creates_ignored_workdir(tmp_path):
    state.save(tmp_path, {"last_run": None, "sessions": {}})
    assert (tmp_path / ".erudition" / ".gitignore").exists()


# --- bootstrap / doctor refuse a folder that isn't a vault --------------------------


def test_not_a_vault(tmp_path):
    from erudition.bootstrap import not_a_vault

    assert "not a vault" in not_a_vault(tmp_path)
    assert not_a_vault(tmp_path / "missing") == f"{tmp_path / 'missing'} is not a folder"
    (tmp_path / ".obsidian").mkdir()
    assert not_a_vault(tmp_path) is None
    other = tmp_path / "m"
    write(other / "System/machines.toml", "")
    assert not_a_vault(other) is None
    custom = tmp_path / "c"
    write(custom / "vault.toml", "")
    assert "not a vault" in not_a_vault(custom)
    assert not_a_vault(custom, "vault.toml") is None


def test_bootstrap_refuses_parent_folder(tmp_path, capsys):
    from erudition import bootstrap

    home = tmp_path / "home"
    home.mkdir()
    code = bootstrap.run(["--vault", str(tmp_path), "--home", str(home), "--yes"])
    assert code == 1 and "not a vault" in capsys.readouterr().out
    assert not (home / ".config").exists()


def test_doctor_flags_config_pointing_at_non_vault(tmp_path, monkeypatch, capsys):
    from erudition import doctor

    home = tmp_path / "home"
    write(home / ".config/erudition/erudition.toml", f"vault_path = '{tmp_path.as_posix()}'\n")
    monkeypatch.chdir(home)
    assert doctor.run(["--home", str(home)]) == 1
    assert "not a vault" in capsys.readouterr().out


# --- the detached digest opens no window on Windows ---------------------------------


@pytest.mark.skipif(sys.platform != "win32", reason="Windows console behaviour")
def test_launch_has_a_hidden_console(tmp_path):
    """A console-less process (DETACHED_PROCESS) makes Windows open a visible
    window for each console program it starts; the digest must instead own a
    console that is hidden, which its claude and git children share."""
    out = tmp_path / "console.txt"
    vault = tmp_path / "v"
    vault.mkdir()
    code = (
        # GetConsoleCP is 0 with no console attached; a hidden console has no
        # visible window (GetConsoleWindow may even be NULL for it).
        "import ctypes; k=ctypes.windll.kernel32; u=ctypes.windll.user32; h=k.GetConsoleWindow(); "
        "import sys; open(sys.argv[1], 'w').write(f'{k.GetConsoleCP() != 0} {bool(h and u.IsWindowVisible(h))}')"
    )
    launch.launch_detached([sys.executable, "-c", code, str(out)], vault)
    for _ in range(100):
        if out.exists() and out.read_text():
            break
        time.sleep(0.1)
    assert out.read_text() == "True False"


def test_launch_starts_inside_the_job_when_it_forbids_breakaway(tmp_path, monkeypatch):
    """A fake Popen stands in for a Windows job that refuses breakaway: green
    proves the retry's flags, not that Windows accepts them."""
    flags = {"CREATE_NEW_PROCESS_GROUP": 0x200, "CREATE_NO_WINDOW": 0x8000000, "CREATE_BREAKAWAY_FROM_JOB": 0x1000000}
    for name, value in flags.items():
        monkeypatch.setattr(launch.subprocess, name, value, raising=False)
    monkeypatch.setattr(launch.sys, "platform", "win32")
    seen = []

    def popen(argv, creationflags, **kwargs):
        seen.append(creationflags)
        if creationflags & 0x1000000:
            raise PermissionError("Access is denied")

    monkeypatch.setattr(launch.subprocess, "Popen", popen)
    launch.launch_detached(["x"], tmp_path)
    assert seen == [0x9000200, 0x8000200]


# --- sweep leftovers: current-folder detection, summariser process tree --------------


def test_bootstrap_finds_obsidian_vault_in_current_folder(tmp_path, monkeypatch, capsys):
    from erudition import bootstrap

    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.chdir(vault)
    bootstrap.run(["--home", str(home), "--yes", "--dry-run"])
    out = capsys.readouterr().out
    assert "no vault found" not in out and str(vault) in out


def test_doctor_prefers_obsidian_vault_in_current_folder(tmp_path, monkeypatch):
    from erudition import doctor

    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    home = tmp_path / "home"
    write(home / ".config/erudition/erudition.toml", f"vault_path = '{(tmp_path / 'other').as_posix()}'\n")
    monkeypatch.chdir(vault)
    assert doctor._find_vault(None, home) == vault.resolve()


def _alive(pid: int) -> bool:
    if sys.platform == "win32":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def test_summariser_timeout_kills_the_whole_tree(tmp_path):
    """A summarizer that hangs (as `claude` behind an npm .cmd shim can) is
    killed with every process it started, not only the top one."""
    from erudition.summarise import summarise

    pidfile = tmp_path / "child.pid"
    child = tmp_path / "child.py"
    child.write_text(f"import os, time\nopen(r'{pidfile}', 'w').write(str(os.getpid()))\ntime.sleep(120)\n")
    parent = tmp_path / "parent.py"
    parent.write_text(
        "import subprocess, sys, time\n"
        f"subprocess.Popen([sys.executable, r'{child}'])\n"
        "time.sleep(120)\n"
    )
    started = time.monotonic()
    result = summarise("record", "A", f'"{sys.executable}" "{parent}"', title="t", first_prompt="p", timeout=3)
    assert result.reason == "summarizer timed out"
    # A leftover child holding the output pipe used to stall this call until
    # the child exited on its own (here: 120 s).
    assert time.monotonic() - started < 30
    for _ in range(50):
        if pidfile.exists() and pidfile.read_text():
            break
        time.sleep(0.1)
    pid = int(pidfile.read_text())
    for _ in range(30):
        if not _alive(pid):
            break
        time.sleep(0.1)
    alive = _alive(pid)
    if alive:
        os.kill(pid, 9)
    assert not alive


def test_unsafe_daily_lines_sees_an_untracked_daily_in_a_new_folder(vault, interface):
    from erudition.git_utils import unsafe_daily_lines

    git(vault, "init", "-q", "-b", "main")
    git(vault, "config", "user.email", "t@example.com")
    git(vault, "config", "user.name", "T")
    git(vault, "config", "commit.gpgsign", "false")
    write(vault / "seed.md", "seed\n")
    git(vault, "add", "-A")
    git(vault, "commit", "-q", "-m", "seed")
    write(vault / "Daily/2026-12/2026-12-05.md", "## Log\n- [[A]] mailed me@example.com (auto:session@win) ^a1\n")
    assert unsafe_daily_lines(vault, interface) == ["Daily/2026-12/2026-12-05.md: line(s) match email"]


def test_unsafe_daily_lines_ignores_lines_already_committed(vault, interface):
    from erudition.git_utils import unsafe_daily_lines

    git(vault, "init", "-q", "-b", "main")
    git(vault, "config", "user.email", "t@example.com")
    git(vault, "config", "user.name", "T")
    git(vault, "config", "commit.gpgsign", "false")
    daily = write(vault / "Daily/2026-12/2026-12-05.md", "## Log\n- [[A]] mailed me@example.com (auto:session@win) ^a1\n")
    git(vault, "add", "-A")
    git(vault, "commit", "-q", "-m", "seed")
    daily.write_text(daily.read_text(encoding="utf-8") + "- [[A]] clean line (auto:session@win) ^b2\n", encoding="utf-8")
    assert unsafe_daily_lines(vault, interface) == []


def test_has_log_lines_reads_a_missing_daily_as_empty_and_raises_on_an_unreadable_one(tmp_path):
    """v11/03 fix 11: only a Daily that isn't there is an empty Log."""
    assert hook_digest._has_log_lines(tmp_path / "absent.md") is False
    folder = tmp_path / "d.md"
    folder.mkdir()
    with pytest.raises(OSError):
        hook_digest._has_log_lines(folder)
