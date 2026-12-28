"""Tests for erudition/transcript.py (v3 ticket 03).

Fixture transcripts are built here from the record shapes verified against
real Claude Code JSONL (2026-12-05); no real transcript content is stored.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from erudition.manifest import AutomationSpec
from erudition.transcript import (
    Session,
    commit_messages,
    find_transcripts,
    parse,
    project_for,
    record_for_llm,
)

SID = "6a889e0f-e621-4c91-9b82-0e4767110536"
CWD = r"D:\Code\Widget"


def user(text, ts="2026-12-05T08:00:00.000Z", **extra):
    return {"type": "user", "sessionId": SID, "cwd": CWD, "timestamp": ts,
            "message": {"role": "user", "content": text}, **extra}


def assistant(blocks, ts="2026-12-05T08:01:00.000Z", **extra):
    return {"type": "assistant", "sessionId": SID, "cwd": CWD, "timestamp": ts,
            "message": {"role": "assistant", "content": blocks}, **extra}


def tool(name, **inp):
    return {"type": "tool_use", "id": "toolu_1", "name": name, "input": inp}


def write_jsonl(path: Path, records) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(r if isinstance(r, str) else json.dumps(r))
            f.write("\n")
    return path


@pytest.fixture
def session_file(tmp_path):
    return write_jsonl(
        tmp_path / "projects" / "D--Code-Widget" / f"{SID}.jsonl",
        [
            {"type": "permission-mode", "permissionMode": "auto", "sessionId": SID},
            user("<command-message>ticket</command-message>\n<command-name>/ticket</command-name>\n<command-args>plan v2</command-args>"),
            user("Caveat", isMeta=True),
            user("fix the login bug\n<system-reminder>ignore me</system-reminder>", ts="2026-12-05T08:02:00.000Z"),
            user([{"type": "tool_result", "tool_use_id": "toolu_1", "content": "ok"}]),
            user("<task-notification>\n<task-id>x</task-id>\n</task-notification>"),
            user([{"type": "text", "text": "and add a test"}], ts="2026-12-05T08:05:00.000Z"),
            user("subagent prompt", isSidechain=True, ts="2026-12-06T00:00:00.000Z"),
            "{not json",
            assistant([{"type": "thinking", "thinking": "secret thoughts"},
                       tool("Edit", file_path=r"D:\Code\Widget\src\login.py", old_string="a", new_string="b"),
                       tool("Write", file_path=r"D:\Code\Widget\tests\test_login.py", content="x"),
                       tool("Edit", file_path=r"D:\Code\Widget\src\login.py", old_string="c", new_string="d")]),
            assistant([tool("Bash", command='git add -A && git commit -m "Fix login redirect" && git push')]),
            assistant([tool("Bash", command="git commit -m \"$(cat <<'EOF'\nAdd login test\n\nBody text\nEOF\n)\"")]),
            assistant([{"type": "text", "text": "Fixed and tested."}], ts="2026-12-05T09:30:00.000Z"),
            {"type": "ai-title", "aiTitle": "Old title", "sessionId": SID},
            {"type": "ai-title", "aiTitle": "Fix login bug", "sessionId": SID},
        ],
    )


def test_parse_extracts_the_session(session_file):
    s = parse(session_file)
    assert s.session_id == SID
    assert s.short_id == "6a889e0fe621"
    assert s.cwd == CWD
    assert s.title == "Fix login bug"
    assert s.prompts == ["/ticket plan v2", "fix the login bug", "and add a test"]
    assert s.files == [r"D:\Code\Widget\src\login.py", r"D:\Code\Widget\tests\test_login.py"]
    assert s.commits == ["Fix login redirect", "Add login test"]
    assert s.final == "Fixed and tested."
    assert s.ended.isoformat() == "2026-12-05T09:30:00+00:00"  # sidechain record ignored


def test_promptless_file_is_none(tmp_path):
    path = write_jsonl(tmp_path / "p" / "x.jsonl", [user("Caveat", isMeta=True), assistant([{"type": "text", "text": "hi"}])])
    assert parse(path) is None
    assert parse(tmp_path / "missing.jsonl") is None


AGENT_SENT = '[T3 Code: the agent in T3 thread "Plan the \\"beds\\" [v2]" sent this message, not the user.]\n\nBuild PR 2.'
TOOL_SENT = "[T3 Code: this message came through T3 Code's tools, not from the user typing in this chat.]\n\nA check failed."
COMPACT = "<command-name>/compact</command-name>\n<command-args>keep the login plan</command-args>"


def test_a_turn_the_user_did_not_type_is_no_prompt(tmp_path):
    """T3 Code's relayed messages carry only their first line to tell them
    from typed ones (shapes checked on real transcripts, 2026-12-22)."""
    not_typed = [
        user(AGENT_SENT),
        user([{"type": "text", "text": TOOL_SENT}]),
        user(COMPACT),
        user("This session is being continued from a previous conversation.", isCompactSummary=True),
        user("[Request interrupted by user for tool use]"),
        user("<command-name>/context</command-name>"),
    ]
    assert parse(write_jsonl(tmp_path / "p" / "relayed.jsonl", not_typed)) is None

    quoting = "what does this mean?\n" + TOOL_SENT
    log = {"type": "tool_use", "id": "log1", "name": "mcp__eru__append_log_line", "input": {"project": "Widget"}}
    s = parse(write_jsonl(tmp_path / "p" / "mixed.jsonl", [
        *not_typed,
        user(quoting),
        assistant([log]),
        user([{"type": "tool_result", "tool_use_id": "log1", "content": "Logged to Daily/x.md: - [[Widget]] Fixed it"}]),
        *not_typed,
    ]))
    assert s.prompts == [quoting]
    assert not s.worked_after_log


def test_parse_tolerates_odd_records(tmp_path):
    """Shapes the format doesn't promise are skipped, a bad line after a
    prompt doesn't repeat it, a tool turn's text is no prompt, a user prompt
    is never the final reply, and a plain-string log result still counts."""
    path = write_jsonl(tmp_path / "p" / "odd.jsonl", [
        user("fix the widget"),
        "{not json",
        "[" * 200_000,
        {"type": "user"},
        {"type": "user", "message": {}},
        {"type": "assistant", "message": {}},
        assistant(["x", {"type": "tool_use", "id": "t1", "name": "Edit", "input": "x"}]),
        user([{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}, {"type": "text", "text": "noise"}]),
        assistant([{"type": "tool_use", "id": "log1", "name": "mcp__eru__append_log_line", "input": {"project": "Widget"}}]),
        user([{"type": "tool_result", "tool_use_id": "log1", "content": "Logged to Daily/x.md: - [[Widget]] Fixed it"}]),
        assistant([{"type": "tool_use", "id": "log2", "name": "mcp__eru__append_log_line", "input": {"project": "Other"}}]),
        user([{"type": "tool_result", "tool_use_id": "log2"}]),
        user([{"type": "text", "text": "thanks"}]),
    ])
    s = parse(str(path))
    assert s.prompts == ["fix the widget", "thanks"]
    assert s.final == ""
    assert s.logged_projects == ["Widget"]


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ('git commit -m "One"', ["One"]),
        ("git -C D:/x commit -am 'Two words'", ["Two words"]),
        ("git commit -m 'Three' -m 'body'", ["Three"]),
        ('git commit --message="Four"', ["Four"]),
        ('git commit --message "Five"', ["Five"]),
        ('git status && git commit -m "Six" && git commit -m "Seven"', ["Six", "Seven"]),
        ("echo git committed", []),
        ("git commit -m fix:typo", ["fix:typo"]),
        ('git commit -m"Fix it"', ["Fix it"]),
        ("git commit -F msg.txt && git tag -a v1 -m 'Release'", []),
    ],
)
def test_commit_messages(command, expected):
    assert commit_messages(command) == expected


ROOT = r"D:\Code"
VAULT = r"D:\Code\Notes"
SPEC = AutomationSpec(enabled=True, projects={"Widget": "WidgetApp", "Notes": "Notes"})


@pytest.mark.parametrize(
    ("cwd", "expected"),
    [
        (r"D:\Code\Widget", "WidgetApp"),
        (r"D:\Code\Widget\src\deep", "WidgetApp"),
        (r"D:\Code\Notes", None),  # the vault, even when allowlisted
        (r"D:\Code\Notes\Daily", None),
        (r"D:\Code\Other", None),
        (r"C:\Users\me", None),
        (r"D:\Code", None),
        ("", None),
    ],
)
def test_project_for(cwd, expected):
    assert project_for(Session(SID, Path("x"), cwd=cwd), ROOT, SPEC, VAULT) == expected


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="case-insensitive filesystems only")
def test_project_for_ignores_case_on_windows_and_mac():
    assert project_for(Session(SID, Path("x"), cwd=r"d:\code\widget"), ROOT, SPEC, VAULT) == "WidgetApp"


def test_project_for_posix_paths(monkeypatch):
    spec = AutomationSpec(enabled=True, projects={"Widget": "WidgetApp"})
    s = Session(SID, Path("x"), cwd="/Users/me/GitHub/Widget/app")
    assert project_for(s, "/Users/me/GitHub", spec, "/Users/me/Vault") == "WidgetApp"
    assert project_for(s, "/Users/me/GitHub", spec, "/Users/me") is None  # projects_root inside the vault
    assert project_for(s, "/Users/me/GitHub", spec, "/Users/me/GitHub/Widget/notes") is None  # vault inside the project
    monkeypatch.setattr(sys, "platform", "linux")
    other_case = Session(SID, Path("x"), cwd="/users/me/github/Widget/app")
    assert project_for(other_case, "/Users/me/GitHub", spec, "/Users/me/Vault") is None


def test_find_transcripts_top_level_only(tmp_path, session_file):
    root = tmp_path / "projects"
    write_jsonl(root / "D--Code-Widget" / SID / "subagents" / "agent-1.jsonl", [user("x")])
    assert find_transcripts(root) == [session_file]
    assert find_transcripts(tmp_path / "nope") == []


def test_record_for_llm_limits(session_file):
    s = parse(session_file)
    s.prompts = [f"prompt {i} " + "x" * 400 for i in range(20)]
    text = record_for_llm(s, ROOT)
    assert text.startswith("Title: Fix login bug")
    assert "prompt 11" in text and "prompt 12 " not in text and "prompt 19" in text
    assert "- Widget/src/login.py" not in text and "- src/login.py" in text
    assert all(len(line) <= 302 for line in text.splitlines() if line.startswith("- prompt"))
    assert "Final reply: Fixed and tested." in text
    assert len(record_for_llm(s, ROOT, limit=500)) <= 500
    assert "\nUser prompts:\n- prompt 0 " in text
    assert "\nFiles changed:\n- src/login.py\n- tests/test_login.py\n" in text
    assert "\nCommits:\n- Fix login redirect\n- Add login test\n" in text
    s.prompts = ["two\nlines"]
    assert "\n- two lines\n" in record_for_llm(s, ROOT)


T3_NOTICES = {
    "a delegate's report": 'Delegated task "Check the \"beds\"" [completed] in child thread thread:delegated-task:7c1e (…4d1b):\nAll is well.',
    "a delegate that failed": "Delegated task [failed] (…4d1b). Use task_status with taskId node:7c1e to read the result.",
    "a delegate's report before": "Delegated task node:delegated-task:7c1e (Check [round 2]) in child thread thread:7c1e [completed]:\nAll is well.",
    "a delegate that is gone": "Delegated task node:7c1e reached a terminal state. Use task_status with taskId node:7c1e to read the result.",
    "a delegate that asks": "Delegated task node:7c1e is blocked on a question and cannot continue until it is answered. "
                            "Read it with t3_pending_request action read, threadId thread:7c1e.",
    "delegates, by name": 'Delegated tasks finished. Call task_status once per taskId in ["node:7c1e","node:7c1f"]',
    "a thread that ended": "The thread you launched, [Paint, then dry](t3-thread://v2/1/2), ended: completed. "
                           "Read it with t3_thread_read threadId 2.",
    "a pull request's news": "Update on pull request #4 (https://example.com/pull/4), which T3 Code is watching for you:\n- All checks passed",
    "a pull request that was merged": "Pull request #4 (https://example.com/pull/4) was merged into main by sam as 0a1b2c3, "
                                      "so T3 Code stopped watching it.",
    "a pull request that was closed": "Pull request #4 (https://example.com/pull/4) was closed without merging, "
                                      "so T3 Code stopped watching it. If it is reopened, call watch_pull_request to watch it again.",
    "a restart": "Note: the T3 server restarted, and this background work was cancelled before it finished. It will not report back on its own.",
    "a program that ended": "Note: the agent runtime process exited, and this background work was cancelled before it finished.",
    "a turn cut short": "Continue where you left off. Your last turn was cut short, so a command or other action it started may have "
                        "finished or may still be running.",
    "a linked machine": "The user linked my laptop with full-access access. Pass environmentId 7c1e to act there: to run a task there, use delegate_task.",
    "a hand-over": "Context handoff (delta_since_target_last_seen):\nDelivered 2 thread items. Historical material is context.",
    "hand-overs": "Context handoff (delta_since_target_last_seen, full_thread). 3 handoff records; detailed coverage references omitted.",
}
"""What T3 Code writes into a thread by itself, word for word as its build of
2026-12-22 does; the third is an older one's, as transcripts have it. The
names, ids and results are made up."""

TYPED_LIKE_A_NOTICE = [
    'Delegated task "Check the beds" [failed] again, why?',
    "Delegated task lists are hard to read",
    "Delegated task 4 is blocked on a question, please look",
    "Delegated tasks finished. What now?",
    "The thread you launched, did it end?",
    "Pull request #4 (https://example.com/pull/4) was merged into main, so go on with the next one",
    "Update on pull request #4 (https://example.com/pull/4): I rebased it",
    "Note: the T3 server restarted, look whether your work is still there",
    "Continue where you left off.",
    "Continue where you left off. Your last turn was good",
    "The user linked list in the docs is wrong",
    "Context handoff (delta) is what I want to read about",
    "What does this mean?\n\nUpdate on pull request #4 (https://example.com/pull/4), which T3 Code is watching for you:",
]


@pytest.mark.parametrize("notice", T3_NOTICES.values(), ids=T3_NOTICES)
def test_a_notice_of_t3_code_is_no_prompt(tmp_path, notice):
    assert parse(write_jsonl(tmp_path / "p" / "notice.jsonl", [user(notice), user([{"type": "text", "text": notice}])])) is None


def test_a_prompt_that_begins_like_a_notice_is_one(tmp_path):
    session = parse(write_jsonl(tmp_path / "p" / "typed.jsonl", [user(text) for text in TYPED_LIKE_A_NOTICE]))
    assert session.prompts == TYPED_LIKE_A_NOTICE


@pytest.mark.parametrize("above", ["a hand-over", "a delegate's report"])
def test_what_stands_under_a_notice_is_the_prompt(tmp_path, above):
    """T3 Code puts a message that waited, and the one a handed-over thread
    goes on with, in one turn with its own text."""
    notice = T3_NOTICES[above] + "\n\n[historical user; user_message]\nUser message:\nan older one\n\nUser message:\n"
    session = parse(write_jsonl(tmp_path / "p" / "both.jsonl", [
        user(notice + "Paint the fence\n\nand the gate"), user(notice + AGENT_SENT), user(notice + T3_NOTICES["a restart"])]))
    assert session.prompts == ["Paint the fence\n\nand the gate"]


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
