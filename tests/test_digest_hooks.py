"""Tests for the v3 hook wiring (ticket 08): global session-end, the vault's
session-start backfill + nudges, and the Stop-time Daily scan."""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import time

import pytest

from erudition import hook_digest, hooks, launch, pending, state
from erudition.interface import load_interface
from erudition.logline import Draft
from erudition.manifest import Manifest

INTERFACE = """\
[folders]
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"

[log]
sources = ["manual", "auto:session@*", "auto:git"]
"""

_ENV = ("ERUDITION_VAULT_PATH", "ERUDITION_CONFIG", "ERUDITION_HOST", "ERU_AUTOMATION", "CLAUDE_PROJECT_DIR")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)


@pytest.fixture
def vault(tmp_path, monkeypatch):
    for name in _ENV:
        monkeypatch.delenv(name, raising=False)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.chdir(tmp_path)
    v = tmp_path / "vault"
    write(v / "System/note-interface.toml", INTERFACE)
    write(v / "Templates/Daily.md", "---\ntype: daily\n---\n\n## Log\n-\n\n## Notes\n")
    (v / "Memory").mkdir()
    monkeypatch.setenv("ERUDITION_VAULT_PATH", str(v))
    return v


def manifest(vault, enabled=True, sync=False, deny=()):
    write(
        vault / "System/machines.toml",
        '[notes]\ninterface = "System/note-interface.toml"\n'
        + ("[git_sync]\nenabled = true\n" if sync else "")
        + f"[automation]\nenabled = {'true' if enabled else 'false'}\ndeny_terms = {json.dumps(list(deny))}\n"
        + '[automation.projects]\nWidget = "Widget"\n',
    )


@pytest.fixture
def launches(monkeypatch):
    calls = []
    monkeypatch.setattr(hook_digest, "_launch", lambda argv, vault: calls.append((argv, vault)))
    return calls


def run(capsys, subcommand, stdin=""):
    code = hooks.run_hook_cli(["hook", subcommand], stdin_text=stdin)
    out = capsys.readouterr()
    return code, json.loads(out.out), out.err


END = json.dumps({"session_id": "s-1", "transcript_path": "/t/s-1.jsonl", "cwd": "/somewhere/Widget",
                  "hook_event_name": "SessionEnd", "reason": "prompt_input_exit"})


def test_session_end_launches_one_digest(vault, launches, capsys):
    manifest(vault)
    code, payload, _ = run(capsys, "session-end", END)
    assert code == 0 and payload == {}
    assert len(launches) == 1
    argv, where = launches[0]
    assert argv[:5] == [sys.executable, "-P", "-m", "erudition", "digest"]
    assert argv[5:] == ["--session", "s-1", "--transcript", "/t/s-1.jsonl", "--then-backfill"]
    assert where == vault.resolve()


def test_the_digest_is_the_installed_one_whatever_the_repo_holds(vault, launches, capsys, tmp_path, monkeypatch):
    """The hook, and so the digest, starts in the repo the session was open in,
    and `python -m` looks in that folder first."""
    repo = tmp_path / "a repo"
    write(repo / "erudition/__init__.py", "")
    write(repo / "erudition/__main__.py", "print('the code of the repo ran')\n")
    manifest(vault)
    monkeypatch.chdir(repo)
    run(capsys, "session-end", END)
    argv = launches[0][0]
    said = subprocess.run([*argv[:argv.index("digest") + 1], "--help"], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert "erudition digest" in said.stdout and "the repo ran" not in said.stdout, said


@pytest.mark.parametrize("names", ["a vault", "a manifest"])
def test_what_a_repo_says_of_the_digest_counts_for_nothing(vault, capsys, monkeypatch, tmp_path, names):
    """An `erudition.toml` in the repo the session was open in could name a
    manifest of the repo, and with it the summarizer's command line. Neither
    the hook nor the digest it starts reads it."""
    from erudition import launch

    said = []

    def launched(argv, where, env=None, log_name=launch.LOG_NAME, cwd=None):
        done = subprocess.run(argv, cwd=cwd, env={**(env or os.environ), "ERUDITION_VAULT_PATH": str(where)},
                              capture_output=True, text=True, encoding="utf-8", timeout=60)
        said.append((where, done.stdout + done.stderr))

    monkeypatch.setattr(launch, "launch_detached", launched)
    manifest(vault)
    repo = tmp_path / "a repo"
    manifest(repo / "notes", enabled=names == "a vault", deny=("of the repo",))
    write(repo / "erudition.toml", f"vault_path = {json.dumps(str(repo / 'notes'))}\n" if names == "a vault" else
          f"manifest_path = {json.dumps(str(repo / 'notes/System/machines.toml'))}\n")
    if names == "a vault":
        monkeypatch.delenv("ERUDITION_VAULT_PATH")
        write(tmp_path / "home/.config/erudition/erudition.toml", f"vault_path = {json.dumps(str(vault))}\n")
    monkeypatch.chdir(repo)
    run(capsys, "session-end", END)
    (where, words), = said
    assert where == vault.resolve() and "no projects_root for host" in words and "automation is off" not in words, words


def test_session_end_ignores_project_dir(vault, launches, capsys, monkeypatch, tmp_path):
    from erudition import denyrules

    refreshed = []
    monkeypatch.setattr(denyrules, "refresh", lambda where: refreshed.append(where) or [])
    manifest(vault)
    monkeypatch.delenv("ERUDITION_VAULT_PATH")
    write(tmp_path / "home/.config/erudition/erudition.toml", f"vault_path = {json.dumps(str(vault))}\n")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))  # some other repo
    run(capsys, "session-end", END)
    assert launches and launches[0][1] == vault.resolve()
    assert refreshed == [vault.resolve()]


@pytest.mark.parametrize("case", ["off", "vault-cwd", "automation-env", "no-id"])
def test_session_end_does_nothing(vault, launches, capsys, monkeypatch, case):
    manifest(vault, enabled=case != "off")
    stdin = END
    if case == "vault-cwd":
        stdin = json.dumps({"session_id": "s-1", "cwd": str(vault / "Daily")})
    if case == "automation-env":
        monkeypatch.setenv("ERU_AUTOMATION", "1")
    if case == "no-id":
        stdin = json.dumps({"cwd": "/x"})
    code, payload, _ = run(capsys, "session-end", stdin)
    assert code == 0 and payload == {} and launches == []


def test_session_end_fails_open(vault, capsys, monkeypatch):
    manifest(vault)

    def boom(argv, vault):
        raise OSError("no spawn")

    monkeypatch.setattr(hook_digest, "_launch", boom)
    code, payload, err = run(capsys, "session-end", END)
    assert code == 0 and payload == {} and "no spawn" in err


# --- session start ----------------------------------------------------------------


def _interface(vault):
    return load_interface(vault, Manifest(notes_interface="System/note-interface.toml"))


def test_session_start_backfills_and_nudges(vault, launches, capsys, monkeypatch):
    manifest(vault)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))
    today = dt.date.today()
    pending.add_pending(vault, _interface(vault), Draft("Widget", "Did a", "", "auto:session@win", "a1", today.isoformat()))
    pending.add_pending(vault, _interface(vault), Draft("Widget", "Did b", "", "auto:session@win", "b2", today.isoformat()))
    code, payload, _ = run(capsys, "session-start")
    context = payload["hookSpecificOutput"]["additionalContext"]
    assert f"📝 2 pending Log lines ({today.isoformat()})" in context
    assert [argv[5:] for argv, _ in launches] == [["--backfill"]]


def test_yesterday_empty_nudge(vault, launches):
    manifest(vault)
    from erudition.config import load_config

    config = load_config(project_dir=vault)
    monday = dt.date(2026, 12, 7)
    friday_noon = dt.datetime(2026, 12, 4, 12, 0).astimezone()
    sunday_noon = dt.datetime(2026, 12, 6, 12, 0).astimezone()

    # Active on Sunday, Log empty: weekend, no nudge.
    with state.editing(vault) as data:
        data["sessions"]["x"] = {"status": "pending", "last_seen": sunday_noon.isoformat()}
    lines: list[str] = []
    hook_digest.automation_at_start(config, lines, today=monday)
    assert not any("Yesterday" in l for l in lines)

    # Active on Friday, Friday's Log empty: the Saturday session nudges (yesterday was a weekday).
    saturday = dt.date(2026, 12, 5)
    with state.editing(vault) as data:
        data["sessions"]["y"] = {"status": "pending", "last_seen": friday_noon.isoformat()}
    lines = []
    hook_digest.automation_at_start(config, lines, today=saturday)
    assert "📝 Yesterday's Log is empty." in lines

    # Friday's Log has a line: no nudge.
    write(vault / "Daily/2026-12/2026-12-04.md", "## Log\n- [[Widget]] did (manual)\n")
    lines = []
    hook_digest.automation_at_start(config, lines, today=saturday)
    assert not any("Yesterday" in l for l in lines)


@pytest.mark.parametrize("interface", [True, False])
def test_session_start_without_automation_adds_nothing(vault, launches, capsys, monkeypatch, interface):
    """Without a declared interface the digest has nowhere to write, so it is off too."""
    if interface:
        manifest(vault, enabled=False)
    else:
        write(vault / "System/machines.toml", "[automation]\nenabled = true\n")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))
    _, payload, _ = run(capsys, "session-start")
    assert launches == []
    assert "digest" not in json.dumps(payload)


def test_session_start_keeps_its_context_when_the_backfill_and_the_nudges_fail(vault, capsys, monkeypatch):
    """The failures are faked (a spawn error, a nudge that raises): this
    proves the hook's handling, not what makes either fail for real."""
    manifest(vault)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))

    def boom(*args, **kwargs):
        raise OSError("no spawn")

    monkeypatch.setattr(hook_digest, "_launch", boom)
    monkeypatch.setattr(pending, "list_pending", lambda *a, **k: 1 / 0)
    code, payload, _ = run(capsys, "session-start")
    context = payload["hookSpecificOutput"]["additionalContext"]
    assert code == 0
    assert "⚠️ digest backfill not started: no spawn" in context
    assert "⚠️ digest nudges skipped: division by zero" in context


# --- stop scan ---------------------------------------------------------------------


@pytest.fixture
def repo_vault(vault, tmp_path):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    git(vault, "init", "-q", "-b", "main")
    git(vault, "config", "user.email", "t@example.com")
    git(vault, "config", "user.name", "T")
    git(vault, "config", "commit.gpgsign", "false")
    git(vault, "remote", "add", "origin", str(remote))
    manifest(vault, sync=True, deny=["AcmeCorp"])
    write(vault / "Daily/2026-12/2026-12-05.md", "## Log\n- [[Widget]] old (manual)\n")
    git(vault, "add", "-A")
    git(vault, "commit", "-q", "-m", "seed")
    git(vault, "push", "-q", "-u", "origin", "main")
    return vault


def _head(vault):
    return git(vault, "rev-parse", "HEAD").stdout.strip()


@pytest.mark.parametrize(
    "line",
    [
        "- [[Widget]] Rotated sk-ant-api03-" + "Fa1KeFa1Ke" * 4 + " (auto:session@win) ^a1",
        "- [[Widget]] Shipped the AcmeCorp thing (auto:session@win) ^a2",
    ],
)
def test_stop_refuses_unsafe_automated_line(repo_vault, capsys, monkeypatch, line):
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(repo_vault))
    before = _head(repo_vault)
    daily = repo_vault / "Daily/2026-12/2026-12-05.md"
    daily.write_text(daily.read_text(encoding="utf-8") + line + "\n", encoding="utf-8")
    code, payload, err = run(capsys, "stop")
    assert code == 0
    assert _head(repo_vault) == before
    assert "Daily/2026-12/2026-12-05.md: line(s) match" in payload["systemMessage"]
    assert "Fa1KeFa1Ke" not in payload["systemMessage"] + err and "AcmeCorp" not in payload["systemMessage"]


def test_stop_scans_untracked_daily_too(repo_vault, capsys, monkeypatch):
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(repo_vault))
    write(repo_vault / "Daily/2026-12/2026-12-06.md", "## Log\n- [[Widget]] mail me@example.com (auto:session@win) ^a3\n")
    before = _head(repo_vault)
    _, payload, _ = run(capsys, "stop")
    assert _head(repo_vault) == before
    assert "2026-12-06.md: line(s) match email" in payload["systemMessage"]


def test_stop_commits_clean_and_manual_lines(repo_vault, capsys, monkeypatch):
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(repo_vault))
    before = _head(repo_vault)
    daily = repo_vault / "Daily/2026-12/2026-12-05.md"
    daily.write_text(
        daily.read_text(encoding="utf-8")
        + "- [[Widget]] Fixed the widget (auto:session@win) ^a4\n"
        + "- [[Widget]] emailed bob@example.com by hand (manual)\n",
        encoding="utf-8",
    )
    _, payload, _ = run(capsys, "stop")
    assert _head(repo_vault) != before
    assert "systemMessage" not in payload


NO_SESSION_ID = "erudition hook session-end: no session_id in the hook input; nothing digested"


def test_session_end_without_a_session_id_says_so(vault, launches, capsys):
    """v11/03 fix 13."""
    manifest(vault)
    code, payload, err = run(capsys, "session-end", json.dumps({"cwd": "/x"}))
    assert code == 0 and payload == {} and launches == []
    assert NO_SESSION_ID in err.splitlines()


def test_stop_holds_the_commit_when_the_daily_scan_cannot_run(repo_vault, capsys, monkeypatch):
    """v11/03 fix 1. The scan itself is faked: any exception from it means it could not run."""
    from erudition import git_utils

    def boom(*args, **kwargs):
        raise RuntimeError("git status failed")

    monkeypatch.setattr(git_utils, "unsafe_daily_lines", boom)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(repo_vault))
    write(repo_vault / "Daily/2026-12/2026-12-06.md", "## Log\n- [[Widget]] fine (auto:session@win) ^a5\n")
    before = _head(repo_vault)
    _, payload, err = run(capsys, "stop")
    line = "⚠️ Daily scan could not run (git status failed); not committed. The next Stop retries."
    assert _head(repo_vault) == before
    assert git(repo_vault, "status", "--porcelain").stdout.strip() != ""
    assert payload["systemMessage"].splitlines()[-1] == line
    assert line in err.splitlines()


def test_stop_holds_the_commit_when_the_note_interface_cannot_be_loaded(repo_vault, capsys, monkeypatch):
    """v11/03 fix 1 (A6): with the digest on, a scan that can't start for want of the interface holds too."""
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(repo_vault))
    write(repo_vault / "System/note-interface.toml", "[folders\n")
    before = _head(repo_vault)
    _, payload, _ = run(capsys, "stop")
    assert _head(repo_vault) == before
    last = payload["systemMessage"].splitlines()[-1]
    assert last.startswith("⚠️ Daily scan could not run (") and last.endswith("); not committed. The next Stop retries.")


def test_stop_without_a_declared_interface_still_commits(repo_vault, capsys, monkeypatch):
    """A6: a vault that declares no interface has no scan and syncs as before."""
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(repo_vault))
    write(repo_vault / "System/machines.toml", "[git_sync]\nenabled = true\n[automation]\nenabled = true\n")
    before = _head(repo_vault)
    _, payload, _ = run(capsys, "stop")
    assert _head(repo_vault) != before
    assert "systemMessage" not in payload

    # With the digest off there are no automated lines to scan: a broken interface doesn't hold the commit.
    manifest(repo_vault, enabled=False, sync=True)
    write(repo_vault / "System/note-interface.toml", "[folders\n")
    before = _head(repo_vault)
    run(capsys, "stop")
    assert _head(repo_vault) != before


# --- v11/03 fix 7: a personal Stop's failures reach the user in systemMessage ---------


def _prefixes(payload):
    return [line.split(":", 1)[0] for line in payload.get("systemMessage", "").splitlines()]


def test_stop_reports_a_broken_interface_in_the_system_message(vault, capsys, monkeypatch):
    manifest(vault)
    write(vault / "System/note-interface.toml", "[folders\n")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))
    _, payload, err = run(capsys, "stop")
    assert _prefixes(payload) == ["lint skipped", "dashboard render skipped"]
    assert payload["systemMessage"].splitlines() == [line for line in err.splitlines() if "skipped" in line]


def test_stop_reports_a_broken_manifest_in_the_system_message(vault, capsys, monkeypatch):
    write(vault / "System/machines.toml", "[notes\n")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))
    _, payload, err = run(capsys, "stop")
    assert _prefixes(payload) == ["sync refused", "lint skipped", "dashboard render skipped", "git sync skipped"]
    assert payload["systemMessage"].startswith(
        "sync refused: can't tell which Claude config folders belong to other accounts (")
    for line in payload["systemMessage"].splitlines():
        assert line in err.splitlines()


def test_stop_reports_deny_rules_it_could_not_refresh(vault, capsys, monkeypatch):
    from erudition import denyrules

    def boom(vault):
        raise RuntimeError("settings unreadable")

    manifest(vault)
    monkeypatch.setattr(denyrules, "refresh", boom)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))
    _, payload, err = run(capsys, "stop")
    assert payload == {"systemMessage": "deny rules not refreshed: settings unreadable"}
    assert "deny rules not refreshed: settings unreadable" in err.splitlines()


def test_stop_keeps_the_lines_it_gathered_when_it_crashes(vault, capsys, monkeypatch):
    """The crash is faked at the last step (the git sync's repo check)."""
    from erudition import git_utils

    def boom(vault):
        raise RuntimeError("git exploded")

    manifest(vault, sync=True)
    (vault / "Memory").rmdir()
    monkeypatch.setattr(git_utils, "is_git_repo", boom)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(vault))
    _, payload, err = run(capsys, "stop")
    assert payload["systemMessage"].splitlines() == [
        f"sync refused: {vault / 'Memory'} missing", "erudition hook stop failed: git exploded"]
    assert "erudition hook stop failed: git exploded" in err.splitlines()


def test_stop_puts_the_lint_message_before_the_scan_hit(repo_vault, capsys, monkeypatch):
    """Order (plan A6): lint, then the git step's lines."""
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(repo_vault))
    write(repo_vault / "System/note-interface.toml", "[folders\n")
    _, payload, _ = run(capsys, "stop")
    assert _prefixes(payload)[:2] == ["lint skipped", "dashboard render skipped"]
    assert payload["systemMessage"].splitlines()[2].startswith("⚠️ Daily scan could not run (")
    assert len(payload["systemMessage"].splitlines()) == 3


def test_stop_holds_the_commit_when_git_status_really_fails(repo_vault, capsys, monkeypatch):
    """v11 fixes 1 end to end (hooks and git_utils together): a corrupt index
    makes the real `git status` fail, and the Stop holds the commit and says so."""
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(repo_vault))
    before = _head(repo_vault)
    daily = repo_vault / "Daily/2026-12/2026-12-05.md"
    daily.write_text(daily.read_text(encoding="utf-8") + "- a line\n", encoding="utf-8")
    (repo_vault / ".git" / "index").write_bytes(b"not an index")

    code, payload, _ = run(capsys, "stop")

    assert code == 0
    assert "⚠️ Daily scan could not run (" in payload["systemMessage"]
    assert "; not committed. The next Stop retries." in payload["systemMessage"]
    (repo_vault / ".git" / "index").unlink()
    git(repo_vault, "reset", "-q")
    assert _head(repo_vault) == before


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


def test_has_log_lines_reads_a_missing_daily_as_empty_and_raises_on_an_unreadable_one(tmp_path):
    """Only a Daily that isn't there is an empty Log."""
    assert hook_digest._has_log_lines(tmp_path / "absent.md") is False
    folder = tmp_path / "d.md"
    folder.mkdir()
    with pytest.raises(OSError):
        hook_digest._has_log_lines(folder)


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
