"""The routes that change a thread's context from its page (v16/07, 08):
context settings, a change and its undo, and "compact now", over HTTP on a
real `erudition ui` process on `page_world`.

The settings are the temp HOME's config folders; green here proves what the
page writes and refuses, not that Claude Code honours it (v16 facts 3, 4).
The `t3` here is a stand-in that writes down what it was given; that the
real one compacts the real thread is the ticket's real check."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from erudition import threadpage
from test_ui_routes import post, vault, visit  # noqa: F401  (fixtures)
from test_ui_server import start  # noqa: F401  (fixture)

NOT_HERE = "This thread isn't this page's account's."


def settings_file(tmp_path: Path, account: str) -> Path:
    return tmp_path / "home" / (".claude" if account == "personal" else f".claude-{account}") / "settings.json"


def get(server, thread: str) -> tuple[int, dict]:
    status, text, _ = server.ask("GET", f"/api/context-settings?thread={thread}")
    return status, json.loads(text)


def change(server, thread: str, kind: str, key: str, state: str) -> dict:
    status, answer = post(server, "/api/context-setting", {"thread": thread, "kind": kind, "key": key, "state": state})
    assert status == 200, answer
    return answer


def undo(server, thread: str, change_id: str) -> dict:
    status, answer = post(server, "/api/context-setting/undo", {"thread": thread, "change": change_id})
    assert status == 200, answer
    return answer


# --- settings, a change, its undo ---------------------------------------------------------


@pytest.mark.parametrize("account, thread", [("", "thread-garden"), ("acme", "thread-bakery")])
def test_a_page_reads_and_changes_its_own_threads_account(visit, tmp_path, account, thread):
    server = visit(account)
    status, answer = get(server, thread)
    assert status == 200
    assert answer["settings"]["live"] is True and "erudition" in answer["settings"]["protected"]["servers"]

    made = change(server, thread, "skill", "tidy", "off")
    assert made["ok"] is True and made["change"]
    assert json.loads(settings_file(tmp_path, account or "personal").read_text(encoding="utf-8")) == {"skillOverrides": {"tidy": "off"}}
    shown = get(server, thread)[1]["settings"]
    assert shown["skills"] == {"tidy": "off"}
    assert [(c["id"], c["item"], c["thread"]) for c in shown["changed"]] == [(made["change"], "tidy", thread)]

    assert change(server, thread, "server", "weather", "off")["ok"] is True
    assert get(server, thread)[1]["settings"]["servers"] == {"weather": "off"}

    assert undo(server, thread, made["change"]) == {"ok": True}
    assert "skillOverrides" not in json.loads(settings_file(tmp_path, account or "personal").read_text(encoding="utf-8"))
    assert undo(server, thread, made["change"]) == {"refused": "already undone"}


def test_a_change_that_is_already_so_records_nothing(visit):
    server = visit("acme")
    assert change(server, "thread-bakery", "skill", "tidy", "on") == {"ok": True, "change": None}


@pytest.mark.parametrize("kind, key, state, reason", [
    ("server", "erudition", "off", "erudition is required by this account's setup"),
    ("server", "weather", "when-used", "a server is on or off"),
    ("skill", "tidy", "loud", "a skill is on, off or name-only"),
])
def test_a_refused_change_says_why_in_one_line(visit, kind, key, state, reason):
    assert change(visit("acme"), "thread-bakery", kind, key, state) == {"refused": reason}


def test_a_settings_file_that_isnt_json_is_named_without_its_path(visit, tmp_path):
    settings_file(tmp_path, "acme").write_text("{ not json", encoding="utf-8")
    server = visit("acme")
    assert change(server, "thread-bakery", "skill", "tidy", "off") == {"refused": "settings.json isn't valid JSON"}
    assert get(server, "thread-bakery")[1] == {"settings": None, "refused": "settings.json isn't valid JSON"}


@pytest.mark.parametrize("account, mine, theirs", [("acme", "thread-bakery", "thread-garden"), ("", "thread-garden", "thread-bakery")])
def test_a_page_changes_no_other_accounts_thread(visit, vault, tmp_path, account, mine, theirs):
    """A work page on a personal thread, and the personal page on a work
    thread, are answered as for a thread that doesn't exist."""
    other = "personal" if account else "acme"
    server = visit(account)
    owner = visit(other if other != "personal" else "")
    theirs_made = change(owner, theirs, "skill", "plan-trip", "off")["change"]
    before = settings_file(tmp_path, other).read_bytes()

    assert get(server, theirs) == get(server, "thread-none") == (200, {"settings": None})
    for thread in (theirs, "thread-none"):
        assert change(server, thread, "skill", "tidy", "off") == {"refused": NOT_HERE}
        assert undo(server, thread, theirs_made) == {"refused": NOT_HERE}
    assert undo(server, mine, theirs_made) == {"refused": "no such change"}
    assert settings_file(tmp_path, other).read_bytes() == before


def test_a_thread_whose_settings_folder_isnt_the_accounts_is_refused(visit, vault, tmp_path):
    """The lock records the personal account's folder as another path than
    the `~/.claude` the garden thread's session ran from: a change would
    land in the wrong `settings.json`."""
    import ui_world

    other = tmp_path / "home" / ".claude-elsewhere"
    other.mkdir()
    manifest = vault / "System/machines.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8") + '\n[accounts.personal]\nconfig_dir = "~/.claude-elsewhere"\n',
                        encoding="utf-8")
    ui_world.write_lock(vault, ui_world.load_manifest(vault).access)
    server = visit("")

    refused = {"refused": "this thread's settings folder isn't the one this account uses"}
    assert change(server, "thread-garden", "skill", "tidy", "off") == refused
    assert not (other / "settings.json").exists() and not settings_file(tmp_path, "personal").exists()


@pytest.mark.parametrize("path, body", [
    ("/api/context-setting", {"thread": "thread-bakery", "kind": "tool", "key": "x", "state": "off"}),
    ("/api/context-setting", {"thread": "thread-bakery", "kind": "skill", "key": 3, "state": "off"}),
    ("/api/context-setting", {"thread": "thread-bakery", "kind": "skill", "key": "x"}),
    ("/api/context-setting", {"kind": "skill", "key": "x", "state": "off"}),
    ("/api/context-setting/undo", {"thread": "thread-bakery"}),
    ("/api/compact", {"thread": "thread-bakery", "instructions": 3}),
    ("/api/compact", {"instructions": ""}),
])
def test_a_body_of_another_shape_is_refused(visit, path, body):
    status, answer = post(visit("acme"), path, body)
    assert status == 400 and answer["error"]


def test_settings_are_asked_with_a_thread(visit):
    server = visit("acme")
    assert server.ask("GET", "/api/context-settings")[0] == 400
    assert server.ask("GET", "/api/context-settings?thread=thread-bakery", X_Erudition_Key=None)[0] == 403


# --- the story ----------------------------------------------------------------------------


def test_each_change_and_undo_is_a_story_event_of_its_thread(visit, vault):
    bound = threadpage.lookup(vault, "thread-bakery")
    assert bound
    threadpage.bind(vault, "thread-beside", str(bound.transcript))
    server = visit("acme")
    change(server, "thread-beside", "skill", "plan-trip", "off")
    made = change(server, "thread-bakery", "skill", "tidy", "name-only")["change"]
    undo(server, "thread-bakery", made)
    story = post(server, "/api/thread", {"thread": "thread-bakery"})[1]["story"]["events"]
    settings = [event for event in story if event["kind"] == "setting"]
    assert [(e["item"], e["item_kind"], e["state"]) for e in settings] == [("tidy", "skill", "on"), ("tidy", "skill", "name-only")]
    assert story[0]["kind"] == "setting" and settings[0]["at"] >= settings[1]["at"]
    beside = post(server, "/api/thread", {"thread": "thread-beside"})[1]["story"]["events"]
    assert [(e["item"], e["state"]) for e in beside if e["kind"] == "setting"] == [("plan-trip", "off")]


def test_a_change_still_pending_isnt_told(visit, vault):
    """A pending record is what a crash before its settings rename leaves."""
    folder = vault / ".erudition" / "sessions" / "changes" / "acme"
    folder.mkdir(parents=True)
    (folder / "20261218T000000000000Z-0000abcd.json").write_text(json.dumps({
        "at": "2026-12-18T00:00:00.000000Z", "account": "acme", "item": "tidy", "kind": "skill", "before": "on",
        "after": "off", "thread": "thread-bakery", "undone": None, "pending": True}), encoding="utf-8")
    story = post(visit("acme"), "/api/thread", {"thread": "thread-bakery"})[1]["story"]["events"]
    assert [event for event in story if event["kind"] == "setting"] == []


# --- compact now --------------------------------------------------------------------------

FAKE_T3 = """\
import json, os, sys, time
if sys.argv[1:3] == ["thread", "show"]:
    shown = os.environ.get("FAKE_T3_SHOW")
    print(shown if shown is not None else json.dumps({"thread": {"threadId": sys.argv[3], "pendingRequestCount": int(os.environ.get("FAKE_T3_PENDING", "0"))}}))
    sys.exit(0)
if sys.argv[1:3] == ["thread", "list"]:
    print("[]")
    sys.exit(0)
with open(os.environ["FAKE_T3_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "stdin": sys.stdin.read()}) + "\\n")
time.sleep(float(os.environ.get("FAKE_T3_SLOW", "0")))
said = os.environ.get("FAKE_T3_SENT")
print(said if said is not None else json.dumps({"threadId": sys.argv[-2], "delivery": os.environ.get("FAKE_T3_DELIVERY", "queued")}))
sys.exit(int(os.environ.get("FAKE_T3_EXIT", "0")))
"""


@pytest.fixture
def t3(tmp_path, monkeypatch):
    """A `t3` that writes down the arguments and text of each `thread send`;
    it stands in for T3 Code's command, whose `thread send --json … -`
    queues the message and says how it went in `delivery`
    (`FAKE_T3_DELIVERY`, `queued` by default; `FAKE_T3_SENT` replaces the
    whole answer). Its `thread show` says `FAKE_T3_PENDING` requests wait
    (none by default), or prints `FAKE_T3_SHOW`; its `thread list` holds no
    thread."""
    script, log = tmp_path / "t3.py", tmp_path / "t3-calls.jsonl"
    script.write_text(FAKE_T3, encoding="utf-8")
    if sys.platform == "win32":
        command = tmp_path / "t3.cmd"
        command.write_text(f'@"{sys.executable}" "{script}" %*\n', encoding="utf-8")
    else:
        command = tmp_path / "t3"
        command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        command.chmod(0o755)
    monkeypatch.setenv("T3CODE_CLI_PATH", str(command))
    monkeypatch.setenv("FAKE_T3_LOG", str(log))

    def calls() -> list[dict]:
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []

    return calls


def compact(server, thread: str, instructions: str) -> dict:
    status, answer = post(server, "/api/compact", {"thread": thread, "instructions": instructions})
    assert status == 200, answer
    return answer


@pytest.mark.parametrize("account, thread", [("", "thread-garden"), ("acme", "thread-bakery")])
def test_compact_now_sends_the_command_into_the_thread(visit, t3, account, thread):
    server = visit(account)
    assert compact(server, thread, "keep the file list; drop the \"rest\" & 100%") == {"asked": True}
    assert compact(server, thread, "") == {"asked": True}
    assert t3() == [{"argv": ["thread", "send", "--json", thread, "-"], "stdin": "/compact keep the file list; drop the \"rest\" & 100%"},
                    {"argv": ["thread", "send", "--json", thread, "-"], "stdin": "/compact"}]


@pytest.mark.parametrize("account, theirs", [("acme", "thread-garden"), ("", "thread-bakery")])
def test_compact_now_reaches_no_other_accounts_thread(visit, t3, account, theirs):
    server = visit(account)
    assert compact(server, theirs, "x") == compact(server, "thread-none", "x") == {"refused": NOT_HERE}
    assert t3() == []


@pytest.mark.parametrize("instructions", ["two\nlines", "a\ttab", "bell\x07", "x" * 501])
def test_instructions_are_one_line_of_at_most_500_characters(visit, t3, instructions):
    assert compact(visit("acme"), "thread-bakery", instructions) == {"refused": "Instructions are one line of at most 500 characters."}
    assert t3() == []


@pytest.mark.parametrize("delivery", ["queued", "started"])
def test_compact_now_is_asked_when_t3_code_queued_or_started_it(visit, t3, monkeypatch, delivery):
    """`t3 thread send --json` says `queued` behind a running turn and
    `started` on an idle thread (v17 03 spike)."""
    monkeypatch.setenv("FAKE_T3_DELIVERY", delivery)
    assert compact(visit("acme"), "thread-bakery", "x") == {"asked": True}


def test_compact_now_says_when_a_question_opened_in_time_to_take_the_text(visit, t3, monkeypatch):
    """The check found no open question; one opened before the send, which
    T3 Code then gave the text as its answer (`delivery: answered`, v17 03
    spike). It can't be taken back, so the page is told."""
    monkeypatch.setenv("FAKE_T3_DELIVERY", "answered")
    assert compact(visit("acme"), "thread-bakery", "x") == {"refused": threadpage.ANSWERED}
    assert [call["stdin"] for call in t3()] == ["/compact x"]


@pytest.mark.parametrize("sent", ["", "not json", "[]", '{"delivery": 3}', '{"delivery": "elsewhere"}'])
def test_compact_now_that_t3_code_doesnt_say_how_it_went_may_still_come(visit, t3, monkeypatch, sent):
    monkeypatch.setenv("FAKE_T3_SENT", sent)
    assert compact(visit("acme"), "thread-bakery", "x") == {"asked": True, "unsure": True}


def test_compact_now_says_when_t3_code_didnt_take_it(visit, t3, monkeypatch):
    monkeypatch.setenv("FAKE_T3_EXIT", "1")
    assert compact(visit("acme"), "thread-bakery", "x") == {"refused": "T3 Code didn't take the message."}


def test_compact_now_that_t3_code_was_slow_to_take_says_it_may_still_come(vault, t3, monkeypatch):
    """The send started and T3 Code didn't answer in time: it may have
    queued the message, so the page is told it doesn't know, not refused."""
    import ui_world

    monkeypatch.setenv("FAKE_T3_SLOW", "10")
    monkeypatch.setattr(threadpage, "SEND_TIMEOUT", 1.5)
    assert threadpage.Threads(ui_world.config()).compact("thread-garden", "x", None) == {"asked": True, "unsure": True}
    assert [call["stdin"] for call in t3()] == ["/compact x"]


def test_compact_now_says_when_there_is_no_t3_code(visit, tmp_path, monkeypatch):
    monkeypatch.setenv("T3CODE_CLI_PATH", str(tmp_path / "no-t3"))
    assert compact(visit("acme"), "thread-bakery", "x") == {"refused": "T3 Code didn't take the message."}


def test_compact_now_is_refused_while_the_thread_waits_on_a_question(visit, t3, monkeypatch):
    """A message sent then would be the question's answer (`t3 thread send --help`)."""
    monkeypatch.setenv("FAKE_T3_PENDING", "1")
    assert compact(visit("acme"), "thread-bakery", "x") == {"refused": "The thread is waiting on a question."}
    assert t3() == []


@pytest.mark.parametrize("shown", ["", "not json", '{"thread": {}}', '{"thread": {"pendingRequestCount": "0"}}',
                                   '{"thread": {"pendingRequestCount": true}}', "[]"])
def test_compact_now_is_refused_when_t3_code_doesnt_say_whether_the_thread_waits(visit, t3, monkeypatch, shown):
    monkeypatch.setenv("FAKE_T3_SHOW", shown)
    assert compact(visit("acme"), "thread-bakery", "x") == {"refused": "T3 Code didn't say whether the thread is waiting on a question."}
    assert t3() == []


@pytest.mark.parametrize("account, mine, theirs", [("", "thread-garden", "thread-bakery"), ("acme", "thread-bakery", "thread-garden")])
def test_the_page_is_told_where_it_may_compact(visit, t3, account, mine, theirs):
    """The thread's page and Home's list alike, and the server refuses the rest."""
    server = visit(account)
    listed = {row["thread"]: row["compact"] for row in post(server, "/api/active", {})[1]["threads"]}
    assert listed == ({mine: True, theirs: False} if theirs in listed else {mine: True}) and (account == "acme" or theirs in listed)
    assert compact(server, theirs, "x") == {"refused": "This thread isn't this page's account's."} and t3() == []
    assert post(server, "/api/thread", {"thread": mine})[1]["context"]["compact"] is True
    assert (post(server, "/api/thread", {"thread": theirs})[1]["context"] or {}).get("compact", False) is False


def test_without_t3_code_the_page_is_told_it_may_not_compact(visit, tmp_path, monkeypatch):
    monkeypatch.setenv("T3CODE_CLI_PATH", str(tmp_path / "no-t3"))
    server = visit("acme")
    assert post(server, "/api/thread", {"thread": "thread-bakery"})[1]["context"]["compact"] is False
    assert [row["compact"] for row in post(server, "/api/active", {})[1]["threads"]] == [False]
