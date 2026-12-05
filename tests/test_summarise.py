"""Tests for erudition/summarise.py (v3 ticket 06), with a fake summarizer script."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from erudition.summarise import Summary, SummaryRefused, cut, summarise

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
    [("garbage", "unreadable"), ("fail", "exited 3"), ("empty", "empty")],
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


def test_secret_or_deny_term_in_reply_is_refused(fake):
    assert run(fake, "secret") == SummaryRefused(["anthropic-key"])
    assert run(fake, "deny", deny_terms=["AcmeCorp"]) == SummaryRefused(["deny-term"])


def test_cut():
    assert cut("short", 10) == "short"
    assert cut("one two three four", 10) == "one two…"
