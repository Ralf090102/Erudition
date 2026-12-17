"""v6 ticket 12: the digest writes no draft for a session that logged its
own work with `append_log_line`, unless work came after that log."""

from __future__ import annotations

import datetime as dt
import json
import os

import pytest

from test_digest import WIDGET_SID, world, write  # noqa: F401 - `world` is a fixture

from erudition import state, transcript
from erudition.digest import run_digest

STAMP = "2026-12-05T01:00:00Z"
ENDED = "2026-12-05T03:00:00Z"


def _user(text):
    return {"type": "user", "timestamp": STAMP, "message": {"role": "user", "content": text}}


def _call(name, args, call_id):
    return {"type": "assistant", "timestamp": STAMP,
            "message": {"role": "assistant", "content": [{"type": "tool_use", "id": call_id, "name": name,
                                                          "input": args}]}}


def _result(call_id, error=False, text="ok"):
    return {"type": "user", "timestamp": STAMP,
            "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": call_id,
                                                     "is_error": error, "content": text}]}}


LOGGED = "Logged to Daily/2026-12/2026-12-05.md: - [[WidgetApp]] Fixed the widget (manual)"


def _log(project="WidgetApp", call_id="log1", error=False, text=LOGGED):
    return [_call("mcp__eru__append_log_line", {"project": project, "what": "Fixed the widget"}, call_id),
            _result(call_id, error, [{"type": "text", "text": text}])]


def _edit(call_id="e1"):
    return [_call("Edit", {"file_path": "/x/widget.py", "old_string": "a", "new_string": "b"}, call_id),
            _result(call_id)]


def _bookkeeping():
    return [_call("mcp__eru__str_replace_in_note", {"path": "01-Projects/WidgetApp/WidgetApp.md"}, "b1"),
            _result("b1"), _call("Bash", {"command": "erudition lint"}, "b2"), _result("b2")]


def _session(w, records, sid=WIDGET_SID, ended=ENDED):
    cwd = str(w.repo)
    out = []
    for r in records:
        out.append(dict(r, sessionId=sid, cwd=cwd))
    out.append({"type": "assistant", "sessionId": sid, "cwd": cwd, "timestamp": ended,
                "message": {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}})
    path = w.tdir / "slug" / f"{sid}.jsonl"
    write(path, "\n".join(json.dumps(r) for r in out) + "\n")
    old = dt.datetime(2026, 12, 5, 2, 0, tzinfo=dt.timezone.utc).timestamp()
    os.utime(path, (old, old))
    return path


def _digest(w):
    return run_digest(w.ctx(), session_id=WIDGET_SID)


def test_a_session_ending_in_its_own_log_gets_no_draft(world):
    _session(world, [_user("fix the widget"), *_edit(), _user("/eru-session-end"), *_log(), *_bookkeeping()])
    report = _digest(world)
    assert report.pending == [] and report.skipped == {"logged in session": 1}
    assert state.load(world.vault)["sessions"]["111111112222"]["status"] == "logged"


def test_an_answer_stored_as_json_counts_as_its_text(world):
    """How Claude Code 2.1.351 stores an MCP tool's answer."""
    stored = json.dumps({"result": LOGGED}, ensure_ascii=False)
    _session(world, [_user("fix the widget"), *_edit(), *_log(text=stored)])
    assert _digest(world).skipped == {"logged in session": 1}


def test_the_project_matches_case_insensitively(world):
    _session(world, [_user("fix the widget"), *_log(project="widgetapp")])
    assert _digest(world).skipped == {"logged in session": 1}


def test_a_prompt_after_the_log_keeps_the_draft(world):
    _session(world, [_user("fix the widget"), *_log(), _user("now the gadget")])
    assert _digest(world).pending == ["111111112222"]


def test_an_edit_after_the_log_keeps_the_draft(world):
    _session(world, [_user("fix the widget"), *_log(), *_edit("e2")])
    assert _digest(world).pending == ["111111112222"]


def test_a_commit_after_the_log_keeps_the_draft(world):
    _session(world, [_user("fix the widget"), *_log(),
                     _call("Bash", {"command": 'git commit -m "more widget"'}, "c1"), _result("c1")])
    assert _digest(world).pending == ["111111112222"]


def test_a_log_for_another_project_keeps_the_draft(world):
    _session(world, [_user("fix the widget"), *_log(project="Elsewhere")])
    assert _digest(world).pending == ["111111112222"]


def test_an_errored_log_call_keeps_the_draft(world):
    _session(world, [_user("fix the widget"), *_log(error=True)])
    assert _digest(world).pending == ["111111112222"]


def test_text_that_only_mentions_the_tool_keeps_the_draft(world):
    _session(world, [_user("call append_log_line for WidgetApp later"),
                     {"type": "assistant", "timestamp": STAMP, "message": {"role": "assistant", "content": [
                         {"type": "text", "text": "I'll use mcp__eru__append_log_line(project='WidgetApp')."}]}},
                     _call("Bash", {"command": "echo append_log_line WidgetApp"}, "b9"), _result("b9")])
    assert _digest(world).pending == ["111111112222"]


def test_a_subagent_log_doesnt_count(world):
    side = dict(_log()[0], isSidechain=True)
    _session(world, [_user("fix the widget"), side])
    assert _digest(world).pending == ["111111112222"]


def test_a_logged_session_resumed_with_new_work_gets_a_draft(world):
    _session(world, [_user("fix the widget"), *_log()])
    assert _digest(world).skipped == {"logged in session": 1}
    _session(world, [_user("fix the widget"), *_log(), _user("one more thing"), *_edit("e3")],
             ended="2026-12-05T04:00:00Z")
    assert _digest(world).pending == ["111111112222"]


def test_parse_reports_the_logged_projects(world):
    path = _session(world, [_user("fix the widget"), *_log(), *_log(project="Other", call_id="log2"),
                            *_bookkeeping()])
    session = transcript.parse(path)
    assert session is not None
    assert session.logged_projects == ["WidgetApp", "Other"] and not session.worked_after_log


def test_a_session_with_a_pending_draft_keeps_it_current_instead_of_skipping(world):
    """A draft already in the Daily from an earlier SessionEnd stays the
    session's line: skipping would leave it stale."""
    _session(world, [_user("fix the widget"), *_edit()])
    assert _digest(world).pending == ["111111112222"]
    _session(world, [_user("fix the widget"), *_edit(), _user("/eru-session-end"), *_log()],
             ended="2026-12-05T04:00:00Z")
    report = _digest(world)
    assert "logged in session" not in report.skipped
    assert state.load(world.vault)["sessions"]["111111112222"]["status"] == "pending"
    daily = next(world.vault.glob("Daily/*/*.md")).read_text(encoding="utf-8")
    assert "^111111112222" in daily


@pytest.mark.parametrize("text", ["Not logged: the vault lock is busy. Try again.",
                                  "Refused: tuncarp has no grant to log here.",
                                  "append_log_line is off: the vault declares no note interface"])
def test_a_log_reported_as_failed_text_keeps_the_draft(world, text):
    _session(world, [_user("fix the widget"), *_log(text=text)])
    assert _digest(world).pending == ["111111112222"]


def test_a_log_call_with_no_result_keeps_the_draft(world):
    _session(world, [_user("fix the widget"), _log()[0]])
    assert _digest(world).pending == ["111111112222"]


def test_an_already_logged_result_counts(world):
    _session(world, [_user("fix the widget"), *_log(text="Already logged: ^abc is in Daily/x.md. Nothing written.")])
    assert _digest(world).skipped == {"logged in session": 1}


def test_an_edit_sent_with_the_log_call_counts_as_after(world):
    both = {"type": "assistant", "timestamp": STAMP, "message": {"role": "assistant", "content": [
        _log()[0]["message"]["content"][0], _edit()[0]["message"]["content"][0]]}}
    _session(world, [_user("fix the widget"), both, _log()[1], _edit()[1]])
    assert _digest(world).pending == ["111111112222"]


def test_a_failed_second_log_doesnt_hide_work_sent_with_it(world):
    second = {"type": "assistant", "timestamp": STAMP, "message": {"role": "assistant", "content": [
        _log(call_id="log2")[0]["message"]["content"][0], _edit("e5")[0]["message"]["content"][0]]}}
    _session(world, [_user("fix the widget"), *_log(), second, _log(call_id="log2", error=True)[1], _edit("e5")[1]])
    assert _digest(world).pending == ["111111112222"]
