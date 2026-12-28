"""Tests for erudition/summarise.py (v3 ticket 06), with a fake summarizer script."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

import pytest

from erudition.manifest import DEFAULT_SUMMARIZER, load_manifest
from erudition.summarise import PROMPT, Summary, SummaryRefused, _command, cut, is_claude, parse_summarizer, summarise

FAKE = r'''
import json, os, sys, pathlib
prompt = sys.stdin.read()
mode = sys.argv[1]
log = pathlib.Path(sys.argv[2])
log.write_text(json.dumps({"env": os.environ.get("ERU_AUTOMATION"), "cwd": os.getcwd(), "prompt": prompt}), encoding="utf-8")
if mode == "json":
    print('{"what": "Fixed the login redirect and added a regression test for it so it stays fixed for good and never regresses again", "outcome": "tests pass"}')
elif mode == "fenced":
    print('Sure!\n```json\n{"what": "Planned v3", "outcome": ""}\n```')
elif mode == "garbage":
    print("I can't do that")
elif mode == "fail":
    sys.exit(3)
elif mode == "sleep":
    import time; time.sleep(5)
elif mode == "secret":
    print('{"what": "Rotated key sk-ant-api03-' + "Fa1KeFa1Ke" * 4 + '", "outcome": ""}')
elif mode == "deny":
    print('{"what": "Shipped the AcmeCorp dashboard", "outcome": ""}')
elif mode == "empty":
    print('{"what": "  ", "outcome": ""}')
elif mode == "nowhat":
    print('{"outcome": "tests pass"}')
elif mode == "badjson":
    print('{what: unquoted}')
'''


@pytest.fixture
def fake(tmp_path):
    script = tmp_path / "fake.py"
    script.write_text(FAKE, encoding="utf-8")
    log = tmp_path / "log.json"

    def command(mode):
        return f'"{sys.executable}" "{script}" {mode} "{log}"'

    command.log = log
    return command


def run(fake, mode, **kw):
    kw.setdefault("title", "Fix login bug")
    kw.setdefault("first_prompt", "fix the login")
    return summarise("record text", "Widget", fake(mode), **kw)


def test_json_reply(fake):
    out = run(fake, "json")
    assert isinstance(out, Summary) and out.by == "llm"
    assert len(out.what) <= 90 and out.what.endswith("…")
    assert out.outcome == "tests pass"
    seen = json.loads(fake.log.read_text(encoding="utf-8"))
    assert seen["env"] == "1"
    assert seen["cwd"].endswith("erudition-summarise")
    assert "record text" in seen["prompt"] and "Project: Widget" in seen["prompt"]


def test_fenced_reply(fake):
    assert run(fake, "fenced") == Summary("Planned v3", "", "llm")


@pytest.mark.parametrize(
    ("mode", "reason"),
    [("garbage", "unreadable"), ("nowhat", "unreadable"), ("badjson", "unreadable"), ("fail", "exited 3"),
     ("empty", "empty")],
)
def test_fallback_uses_title(fake, mode, reason):
    out = run(fake, mode)
    assert out.by == "fallback" and out.what == "Fix login bug" and reason in out.reason


def test_fallback_uses_first_prompt_without_title(fake):
    out = run(fake, "fail", title="", first_prompt="please fix the login for me@example.com " + "x" * 100)
    assert out.what.startswith("please fix the login for [REDACTED:email]")
    assert len(out.what) <= 80


def test_timeout_falls_back(fake):
    out = summarise("r", "W", fake("sleep"), title="T", timeout=1)
    assert out.by == "fallback" and "timed out" in out.reason


def test_missing_executable_falls_back():
    out = summarise("r", "W", "definitely-not-a-real-binary-xyz -p", title="T")
    assert out == Summary("T", "", "fallback", "summarizer not found")
    assert summarise("r", "W", 'claude "-p', title="T") == Summary("T", "", "fallback", "summarizer not found")


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX exec of a file with no interpreter line")
def test_a_summarizer_that_cannot_start_falls_back(tmp_path):
    exe = tmp_path / "not-a-program"
    exe.write_bytes(b"\x00\x01 not a program")
    exe.chmod(0o755)
    out = summarise("r", "W", str(exe), title="T")
    assert out == Summary("T", "", "fallback", "summarizer failed to start (OSError)")


def test_secret_or_deny_term_in_reply_is_refused(fake):
    assert run(fake, "secret") == SummaryRefused(["anthropic-key"])
    assert run(fake, "deny", deny_terms=["AcmeCorp"]) == SummaryRefused(["deny-term"])


def test_cut():
    assert cut("short", 10) == "short"
    assert cut("one two three four", 10) == "one two…"


V13_SHA256 = "1f1a093eb1f2ffc7dbd9ab139fb40c74ea985ebd5d3ae2d408da144533d69b5f"


def test_prompt_is_the_measured_v13_text():
    """The digest eval measured this exact prompt (v13, sha256 of the file
    the eval sent). A prompt change must come from a new eval and change
    this hash on purpose."""
    assert hashlib.sha256(PROMPT.encode()).hexdigest() == V13_SHA256


def test_summarizer_stdin_is_the_formatted_prompt(fake):
    run(fake, "json")
    seen = json.loads(fake.log.read_text(encoding="utf-8"))["prompt"]
    assert seen == PROMPT.format(what=90, outcome=60, project="Widget", record="record text")
    assert "at most 90 characters" in seen and "at most 60 characters" in seen
    assert "Project: Widget" in seen and seen.endswith("Session record:\nrecord text\n")
    for heading in ("Main work:", "Only what was done:", "Leave out housekeeping:", "The outcome:"):
        assert f"\n{heading}\n" in seen


FAKE_CLAUDE = r'''
import json, os, sys
sys.stdin.read()
with open(os.environ["FAKE_CLAUDE_ARGV"], "w", encoding="utf-8") as f:
    json.dump(sys.argv[1:], f)
print('{"what": "Fixed the login redirect", "outcome": "tests pass"}')
'''

DEFAULT_ARGS = [
    "-p", "--model", "haiku", "--no-session-persistence", "--safe-mode", "--tools=",
    "--output-format", "text",
    "--disallowedTools", "Bash", "PowerShell", "Edit", "Write", "Read", "Glob", "Grep",
    "WebFetch", "WebSearch", "NotebookEdit", "Agent",
]  # fmt: skip


@pytest.fixture
def fake_claude(tmp_path, monkeypatch):
    """A `claude` on PATH (an npm-style `claude.cmd` on Windows, so the
    argv goes through cmd.exe) that records the argv it got. It stands in
    for the real CLI: a pass shows what erudition sends, not that the real
    `claude` accepts it."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "fake_claude.py").write_text(FAKE_CLAUDE, encoding="utf-8")
    if os.name == "nt":
        (bin_dir / "claude.cmd").write_text(f'@"{sys.executable}" "{bin_dir / "fake_claude.py"}" %*\n', encoding="utf-8")
    else:
        script = bin_dir / "claude"
        script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{bin_dir / "fake_claude.py"}" "$@"\n')
        script.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    argv_log = tmp_path / "argv.json"
    monkeypatch.setenv("FAKE_CLAUDE_ARGV", str(argv_log))
    return argv_log


def test_default_summarizer_command_runs_claude_in_safe_mode_with_no_tools(fake_claude):
    assert DEFAULT_SUMMARIZER == "claude -p --model haiku --no-session-persistence --safe-mode --tools="
    assert _command(DEFAULT_SUMMARIZER) == [shutil.which("claude"), *DEFAULT_ARGS]


def test_default_summarizer_argv_reaches_claude_intact(fake_claude):
    """On Windows this goes through the `claude.cmd` hop, `--tools=` included."""
    out = summarise("record text", "Widget", DEFAULT_SUMMARIZER, title="T")
    assert out == Summary("Fixed the login redirect", "tests pass", "llm")
    assert json.loads(fake_claude.read_text(encoding="utf-8")) == DEFAULT_ARGS


def test_a_set_summarizer_replaces_the_default_flags(tmp_path, fake_claude):
    (tmp_path / "System").mkdir()
    (tmp_path / "System" / "machines.toml").write_text(
        '[automation]\nenabled = true\nsummarizer = "claude -p --model haiku"\n', encoding="utf-8"
    )
    summarizer = load_manifest(tmp_path).automation.summarizer
    assert summarizer == "claude -p --model haiku"
    argv = _command(summarizer)
    assert argv is not None and argv[1:4] == ["-p", "--model", "haiku"]
    assert "--safe-mode" not in argv and "--tools=" not in argv


def test_an_uncreatable_work_folder_raises_instead_of_drafting_a_fallback(fake, tmp_path, monkeypatch):
    """As before v10: the session stays undrafted and is retried, rather
    than getting a title-only draft that is never re-summarised."""
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("", encoding="utf-8")
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(blocker))
    with pytest.raises(OSError):
        run(fake, "json")


@pytest.mark.parametrize("text", ["", "   ", 'claude "-p', '""'])
def test_parse_summarizer_rejects_empty_or_unbalanced(text):
    with pytest.raises(ValueError):
        parse_summarizer(text)


def test_parse_summarizer_keeps_tools_equals_as_one_word():
    assert parse_summarizer(DEFAULT_SUMMARIZER)[-2:] == ["--safe-mode", "--tools="]


@pytest.mark.parametrize(
    ("exe", "expected"),
    [
        ("claude", True),
        ("claude.cmd", True),
        ("CLAUDE.EXE", True),
        (os.path.join("bin", "claude"), True),
        ("claude-dev", False),
        ("python", False),
    ],
)
def test_is_claude(exe, expected):
    assert is_claude(exe) is expected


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
