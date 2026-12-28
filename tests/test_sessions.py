"""Tests for erudition/sessions.py (v15 ticket 04).

The transcripts are made up in the shapes real ones have (2026-12-17, Claude
Code 2.1.351): an MCP tool's answer is `{"result": "..."}` as a string. A fake
`claude` stands in for the real one, so these tests show what Erudition sends
and how it takes an answer, not that the real `/context` prints that table."""

from __future__ import annotations

import base64
import datetime as dt
import itertools
import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path, PurePosixPath

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import access_world
import pace
from conftest import approve
from erudition import commands, sessions
from erudition.access import AccountView, load_lock
from erudition.sessions import PROVIDERS, AutoCompaction, Record, Split, compacts_at, known_window, recent, split_for, story
from page_world import ends, launched, messaged
from ui_world import link

SESSION = "11111111-2222-4333-8444-555555555555"
ON_THIS_DISK = "C:\\code\\widget" if sys.platform == "win32" else "/code/widget"
"""A made-up folder as this system writes one, for a session that names files
of the test's own: which paths are whole, a session's folder tells."""
CLAUDE = PROVIDERS["claude"]
WRITTEN = "Written: {}\n\n--- {} (current)\n+++ {} (new)\n"


class Log:
    """Writes a made-up transcript, one minute a record."""

    def __init__(self, cwd: str = "/code/widget", entrypoint: str = "t3-code"):
        self.lines: list[str] = []
        self.base = {"isSidechain": False, "sessionId": SESSION, "cwd": cwd, "entrypoint": entrypoint}
        self.calls = 0

    def raw(self, line: str) -> None:
        self.lines.append(line)

    def add(self, kind: str, **fields) -> None:
        at = f"2026-12-17T{10 + len(self.lines) // 60:02}:{len(self.lines) % 60:02}:00.000Z"
        self.raw(json.dumps({**self.base, "type": kind, "timestamp": at, **fields}))

    def prompt(self, text: str, **fields) -> None:
        self.add("user", **{"promptSource": "sdk", "message": {"role": "user", "content": text}, **fields})

    def answer(self, tokens: int, *blocks: dict, model: str = "claude-opus-5-5", **fields) -> None:
        usage = {"input_tokens": 2, "cache_creation_input_tokens": 8, "cache_read_input_tokens": tokens - 10,
                 "output_tokens": 999}
        self.add("assistant", message={"model": model, "content": list(blocks), "usage": usage}, **fields)

    def tool(self, name: str, given: dict, result, tokens: int = 1000, error: bool = False, **fields) -> None:
        self.calls += 1
        call = f"toolu_{self.calls}"
        self.answer(tokens, {"type": "tool_use", "id": call, "name": name, "input": given}, **fields)
        if name.startswith("mcp__") and not error:
            result = json.dumps({"result": result}, ensure_ascii=False)
        block = {"type": "tool_result", "tool_use_id": call, "content": result}
        self.add("user", message={"content": [{**block, "is_error": True} if error else block]}, **fields)

    def compaction(self, before: int, after: int, trigger: str = "auto", **fields) -> None:
        meta = {"trigger": trigger, "preTokens": before, "postTokens": after}
        self.add("system", subtype="compact_boundary", content="Conversation compacted", compactMetadata=meta, **fields)

    def data(self) -> bytes:
        return "".join(line + "\n" for line in self.lines).encode("utf-8")

    def save(self, config_dir: Path, session: str = SESSION) -> Path:
        path = config_dir / "projects" / "-code-widget" / f"{session}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(self.data())
        return path


def file(vault: str, rel: str) -> str:
    return f"{vault}/{rel}"


def everything(vault: str) -> Log:
    """One of each event, each way a call can fail, and a compaction."""
    log = Log(cwd=ON_THIS_DISK)
    log.raw(json.dumps({"type": "mode", "mode": "normal"}))
    log.prompt("Plan the widget")                                                                        # 10:01
    log.raw(json.dumps({"type": "ai-title", "aiTitle": "Widget plan"}))
    log.tool("mcp__my-notes__read_note", {"path": "01-Projects/Widget.md"}, "# Widget\n")                # 10:03, 04
    log.tool("mcp__my-notes__read_note", {"path": "No.md"}, "Note not found: No.md")
    log.tool("mcp__my-notes__read_note", {"path": "No.md"}, "Refused: acme has no grant for this path.")
    log.tool("mcp__my-notes__read_note", {"path": "No.md"}, "boom", error=True)
    log.tool("Read", {"file_path": file(vault, "Memory/style.md")}, "1\tShort\n")                        # 10:11, 12
    log.tool("Read", {"file_path": file(vault, "Memory/no.md")}, "<tool_use_error>no", error=True)
    log.tool("Read", {"file_path": f"{ON_THIS_DISK}/main.py"}, "1\tpass\n")
    log.tool("mcp__other__write_note", {"path": "New.md", "content": "# New\n"}, "Written: New.md")      # 10:17, 18
    log.tool("mcp__other__write_note", {"path": "New.md", "content": "x"}, "Note already exists: New.md. Pass …")
    log.tool("mcp__other__write_note", {"path": "B.md", "content": "x", "dry_run": True}, "Dry run: would create B.md")
    log.tool("mcp__other__append_to_note", {"path": "New.md", "content": "more"}, WRITTEN.format(*["New.md"] * 3))
    log.tool("mcp__other__append_to_note", {"path": "New.md", "content": "x"}, "Nothing written: New.md is locked …")
    log.tool("mcp__other__str_replace_in_note", {"path": "New.md", "old_string": "a" * 2001, "new_string": "b"},
             WRITTEN.format(*["New.md"] * 3))                                                            # 10:27, 28
    log.tool("mcp__other__save_memory", {"type": "fact", "name": "Blue", "content": "Blue"},
             "Written: Memory/fact_blue.md; indexed in Memory/MEMORY.md")                                # 10:29, 30
    log.tool("mcp__other__save_memory", {"type": "fact", "name": "Red", "content": "R"}, "Not saved: this vault …")
    log.tool("Write", {"file_path": file(vault, "Made.md"), "content": "hi"}, "File created successfully at: …")
    log.tool("Write", {"file_path": file(vault, "Made.md"), "content": "ho"}, "The file … has been updated …")
    log.tool("Edit", {"file_path": file(vault, "Made.md"), "old_string": "ho", "new_string": "hey"}, "The file …")
    log.tool("MultiEdit", {"file_path": file(vault, "Made.md"), "edits": [
        {"old_string": "h", "new_string": "H"}, {"old_string": "y", "new_string": "Y"}]}, "Applied 2 edits")
    log.tool("Edit", {"file_path": file(vault, "Made.md"), "old_string": "q", "new_string": "r"}, "no", error=True)
    log.compaction(50_000, 4_000)                                                                        # 10:43
    log.tool("mcp__my-notes__append_log_line", {"project": "Widget", "what": "Planned it", "outcome": "ready"},
             "Logged to Daily/2026-12-17.md: - [[Widget]] Planned it → ready", tokens=20_000)            # 10:44, 45
    log.tool("mcp__my-notes__append_log_line", {"project": "Widget", "what": "Again"},
             "Already logged: ^abc is in Daily/2026-12-17.md. Nothing written.", tokens=21_000)
    log.tool("mcp__my-notes__append_log_line", {"project": "Widget", "what": "Again"},
             "Not logged: the vault is locked. Try again.", tokens=22_000)
    log.tool("Read", {"file_path": file(vault, "Sub.md")}, "1\tsub\n", tokens=900_000, isSidechain=True)
    log.compaction(900_000, 1, isSidechain=True)
    log.raw("{not json")
    log.raw('["a list"]')
    return log


def at(minute: int) -> str:
    return f"2026-12-17T10:{minute:02}:00.000Z"


def changed(minute: int, path: str, *parts: tuple[str, str], created: bool = False) -> dict:
    return {"kind": "changed", "at": at(minute), "path": path, "created": created,
            "parts": [{"before": before, "after": after} for before, after in parts]}


EVENTS = [
    {"kind": "started", "at": at(1)},
    {"kind": "read", "at": at(4), "path": "01-Projects/Widget.md"},
    {"kind": "read", "at": at(12), "path": "Memory/style.md"},
    changed(18, "New.md", ("", "# New\n"), created=True),
    changed(24, "New.md", ("", "more")),
    {"kind": "changed", "at": at(28), "path": "New.md", "created": False,
     "parts": [{"before": "a" * 2000, "after": "b", "cut": True}]},
    changed(30, "Memory/fact_blue.md", ("", "Blue"), created=True),
    changed(34, "Made.md", ("", "hi"), created=True),
    changed(36, "Made.md", ("", "ho")),
    changed(38, "Made.md", ("ho", "hey")),
    changed(40, "Made.md", ("h", "H"), ("y", "Y")),
    {"kind": "compacted", "at": at(43), "before": 50_000, "after": 4_000, "auto": True},
    {"kind": "logged", "at": at(45), "project": "Widget", "what": "Planned it", "outcome": "ready"},
]


def read(data: bytes, tmp_path: Path) -> Record:
    path = tmp_path / f"{SESSION}.jsonl"
    path.write_bytes(data)
    return CLAUDE.open(path).read()


def test_a_session_with_one_of_everything(tmp_path):
    vault = tmp_path / "my-vault"
    record = read(everything(vault.as_posix()).data(), tmp_path)
    assert (record.session, record.title, record.cwd, record.model, record.entrypoint) == (
        SESSION, "Widget plan", ON_THIS_DISK, "claude-opus-5-5", "t3-code")
    assert (record.started, record.updated) == (at(1), at(49))
    assert (record.tokens, record.window, record.compactions) == (22_000, None, 1)
    assert record.growth == [(at(3), 1000), (at(43), 50_000), (at(43), 4_000),
                             (at(44), 20_000), (at(46), 21_000), (at(48), 22_000)]
    assert story(record, vault) == EVENTS


WHOLE = everything("/v/my-vault").data()


@settings(max_examples=60, deadline=None)
@given(cuts=st.lists(st.integers(0, len(WHOLE)), max_size=12))
def test_read_in_pieces_is_read_in_one_go(tmp_path_factory, cuts):
    tmp = tmp_path_factory.mktemp("pieces")
    whole = read(WHOLE, tmp)
    path = tmp / "pieces" / f"{SESSION}.jsonl"
    path.parent.mkdir()
    path.write_bytes(b"")
    reader = CLAUDE.open(path)
    edges = [0, *sorted(cuts), len(WHOLE)]
    for start, end in zip(edges, edges[1:], strict=False):
        with path.open("ab") as f:
            f.write(WHOLE[start:end])
        reader.read()
    assert reader.read() == whole


def test_a_shrunk_or_replaced_file_is_read_again_and_a_deleted_one_keeps_its_record(tmp_path):
    path = tmp_path / f"{SESSION}.jsonl"
    long, short, other = Log(), Log(), Log()
    long.prompt("one")
    long.answer(5000)
    short.answer(100)
    for _ in range(9):
        other.answer(700, model="claude-new")
    path.write_bytes(long.data())
    reader = CLAUDE.open(path)
    assert reader.read().tokens == 5000
    path.write_bytes(short.data())
    assert (reader.read().tokens, reader.read().started) == (100, at(0))
    path.write_bytes(other.data())
    assert (reader.read().model, len(reader.read().growth)) == ("claude-new", 1)
    path.unlink()
    assert reader.read().tokens == 700


def test_a_session_with_no_answer_yet_and_one_just_compacted(tmp_path):
    log = Log()
    log.prompt("Hello")
    record = read(log.data(), tmp_path)
    assert (record.tokens, record.model, record.growth) == (0, "", [])
    log.answer(9000)
    log.answer(0 + 10, model="<synthetic>")
    log.compaction(9100, 700, trigger="manual")
    record = read(log.data(), tmp_path)
    assert (record.tokens, record.model, record.compactions) == (700, "claude-opus-5-5", 1)
    assert record.events[-1]["auto"] is False


def test_growth_is_thinned_but_keeps_every_compaction(tmp_path):
    log = Log()
    for turn in range(1, 1001):
        log.answer(1000 + turn)
        if turn % 300 == 0:
            log.compaction(500_000 + turn, turn)
    growth = read(log.data(), tmp_path).growth
    tokens = [t for _, t in growth]
    assert len(growth) == 120
    assert {500_300, 300, 500_600, 600, 500_900, 900} <= set(tokens)
    assert (tokens[0], tokens[-1]) == (1001, 2000)


@pytest.mark.parametrize("junk", [
    {"type": "assistant", "message": "x"},
    {"type": "assistant", "message": {"model": 3, "usage": {"input_tokens": "9"}, "content": [None, {"type": "tool_use"}]}},
    {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t", "name": "Edit", "input": {"edits": 4}}]}},
    {"type": "user", "timestamp": 5, "message": {"content": [{"type": "tool_result", "tool_use_id": ["x"]}]}},
    {"type": "system", "subtype": "compact_boundary", "compactMetadata": None},
    {"type": "custom-title", "customTitle": None},
])
def test_a_record_of_another_shape_breaks_nothing(tmp_path, junk):
    log = Log()
    log.raw(json.dumps(junk))
    log.answer(5000)
    assert read(log.data(), tmp_path).tokens == 5000


def test_an_account_sees_only_notes_and_projects_it_may_read(tmp_path):
    world = access_world.build(tmp_path)
    approve(world.vault)
    lock = load_lock(world.vault)
    log = Log(cwd=ON_THIS_DISK)
    for path in ("01-Projects/Kestrel/Kestrel.md", "05-Self/Diary.md", "System/../05-Self/Diary.md", "../outside.md"):
        log.tool("mcp__my-notes__read_note", {"path": path}, "text")
    log.tool("Write", {"file_path": str(world.vault / "05-Self" / "Diary.md"), "content": "Dear diary"}, "The file …")
    log.tool("Read", {"file_path": str(world.vault / "Memory" / "writing.md")}, "text")
    for project in ("kestrel", "Orion"):
        log.tool("mcp__my-notes__append_log_line", {"project": project, "what": "Did it"}, "Logged to Daily/x.md: …")
    record = read(log.data(), tmp_path)

    def told(view):
        return [e.get("path") or e.get("project") for e in story(record, world.vault, view) if e["kind"] != "started"]

    assert told(AccountView("tundra", lock, world.vault)) == [
        "01-Projects/Kestrel/Kestrel.md", "Memory/writing.md", "kestrel"]
    assert told(None) == ["01-Projects/Kestrel/Kestrel.md", "05-Self/Diary.md", "05-Self/Diary.md", "05-Self/Diary.md",
                          "Memory/writing.md", "kestrel", "Orion"]


def commands_told(record: Record, vault: Path, view: AccountView | None = None) -> list[dict]:
    return [event for event in story(record, vault, view) if event["kind"] == "command"]


def test_a_command_tells_when_it_was_called_and_whether_it_failed(tmp_path):
    log = Log()
    log.tool("Bash", {"command": "make build"}, "built")                                                 # 10:00, 01
    log.tool("PowerShell", {"command": "git status"}, "fatal: not a repository", error=True)             # 10:02, 03
    log.tool("Bash", {"command": "sleep 9", "run_in_background": True}, "Command running in background") # 10:04, 05
    log.tool("Bash", {"command": "make subagent"}, "built", isSidechain=True)
    log.tool("Bash", {"command": ["not", "text"]}, "?")                                                  # 10:08, 09
    log.answer(1000, {"type": "tool_use", "id": "toolu_open", "name": "Bash", "input": {"command": "pytest -q"}})
    assert commands_told(read(log.data(), tmp_path), tmp_path) == [
        {"kind": "command", "at": at(0), "said": "make build", "failed": False},
        {"kind": "command", "at": at(2), "said": "git status", "failed": True},
        {"kind": "command", "at": at(4), "said": "sleep 9", "routine": True},
        {"kind": "command", "at": at(8), "said": "a command", "failed": False},
        {"kind": "command", "at": at(10), "said": "pytest -q"},
    ]


def test_an_account_reads_a_command_by_its_known_words(tmp_path):
    world = access_world.build(tmp_path)
    approve(world.vault)
    log = Log()
    log.tool("Bash", {"command": "git commit -m client-x"}, "1 file changed")
    record = read(log.data(), tmp_path)
    assert commands_told(record, world.vault, AccountView("tundra", load_lock(world.vault), world.vault)) == [
        {"kind": "command", "at": at(0), "said": "git commit", "failed": False}]
    assert [event["said"] for event in commands_told(record, world.vault)] == ["git commit -m client-x"]


def test_a_commands_result_leaves_a_record_read_before_it_as_it_was(tmp_path):
    log = Log()
    log.answer(1000, {"type": "tool_use", "id": "toolu_1", "name": "Bash", "input": {"command": "pytest -q"}})
    path = tmp_path / f"{SESSION}.jsonl"
    path.write_bytes(log.data())
    reader = CLAUDE.open(path)
    before = reader.read()
    log.add("user", message={"content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": "1 failed", "is_error": True}]})
    path.write_bytes(log.data())
    assert [event.get("failed") for event in commands_told(reader.read(), tmp_path)] == [True]
    assert [event.get("failed") for event in commands_told(before, tmp_path)] == [None]


def read_told(log: Log, tmp_path: Path) -> list[tuple]:
    """Every `.md` file the Story names of a session, wherever it lies, with
    the minute and whether it was only searched."""
    told = story(read(log.data(), tmp_path), tmp_path / "my-vault", outside=lambda path: "")
    return [(event["at"], event["path"], event.get("searched", False)) for event in told if event["kind"] == "read"]


def test_the_notes_a_command_read_are_told_at_its_call(tmp_path):
    log = Log()
    log.tool("Bash", {"command": "cat a.md B.MD a.md main.py; grep x c.md"}, "text")                     # 10:00, 01
    log.tool("Bash", {"command": "cat plan.md"}, "text", cwd="/code/widget/specs")
    log.tool("PowerShell", {"command": "Get-Content d.md; Select-String x e.md"}, "text")
    log.tool("Read", {"file_path": "f.md"}, "text")                                                      # 10:06, 07
    log.tool("Grep", {"pattern": "x", "path": "g.md"}, "g.md: x")                                        # 10:08, 09
    log.tool("Grep", {"pattern": "x", "path": "docs"}, "docs/h.md")
    log.tool("Grep", {"pattern": "x", "path": "main.py"}, "main.py")
    assert read_told(log, tmp_path) == [
        (at(0), "/code/widget/a.md", False), (at(0), "/code/widget/B.MD", False), (at(0), "/code/widget/c.md", True),
        (at(2), "/code/widget/specs/plan.md", False), (at(4), "/code/widget/d.md", False), (at(4), "/code/widget/e.md", True),
        (at(7), "/code/widget/f.md", False), (at(8), "/code/widget/g.md", True)]


def targets(record: Record) -> list[tuple[str, str]]:
    """What "What fills it" and "How it got here" name of each tool's item, in order."""
    items = itertools.chain(record.waiting, *(step["items"] for step in record.steps))
    return sorted((item["name"], item["target_kind"], item["target"]) for item in items if "target" in item and item["name"] != "Reply")


def test_a_file_tool_names_its_file_from_the_folder_it_ran_in(tmp_path, monkeypatch):
    """Claude Code takes `~` and a name from the folder the shell stands in,
    and writes both down as they were given (2.1.353, tried). Every line has the folder of its moment."""
    monkeypatch.setattr(Path, "home", staticmethod(lambda: PurePosixPath("/home/me")))
    log, there, vault = Log(), "/code/other/docs", PurePosixPath("/home/me/my-vault")
    log.tool("Read", {"file_path": "a.md"}, "text", cwd=there)                                           # 10:00, 01
    log.tool("Read", {"file_path": "~/b.md"}, "text")
    log.tool("Grep", {"pattern": "x", "path": "c.md"}, "text", cwd=there)                                # 10:04, 05
    log.tool("Grep", {"pattern": "x", "path": "~/d.md"}, "text")
    log.tool("Read", {"file_path": "../e.md"}, "text", cwd=there)                                        # 10:08, 09
    log.tool("Edit", {"file_path": "f.md", "old_string": "a", "new_string": "b"}, "The file …", cwd=str(vault / "Daily"))
    log.tool("Write", {"file_path": "~/my-vault/g.md", "content": "x"}, "File created successfully at: …")
    log.tool("NotebookEdit", {"notebook_path": "h.ipynb", "new_source": "x"}, "ok", cwd=there)
    log.tool("Read", {"file_path": "/abs/i.md"}, "text", cwd=there)                                      # 10:16, 17
    log.answer(2000)
    record = read(log.data(), tmp_path)
    named = [("/code/other/docs/a.md", at(1)), ("/home/me/b.md", at(3)), ("/code/other/docs/../e.md", at(9)), ("/abs/i.md", at(17))]
    searched = [("/code/other/docs/c.md", at(4)), ("/home/me/d.md", at(6))]
    assert read_told(log, tmp_path) == sorted([*((when, path, False) for path, when in named), *((when, path, True) for path, when in searched)])
    assert [(event["path"], event["created"]) for event in story(record, vault) if event["kind"] == "changed"] == [("Daily/f.md", False), ("g.md", True)]
    assert record.reads == {path: 1 for path, _ in (*named, *searched)}
    assert targets(record) == [
        ("Edit", "path", "/home/me/my-vault/Daily/f.md"), ("Grep", "text", "x"), ("Grep", "text", "x"),
        ("NotebookEdit", "path", "/code/other/docs/h.ipynb"),
        *(("Read", "path", path) for path in sorted(path for path, _ in named)), ("Write", "path", "/home/me/my-vault/g.md")]


NO_PLACE = ["\\\\server\\share\\x.md", "//server/share/x.md", "\\Users\\x.md", "/Users/x.md", "C:x.md", "$HOME/x.md", "~me/x.md", " x.md",
            "Microsoft.PowerShell.Core\\FileSystem::C:\\code\\x.md", "docs.\\x.md"]


@pytest.mark.parametrize("name", NO_PLACE)
@pytest.mark.parametrize("tool, key, says", [
    ("Read", "file_path", "{}"), ("Grep", "path", "{}"), ("Bash", "command", "cat '{}'"), ("PowerShell", "command", "Get-Content '{}'")])
def test_a_file_without_a_place_is_told_by_its_name_and_to_no_account(tmp_path, tool, key, says, name):
    """Of a session on Windows, whose vault is around it: the name is no
    note's, no folder is made up, and nothing counts it for a file that was read."""
    world = access_world.build(tmp_path)
    approve(world.vault)
    log = Log(cwd="C:\\code\\widget")
    log.tool(tool, {key: says.format(name)}, "text")
    log.answer(2000)
    record = read(log.data(), tmp_path)

    def told(view: AccountView | None, **how) -> list[dict]:
        return [{key: value for key, value in event.items() if key != "at"} for event in story(record, world.vault, view, **how) if event["kind"] == "read"]

    assert told(None, outside=lambda path: "a made-up folder") == [
        {"kind": "read", "path": name, "folder": "", **({"searched": True} if tool == "Grep" else {})}]
    assert told(None) == told(AccountView("tundra", load_lock(world.vault), world.vault), outside=lambda path: "a folder") == []
    assert record.reads == record.note_chars == {}
    assert [row for row in targets(record) if row[1] == "path"] == []
    if tool == "Read":
        assert targets(record) == [("Read", "text", name)]


def test_a_call_that_names_no_file_tells_of_none(tmp_path):
    log = Log()
    for tool in ("Read", "Edit", "Grep", "Glob", "Bash"):
        log.tool(tool, {"pattern": "x"}, "text")
    record = read(log.data(), tmp_path)
    assert [event["kind"] for event in record.events] == ["started", "command"]
    assert targets(record) == [("Grep", "text", "x")] and record.reads == {}


def test_a_command_that_read_nothing_in_the_end_tells_no_note(tmp_path):
    """One that failed, was refused, runs in the background or was moved
    there, was a subagent's, or has no result yet."""
    log = Log()
    log.tool("Bash", {"command": "cat a.md"}, "Exit code 1\ncat: a.md: No such file or directory", error=True)
    log.tool("Bash", {"command": "cat a.md"}, "The user doesn't want to proceed with this tool use.", error=True)
    log.tool("Bash", {"command": "cat a.md"}, "<tool_use_error>Cancelled</tool_use_error>")
    log.tool("Bash", {"command": "cat a.md", "run_in_background": True}, "Command running in background with ID: b1")
    log.tool("Bash", {"command": "cat a.md"}, "Command did not complete", toolUseResult={"backgroundTaskId": "b2"})
    log.tool("Bash", {"command": "cat a.md"}, "text", isSidechain=True)
    log.tool("Grep", {"pattern": "x", "path": "a.md"}, "<tool_use_error>No such file</tool_use_error>", error=True)
    log.answer(1000, {"type": "tool_use", "id": "toolu_open", "name": "Bash", "input": {"command": "cat a.md"}})
    assert read_told(log, tmp_path) == []


def test_a_command_tells_only_the_notes_it_surely_read(tmp_path):
    """The result of a call decides, and it is that call's own."""
    log = Log()
    log.tool("Bash", {"command": "cat a.md gone.md | head -500"}, "text\n" * 300 + "cat: gone.md: No such file or directory\n")
    log.tool("Bash", {"command": "pushd ../other && cat b.md && popd && grep x c.md"}, "~/other\ntext")
    log.tool("Bash", {"command": "[ -f d.md ] && cat d.md; ls"}, "main.py")
    log.tool("PowerShell", {"command": "gc gone.md; gc e.md"},
             "Get-Content: Cannot find path '/code/widget/gone.md' because it does not exist.\ntext")
    assert read_told(log, tmp_path) == [
        (at(0), "/code/widget/a.md", False), (at(2), "/code/other/b.md", False), (at(2), "/code/widget/c.md", True),
        (at(6), "/code/widget/e.md", False)]


def test_a_file_that_a_link_makes_another_one_is_not_told(tmp_path):
    """`cat link/../x.md` opens the file beside what the link leads to. Its
    folder in the command's text is the one beside the link."""
    code, elsewhere = tmp_path / "code", tmp_path / "elsewhere" / "deep"
    elsewhere.mkdir(parents=True)
    (code / "plain").mkdir(parents=True)
    link(code / "link", elsewhere)
    log = Log()
    for command in ("cat link/../a.md", "cd link && cat ../b.md", "cat plain/../c.md", "cd link && cd .. && cat d.md", "cat link/e.md",
                    "cat gone/../f.md"):
        log.tool("Bash", {"command": command}, "text", cwd=str(code))
    told = [Path(path) for _, path, _ in read_told(log, tmp_path)]
    assert told == [code / "c.md", code / "d.md", code / "link" / "e.md", code / "f.md"]
    record = read(log.data(), tmp_path)
    assert not [event for event in story(record, tmp_path / "my-vault", outside=lambda path: "") if "reached" in event]


def test_parallel_commands_each_tell_their_own_notes(tmp_path):
    log = Log()
    log.answer(1000, *({"type": "tool_use", "id": f"toolu_{name}", "name": "Bash", "input": {"command": f"cat {name}.md"}}
                       for name in "abc"))
    for name, error in (("c", False), ("a", True), ("b", False)):
        log.add("user", message={"content": [{"type": "tool_result", "tool_use_id": f"toolu_{name}", "content": "text", "is_error": error}]})
    assert [path for _, path, _ in read_told(log, tmp_path)] == ["/code/widget/b.md", "/code/widget/c.md"]
    told = commands_told(read(log.data(), tmp_path), tmp_path)
    assert [(event["said"], event["failed"]) for event in told] == [("cat a.md", True), ("cat b.md", False), ("cat c.md", False)]


@pytest.mark.parametrize("command, result, routine", [
    ("grep x a.md", "", True),
    ("grep x a.md", "Exit code 1", True),
    ("cat a.md | grep x", "Exit code 1\n", True),
    ("ls | grep x", "Exit code 1", True),
    ("ls | grep x", "Exit code 2", False),
    ("grep x a.md", "Exit code 2\ngrep: a.md: No such file", False),
    ("grep x a.md", "Exit code 127", False),
    ("grep x a.md", "The user doesn't want to proceed with this tool use.", False),
    ("ls build", "Exit code 1\nls: build: No such file", False),
    ("make", "", False),
])
def test_a_routine_command_that_failed_is_routine_no_more(tmp_path, command, result, routine):
    """But for a search or a comparison, whose exit code 1 is an answer.
    Claude Code starts the result of a failed command with its exit code: of
    179 failed ones in 57 real sessions (2.1.353), 95 say one, and 84 were
    refused or never ran."""
    log = Log()
    log.tool("Bash", {"command": command}, result or "text", error=bool(result))
    (event,) = commands_told(read(log.data(), tmp_path), tmp_path)
    assert (event.get("routine", False), event["failed"]) == (routine, bool(result))


@pytest.mark.parametrize("command, result, routine", [
    ("git checkout src", "Updated 3 paths from the index", False),
    ("git status && git checkout src 2>&1 | tail -1", "On branch main\nUpdated 1 path from 4f1c2ab\n", False),
    ("git log -300 && git checkout src", "a commit\n" * 300 + "Updated 1 path from the index", False),
    ("git checkout src", "Switched to branch 'src'", True),
    ("git checkout src", "", True),
    ("grep -rn checkout notes", "Updated 1 path from the index", True),
])
def test_a_checkout_of_files_is_told_from_a_branchs_by_its_result(tmp_path, command, result, routine):
    """`src` can name either; the words are those the next test has git say."""
    log = Log()
    log.tool("Bash", {"command": command}, result)
    (event,) = commands_told(read(log.data(), tmp_path), tmp_path)
    assert event.get("routine", False) is routine


def test_git_says_how_many_files_it_put_back(tmp_path):
    """On its error output (2.56), for a folder's name alone as well."""
    def git(*args: str) -> str:
        done = subprocess.run(["git", "-C", str(tmp_path), *args], capture_output=True, text=True, encoding="utf-8", timeout=60,
                              env={**os.environ, "LC_ALL": "C", "LANGUAGE": ""}, check=True)
        return done.stderr

    git("init", "-q")
    (tmp_path / "src").mkdir()
    for text in ("kept", "lost"):
        (tmp_path / "src" / "a.txt").write_text(text, encoding="utf-8")
        if text == "kept":
            git("add", "src")
    assert commands.threw_files_away("git checkout src", git("checkout", "src"))
    assert (tmp_path / "src" / "a.txt").read_text(encoding="utf-8") == "kept"


def a_brook_of_commands(turns: int) -> bytes:
    log = Log()
    for _ in range(turns):
        log.tool("Bash", {"command": " && ".join(f"cd {n}-meadow && cd .." for n in range(190)) + " && cat a.md"}, "The brook runs on.\n" * 1_500)
    return log.data()


def test_what_only_the_story_asks_of_a_command_is_worked_out_when_it_asks_and_once(tmp_path):
    """And told the same again. That it is worked out once shows in the time, which is the next test's."""
    record = read(a_brook_of_commands(3), tmp_path)
    for _ in range(2):
        assert [event["kind"] for event in story(record, tmp_path, outside=lambda path: "")] == ["started", *["command", "read"] * 3]


@pytest.mark.speed
def test_a_story_told_again_takes_a_tenth_of_the_first(tmp_path, within):
    """The start page reads the transcript of every session and asks none of
    it, and an open thread's Story is told again at each new line. Each move
    before a read is looked for in the result, which took 2.7 times as long
    as reading did (2026-12-24): the first Story has that still to do, and
    the next one nothing of it. Both are held to what this machine takes for
    the other, since no number of passes fits them all."""
    data, records = a_brook_of_commands(30), []

    def told() -> list[dict]:
        return story(records[0], tmp_path, outside=lambda path: "")

    reading = pace.seconds(lambda: records.append(read(data, tmp_path)))
    begun = time.process_time()
    told()
    asking = time.process_time() - begun
    within(reading, asking, "the reading")
    within(pace.seconds(told), asking / 10, "the second Story")
    assert [event["kind"] for event in told()] == ["started", *["command", "read"] * 30]


def test_a_powershell_command_is_never_routine(tmp_path):
    """Its text is read as Bash's to judge it, and `(…)` runs what it holds."""
    log = Log()
    log.tool("PowerShell", {"command": "mkdir (Remove-Item build)"}, "")
    assert "routine" not in commands_told(read(log.data(), tmp_path), tmp_path)[0]


def test_a_note_outside_the_vault_is_told_with_its_folder_if_the_viewer_may_know_of_it(tmp_path):
    """`outside` says which, and gives the folder; without it none is told.
    A file that isn't a note, or was changed, isn't."""
    vault, there = tmp_path / "my-vault", f"{ON_THIS_DISK}{os.sep}"
    log = Log(cwd=ON_THIS_DISK)
    log.tool("Bash", {"command": f"cat specs/plan.md secret.md main.py; grep x {vault.as_posix()}/Beds.md"}, "text")
    log.tool("Read", {"file_path": "main.py"}, "text")
    log.tool("Write", {"file_path": "specs/plan.md", "content": "x"}, "File created successfully at: …")
    record = read(log.data(), tmp_path)

    def told(**how) -> list[dict]:
        return [event for event in story(record, vault, **how) if event["kind"] in ("read", "changed")]

    asked: list[str] = []
    assert told(outside=lambda path: (asked.append(path), None if "secret" in path else "specs")[1]) == [
        {"kind": "read", "at": at(0), "path": f"{there}specs{os.sep}plan.md", "folder": "specs"},
        {"kind": "read", "at": at(0), "path": "Beds.md", "searched": True}]
    assert set(asked) == {f"{there}specs{os.sep}plan.md", f"{there}secret.md"}
    assert told() == [{"kind": "read", "at": at(0), "path": "Beds.md", "searched": True}]


def test_a_vault_reached_through_a_link_is_the_same_vault(tmp_path):
    vault, link = tmp_path / "my-vault", tmp_path / "link"
    vault.mkdir()
    (vault / "Note.md").write_text("x", encoding="utf-8")
    try:
        link.symlink_to(vault, target_is_directory=True)
    except OSError:
        pytest.skip("this machine doesn't let the user make links")
    log = Log(cwd=ON_THIS_DISK)
    log.tool("Read", {"file_path": str(link / "Note.md")}, "x")
    log.tool("Read", {"file_path": str(vault / "Note.md")}, "x")
    log.tool("Read", {"file_path": str(tmp_path / "my-vault-2" / "Note.md")}, "x")
    record = read(log.data(), tmp_path)
    for opened_as in (vault, link):
        assert [e.get("path") for e in story(record, opened_as)] == [None, "Note.md", "Note.md"]


class WindowsVault:
    """Stands in for the Path of a vault on Windows, on any machine."""

    def __fspath__(self):
        return "C:\\Users\\dev\\my-vault"

    __str__ = __fspath__


def test_windows_paths_are_told_with_slashes(tmp_path):
    log = Log(cwd="C:\\Users\\dev\\my-vault\\System")
    log.tool("Edit", {"file_path": "C:\\Users\\dev\\my-vault\\Daily\\a.md", "old_string": "", "new_string": "b"}, "ok")
    log.tool("Read", {"file_path": "x.toml"}, "ok")
    log.tool("Read", {"file_path": "D:\\my-vault\\x.md"}, "ok")
    log.tool("mcp__n__read_note", {"path": "Daily\\a.md"}, "ok")
    told = story(read(log.data(), tmp_path), WindowsVault())
    assert [e.get("path") for e in told] == [None, "Daily/a.md", "System/x.toml", "Daily/a.md"]


TABLE = """## Context Usage

**Model:** claude-opus-5-5  
**Tokens:** 60.5k / 200k (30%)

### Estimated usage by category

| Category | Tokens | Percentage |
|----------|--------|------------|
| System prompt | 5.4k | 2.7% |
| MCP tools | 650 | 0.3% |
| MCP tools (deferred) | 18.8k | 9.4% |
| Moon rays | 450 | 0.2% |
| Messages | 54k | 27% |
| Free space | 106.5k | 53.2% |
| Autocompact buffer | 33k | 16.5% |

### Skills

| Skill | Source | Tokens |
|-------|--------|--------|
| verify | Project | 90 |
"""

FAKE_CLAUDE = r'''
import json, os, pathlib, subprocess, sys, time
here = pathlib.Path(__file__).parent
with open(here / "runs.jsonl", "a", encoding="utf-8") as f:
    env = {k: v for k, v in os.environ.items() if k.startswith(("T3CODE_", "ERUDITION_", "CLAUDE", "ERU_"))}
    f.write(json.dumps({"argv": sys.argv[1:], "env": env, "cwd": os.getcwd()}) + "\n")
mode = (here / "mode").read_text(encoding="utf-8")
if mode == "hang":
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    (here / "pids").write_text(f"{os.getpid()} {child.pid}", encoding="utf-8")
    time.sleep(60)
if mode == "junk":
    print("not json")
    sys.exit(0)
if mode == "slow":
    time.sleep(1)
table = (here / "table.md").read_text(encoding="utf-8")
print(json.dumps({"type": "result", "is_error": mode == "error", "result": table}))
sys.exit(1 if mode == "fail" else 0)
'''


class FakeClaude:
    def __init__(self, folder: Path):
        self.folder = folder
        self.set("good", TABLE)

    def set(self, mode: str, table: str = TABLE) -> None:
        (self.folder / "mode").write_text(mode, encoding="utf-8")
        (self.folder / "table.md").write_text(table, encoding="utf-8")

    @property
    def runs(self) -> list[dict]:
        log = self.folder / "runs.jsonl"
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []


@pytest.fixture
def claude(tmp_path, monkeypatch):
    """A `claude` on PATH (a `.cmd` on Windows, as npm installs it) and no
    memory of earlier failures."""
    folder = tmp_path / "bin"
    folder.mkdir()
    (folder / "fake.py").write_text(FAKE_CLAUDE, encoding="utf-8")
    if os.name == "nt":
        (folder / "claude.cmd").write_text(f'@"{sys.executable}" "{folder / "fake.py"}" %*\n', encoding="utf-8")
    else:
        (folder / "claude").write_text(f'#!/bin/sh\n"{sys.executable}" "{folder / "fake.py"}" "$@"\n', encoding="utf-8")
        (folder / "claude").chmod(0o755)
    monkeypatch.setenv("PATH", str(folder) + os.pathsep + os.environ["PATH"])
    monkeypatch.setattr(sessions, "_failed", {})
    return FakeClaude(folder)


@pytest.fixture
def record(tmp_path):
    return Record(SESSION, cwd=str(tmp_path), model="claude-opus-5-5", tokens=60_000)


def test_the_split_names_what_fills_the_context(claude, record, tmp_path, monkeypatch):
    for name in ("T3CODE_THREAD_ID", "ERUDITION_VAULT_PATH", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR"):
        monkeypatch.setenv(name, "inherited")
    account = tmp_path / "work"
    split = split_for(CLAUDE, record, "personal", account, tmp_path / "cache")
    assert split is not None
    assert split.as_json() == {"tokens": 60_500, "window": 200_000, "parts": [
        {"name": "System prompt", "group": "setup", "tokens": 5_400},
        {"name": "MCP tools", "group": "setup", "tokens": 650},
        {"name": "Moon rays", "group": "setup", "tokens": 450},
        {"name": "Messages", "group": "conversation", "tokens": 54_000},
        {"name": "Free space", "group": "free", "tokens": 106_500},
        {"name": "Autocompact buffer", "group": "reserved", "tokens": 33_000},
    ]}
    (run,) = claude.runs
    assert run["argv"] == ["-p", "--resume", SESSION, "--fork-session", "--no-session-persistence",
                           "--output-format", "json", "/context"]
    assert run["env"] == {"CLAUDE_CONFIG_DIR": str(account), "ERU_AUTOMATION": "1"}
    assert os.path.samefile(run["cwd"], tmp_path)


SETUP_ITEMS = (Path(__file__).parent / "fixtures" / "context" / "setup-items.md").read_text(encoding="utf-8")


def reported(name: str, tokens: int, **more) -> dict:
    return {"name": name, "tokens": tokens, "source": "reported", **more}


SETUP_SPLIT = {"tokens": 48_200, "window": 400_000, "parts": [
    {"name": "System prompt", "group": "setup", "tokens": 5_300},
    {"name": "System tools", "group": "setup", "tokens": 11_700},
    {"name": "MCP tools", "group": "setup", "tokens": 1_200, "items": [
        reported("my-notes", 10_364, key="my-notes", items=[
            reported("read_note", 964, key="mcp__my-notes__read_note"),
            reported("write_note", 1_400, key="mcp__my-notes__write_note"),
            reported("search", 8_000, key="mcp__my-notes__search"),
        ]),
        reported("weather", 480, key="weather", items=[reported("forecast", 480, key="mcp__weather__forecast")]),
        reported("my__tracker", 92, key="my__tracker", items=[
            reported("list_tasks", 92, key="mcp__my__tracker__list_tasks")]),
    ]},
    {"name": "MCP server instructions", "group": "setup", "tokens": 400},
    {"name": "Memory files", "group": "setup", "tokens": 3_900, "items": [
        reported("/home/me/.claude/CLAUDE.md", 2_000, kind="User"),
        reported("C:\\code\\widget\\CLAUDE.md", 1_900, kind="Project"),
        reported("/code/a|b/CLAUDE.md", 11_700, kind="Project"),
    ]},
    {"name": "Skills", "group": "setup", "tokens": 540, "items": [
        reported("plan-trip", 120, kind="User", key="plan-trip"),
        reported("tidy", 20, kind="User", key="tidy"),
        reported("tidy", 60, kind="Built-in", key="tidy"),
        reported("acme-skills:report", 340, kind="claude.ai sync", key="acme-skills:report"),
    ]},
    {"name": "Messages", "group": "conversation", "tokens": 25_200},
    {"name": "Free space", "group": "free", "tokens": 318_800},
    {"name": "Autocompact buffer", "group": "reserved", "tokens": 33_000},
]}


def test_the_setup_parts_name_their_items(claude, record, tmp_path):
    """The fixture copies the shape of Claude Code 2.1.352's `/context` (v16
    facts 1 and 6) with made-up names; the fake `claude` stands in for the
    real one, so this shows the parse, not that `/context` still prints it."""
    claude.set("good", SETUP_ITEMS)
    assert split_for(CLAUDE, record, "personal", None, tmp_path / "cache").as_json() == SETUP_SPLIT


@pytest.mark.parametrize("part, broken", [
    ("MCP tools", ("| Tool | Server | Tokens |", "| Tool | Server | Size |")),
    ("MCP tools", ("| weather | 480 |", "| weather | lots |")),
    ("MCP tools", ("| mcp__weather__forecast | weather | 480 |", "| mcp__weather__forecast | 480 |")),
    ("Memory files", ("| Type | Path | Tokens |", "| Path | Type | Tokens |")),
    ("Memory files", ("| 1.9k |", "| 1.9 thousand |")),
    ("Skills", ("| Skill | Source | Tokens |", "| Skill | Tokens |")),
    ("Skills", ("| ~340 |", "| ~ |")),
])
def test_a_setup_table_that_does_not_read_costs_only_its_own_items(claude, record, tmp_path, part, broken):
    claude.set("good", SETUP_ITEMS.replace(*broken))
    parts = split_for(CLAUDE, record, "personal", None, tmp_path / "cache").as_json()["parts"]
    assert parts == [{k: v for k, v in p.items() if k != "items" or p["name"] != part} for p in SETUP_SPLIT["parts"]]


@pytest.mark.parametrize("config_dir", [None, "default"])
def test_the_personal_account_runs_without_a_config_folder(claude, record, tmp_path, config_dir):
    folder = Path.home() / ".claude" if config_dir else None
    assert split_for(CLAUDE, record, "personal", folder, tmp_path / "cache")
    assert claude.runs[0]["env"] == {"ERU_AUTOMATION": "1"}


def notes_read(vault: Path) -> Record:
    """A note read through Erudition, one through `Read` from inside the
    vault and a file outside it. The split's setup is 6.5k (TABLE), so the
    second answer grows 1000 for 2000 characters: each item counts double."""
    log = Log(cwd=str(vault))
    log.prompt("x" * 400)
    said(log, "a1", 6_600, call("t1", "mcp__n__read_note", path="A.md"), call("t2", "Read", file_path="B.md"),
         call("t3", "Read", file_path="/code/main.py"))
    result(log, "t1", json.dumps({"result": "a" * 400}))
    result(log, "t2", "b" * 400)
    result(log, "t3", "m" * 1154)
    said(log, "a2", 7_600)
    vault.mkdir(exist_ok=True)
    return read(log.data(), vault)


def test_vault_notes_are_the_scaled_note_items_taken_out_of_the_conversation(claude, tmp_path):
    vault = tmp_path / "my-vault"
    record = notes_read(vault)
    split = split_for(CLAUDE, record, "personal", None, tmp_path / "cache", vault=vault)
    assert [p for p in split.parts if p["group"] in ("conversation", "notes")] == [
        {"name": "Messages", "group": "conversation", "tokens": 53_600},
        {"name": "Vault notes", "group": "notes", "tokens": 400}]
    found = sessions.message_items(record, split, vault)
    assert found["notes"] == [{**estimate("Read", "note", 200, path="B.md"), "times": 1},
                              {**estimate("read_note", "note", 200, path="A.md"), "tool": "mcp__n__read_note", "times": 1}]
    assert [(i["kind"], i["name"], i["target"][:13], i["tokens"]) for i in found["items"]] == [
        ("file", "Read", "/code/main.py", 577), ("prompt", "Your prompt", "x" * 13, 100),
        ("reply", "Reply", "read_note, Re", 23)]
    sizes = {p["group"]: p["tokens"] for p in split_for(CLAUDE, record, "personal", None, tmp_path / "other", vault=None).parts}
    assert (sizes["notes"], sizes["conversation"]) == (200, 53_800)


def test_vault_notes_are_never_more_than_the_conversation_holds(claude, tmp_path):
    claude.set("good", TABLE.replace("| Messages | 54k |", "| Messages | 300 |"))
    vault = tmp_path / "my-vault"
    split = split_for(CLAUDE, notes_read(vault), "personal", None, tmp_path / "cache", vault=vault)
    sizes = {p["group"]: p["tokens"] for p in split.parts}
    assert (sizes["notes"], sizes["conversation"]) == (300, 0)


def test_notes_count_from_the_last_compaction(tmp_path):
    log = Log()
    log.tool("mcp__n__read_note", {"path": "A.md"}, "a" * 100)
    log.compaction(5000, 100)
    log.tool("mcp__n__read_note", {"path": "A.md"}, "a" * 50)
    log.tool("mcp__n__str_replace_in_note", {"path": "A.md", "old_string": "a" * 3000, "new_string": "b"}, "Written: A.md")
    assert read(log.data(), tmp_path).note_chars == {"A.md": 3051}


def gone(pid: int) -> bool:
    if os.name == "nt":
        import subprocess

        found = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True, timeout=30)
        return str(pid) not in found.stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


def test_a_hanging_claude_is_killed_with_its_child(claude, record, tmp_path):
    claude.set("hang")
    begun = time.monotonic()
    assert split_for(CLAUDE, record, "personal", None, tmp_path / "cache", timeout=5) is None
    assert time.monotonic() - begun < 20
    pids = [int(p) for p in (claude.folder / "pids").read_text(encoding="utf-8").split()]
    deadline = time.monotonic() + 10
    while not all(gone(p) for p in pids) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert all(gone(p) for p in pids)
    assert record.tokens == 60_000


@pytest.mark.parametrize("mode, table", [
    ("junk", TABLE), ("fail", TABLE), ("error", TABLE),
    ("good", "Context: 60k of 200k"),
    ("good", TABLE.replace("| Category | Tokens | Percentage |", "| Category | Share | Tokens |")),
    ("good", TABLE.replace("| 54k |", "| plenty |")),
    ("good", TABLE.replace("**Tokens:**", "**Used:**")),
    ("good", SETUP_ITEMS.replace("| 25.2k |", "| plenty |")),
])
def test_an_answer_that_is_not_the_table_gives_no_split_and_is_not_asked_again_at_once(
    claude, record, tmp_path, mode, table
):
    claude.set(mode, table)
    assert split_for(CLAUDE, record, "personal", None, tmp_path / "cache") is None
    claude.set("good")
    assert split_for(CLAUDE, record, "personal", None, tmp_path / "cache") is None
    assert len(claude.runs) == 1
    # platform: Windows' monotonic clock ticks every ~15 ms, so this whole test can run inside one tick,
    # and (now + 60) - 60 can round to just above now: put the deadline a second in the past.
    sessions._failed = {key: until - sessions.RETRY_SECONDS - 1 for key, until in sessions._failed.items()}
    split = split_for(CLAUDE, record, "personal", None, tmp_path / "cache")
    assert len(claude.runs) == 2
    assert split is not None


@pytest.mark.parametrize("change", [
    {"session": "../../etc"}, {"session": "--help"}, {"cwd": ""}, {"cwd": "C:\\no\\such\\folder"}, {"cwd": "/a\x00b"},
])
def test_a_session_that_cannot_be_resumed_runs_nothing(claude, record, tmp_path, change):
    for name, value in change.items():
        setattr(record, name, value)
    assert split_for(CLAUDE, record, "personal", None, tmp_path / "cache") is None
    assert claude.runs == []


def test_no_claude_on_this_machine_gives_no_split(claude, record, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert split_for(CLAUDE, record, "personal", None, tmp_path / "cache") is None


def test_a_split_is_kept_until_the_session_moved(claude, record, tmp_path):
    cache = tmp_path / "cache"
    first = split_for(CLAUDE, record, "personal", None, cache)
    record.tokens += 3_999
    assert split_for(CLAUDE, record, "personal", None, cache) == first
    assert len(claude.runs) == 1
    record.tokens += 1
    split_for(CLAUDE, record, "personal", None, cache)
    assert len(claude.runs) == 2
    record.compactions += 1
    split_for(CLAUDE, record, "personal", None, cache)
    assert len(claude.runs) == 3
    for kept in cache.iterdir():
        kept.write_text('{"parts": [3]}', encoding="utf-8")
    assert split_for(CLAUDE, record, "personal", None, cache) == first
    assert len(claude.runs) == 4


def test_a_kept_split_keeps_its_items_and_one_kept_before_items_is_asked_again(claude, record, tmp_path):
    cache = tmp_path / "cache"
    claude.set("good", SETUP_ITEMS)
    first = split_for(CLAUDE, record, "personal", None, cache)
    assert split_for(CLAUDE, record, "personal", None, cache) == first
    assert len(claude.runs) == 1
    kept = next(cache.glob("split-*"))
    v15 = json.loads(kept.read_text(encoding="utf-8"))
    v15["parts"] = [{k: p[k] for k in ("name", "group", "tokens")} for p in v15["parts"]]
    kept.write_text(json.dumps(v15), encoding="utf-8")
    assert split_for(CLAUDE, record, "personal", None, cache) == first
    assert len(claude.runs) == 2


HUGE = "9" * 400
ITEM = '{"name": "x", "tokens": 5, "source": "reported"}'


@pytest.mark.parametrize("text", [
    "[" * 200_000, *(json.dumps({"tokens": 5, "window": 200_000, "parts": [], "at": 60_000, "model": "claude-opus-5-5",
                                 "compactions": 0, name: "<>"}).replace('"<>"', value)
                     for name in ("tokens", "window", "at") for value in (
                         "Infinity", "-Infinity", "NaN", "-5", "true", "1.5", '"5"', "null", HUGE)),
    *('{"tokens": 5, "window": 200000, "at": 60000, "model": "claude-opus-5-5", "compactions": 0, "parts": '
      f'[{{"name": "x", "group": "setup", "tokens": {value}}}]}}' for value in ("Infinity", "NaN", "-5", "true", HUGE)),
    *('{"tokens": 5, "window": 200000, "at": 60000, "model": "claude-opus-5-5", "compactions": 0, "parts": '
      f'[{{"name": "x", "group": "setup", "tokens": 5, "items": {value}}}]}}' for value in (
          "null", "{}", "[3]", *(f"[{ITEM[:-1]}, {more}}}]" for more in (
              '"tokens": Infinity', '"tokens": true', '"source": "certain"', '"kind": 3', '"key": null',
              '"name": []', '"items": [7]', f'"items": {ITEM}')))),
], ids=lambda text: text[-60:])
def test_a_forged_split_is_asked_again(claude, record, tmp_path, text):
    """The cached file lies where every account's shell can write."""
    cache = tmp_path / "cache"
    first = split_for(CLAUDE, record, "personal", None, cache)
    next(cache.glob("split-*")).write_text(text, encoding="utf-8")
    assert split_for(CLAUDE, record, "personal", None, cache) == first
    assert len(claude.runs) == 2


@pytest.mark.parametrize("value", ["Infinity", "NaN", "-5", "true", HUGE, "[" * 200_000])
def test_a_forged_window_or_limit_is_unknown(claude, record, tmp_path, value):
    cache = tmp_path / "cache"
    split_for(CLAUDE, record, "personal", None, cache)
    log = compacted_at(900_000)
    log.save(tmp_path / "work")
    assert recent(CLAUDE, {"acme": tmp_path / "work"}, cache_dir=cache)[0]["limit"] == 900_000
    for kept in cache.iterdir():
        kept.write_text(f'{{"model": "claude-opus-5-5", "at": "9", "window": {value}, "limit": {value}}}', encoding="utf-8")
    row = recent(CLAUDE, {"acme": tmp_path / "work"}, cache_dir=cache)[0]
    assert (row["window"], row["limit"], row["share"]) in [(None, None, None), (None, 900_000, row["share"])]


def test_a_forged_size_in_one_transcript_costs_no_one_the_list(tmp_path):
    cache = tmp_path / "cache"
    log = compacted_at(900_000)
    log.answer(1000)
    log.raw(log.lines[-1].replace('"cache_read_input_tokens": 990', f'"cache_read_input_tokens": {HUGE}'))
    log.save(tmp_path / "work")
    person().save(tmp_path / "home", session_id(1))
    assert len(recent(CLAUDE, {"acme": tmp_path / "work", "personal": tmp_path / "home"}, cache_dir=cache)) == 2


@pytest.mark.parametrize("tool, given, answer, created", [
    ("write_note", {"content": "x"}, "Written: A.md", True),
    ("write_note", {"content": "x", "overwrite": False}, "Written: A.md", True),
    ("write_note", {"content": "x", "overwrite": True}, "Written: A.md", False),
    ("write_note", {"content": "x", "overwrite": True}, WRITTEN.format(*["A.md"] * 3), False),
    ("save_memory", {"content": "x"}, "Written: A.md; indexed in Memory/MEMORY.md", True),
    ("save_memory", {"content": "x", "overwrite": True}, "Written: A.md; indexed in Memory/MEMORY.md", False),
    ("append_to_note", {"content": "x"}, "Written: A.md", True),
    ("append_to_note", {"content": "x"}, WRITTEN.format(*["A.md"] * 3), False),
    ("append_to_note", {"content": ""}, "Written: A.md", False),
    ("str_replace_in_note", {"old_string": "x", "new_string": "x"}, "Written: A.md", False),
])
def test_a_note_is_created_only_when_the_call_says_so(tmp_path, tool, given, answer, created):
    """The server answers `Written: A.md` for a new note and for one that
    already held the same text."""
    log = Log()
    log.tool(f"mcp__my-notes__{tool}", {"path": "A.md", **given}, answer)
    assert [e["created"] for e in read(log.data(), tmp_path).events if e["kind"] == "changed"] == [created]


def test_a_file_tools_error_counts_without_its_flag(tmp_path):
    log = Log()
    log.tool("Read", {"file_path": "/v/A.md"}, "<tool_use_error>File does not exist.</tool_use_error>")
    log.tool("Write", {"file_path": "/v/A.md", "content": "x"}, "<tool_use_error>File has not been read yet.")
    log.tool("Edit", {"file_path": "/v/A.md", "old_string": "a", "new_string": "b"}, "<tool_use_error>No match.")
    assert [e["kind"] for e in read(log.data(), tmp_path).events] == ["started"]


def test_a_model_seen_once_gives_the_next_session_its_window(claude, record, tmp_path):
    cache = tmp_path / "cache"
    assert known_window(CLAUDE, record.model, cache) is None
    split_for(CLAUDE, record, "personal", None, cache)
    assert known_window(CLAUDE, record.model, cache) == 200_000
    assert known_window(CLAUDE, "claude-never-seen", cache) is None


def test_callers_at_the_same_moment_share_one_run(claude, record, tmp_path):
    claude.set("slow")
    got: list[Split | None] = []
    callers = [threading.Thread(target=lambda: got.append(split_for(CLAUDE, record, "personal", None, tmp_path / "c")))
               for _ in range(4)]
    for caller in callers:
        caller.start()
    for caller in callers:
        caller.join(60)
    assert len(got) == 4 and got[0] is not None and all(split == got[0] for split in got)
    assert len(claude.runs) == 1


def session_id(n: int) -> str:
    return f"00000000-0000-4000-8000-{n:012}"


def person(text: str = "Fix it", tokens: int = 5000, promptSource: str | None = "sdk", **kw) -> Log:
    log = Log(**kw)
    log.prompt(text, promptSource=promptSource)
    log.answer(tokens)
    return log


def test_recent_lists_what_people_started_newest_first(tmp_path):
    work, home = tmp_path / "work", tmp_path / "home"
    hook = Log()
    hook.prompt("remember", isMeta=True)
    hook.prompt("summary", isCompactSummary=True)
    hook.prompt("done", promptSource="system", origin={"kind": "task-notification"})
    hook.prompt("<system-reminder>x</system-reminder>")
    hook.answer(10)
    titled = person()
    titled.raw(json.dumps({"type": "custom-title", "customTitle": "Login"}))
    titled.raw(json.dumps({"type": "ai-title", "aiTitle": "Other"}))
    nested = person("Summarise this", promptSource=None)
    logs = [
        (work, titled), (home, person("Plan\n the trip", tokens=700)), (work, hook),
        (work, person(entrypoint="sdk-cli")), (work, person(cwd="/tmp/erudition-summarise")), (work, person("Last")), (work, nested),
    ]
    for n, (folder, log) in enumerate(logs):
        log.lines = [line.replace("2026-12-17", f"2026-12-{10 + n}") for line in log.lines]
        path = log.save(folder, session_id(n))
        os.utime(path, (1_800_000_000 + n, 1_800_000_000 + n))
    rows = recent(CLAUDE, {"work": work, "personal": home, "gone": tmp_path / "none"})
    assert [(r["account"], r["title"], r["tokens"]) for r in rows] == [
        ("work", "Last", 5000), ("personal", "Plan the trip", 700), ("work", "Login", 5000)]
    assert rows[2] == {
        "account": "work", "session": session_id(0), "title": "Login", "cwd": "/code/widget", "model": "claude-opus-5-5",
        "tokens": 5000, "window": None, "limit": None, "share": None, "updated": "2026-12-10T10:01:00.000Z",
        "transcript": str(work / "projects" / "-code-widget" / f"{session_id(0)}.jsonl")}
    assert len(recent(CLAUDE, {"work": work, "personal": home}, limit=2)) == 2


@pytest.mark.parametrize("title_at", ["start", "end"])
def test_recent_finds_what_lies_outside_a_long_files_last_part(tmp_path, monkeypatch, title_at):
    monkeypatch.setattr(sessions.ClaudeCode, "TAIL_BYTES", 3000)
    log = Log()
    title = json.dumps({"type": "custom-title", "customTitle": "Login"})
    log.prompt("Fix it")
    if title_at == "start":
        log.raw(title)
    for turn in range(100):
        log.answer(1000 + turn)
    if title_at == "end":
        log.raw(title)
    log.save(tmp_path)
    (row,) = recent(CLAUDE, {"work": tmp_path})
    assert (row["title"], row["tokens"], row["cwd"], row["model"]) == ("Login", 1099, "/code/widget", "claude-opus-5-5")


def test_recent_shows_a_windows_last_known_size(claude, record, tmp_path):
    person().save(tmp_path)
    split_for(CLAUDE, record, "personal", None, tmp_path / "cache")
    (row,) = recent(CLAUDE, {"work": tmp_path}, cache_dir=tmp_path / "cache")
    assert row["window"] == 200_000


def compacted_at(tokens: int, model: str = "claude-opus-5-5", trigger: str = "auto", day: int = 17) -> Log:
    log = person()
    log.answer(tokens, model=model)
    log.compaction(tokens, 400, trigger=trigger)
    log.answer(6000, model=model)
    log.lines = [line.replace("2026-12-17", f"2026-12-{day}") for line in log.lines]
    return log


def test_a_context_is_full_where_the_accounts_last_automatic_compaction_started(tmp_path):
    cache, opus = tmp_path / "cache", "claude-opus-5-5"
    newest = read(compacted_at(368_000).data(), tmp_path)
    assert newest.auto_compaction == AutoCompaction(at(3), opus, 368_000)
    assert compacts_at(CLAUDE, newest, "work", cache) == 368_000
    older = read(compacted_at(150_000, day=16).data(), tmp_path)
    by_hand = read(compacted_at(90_000, trigger="manual", day=18).data(), tmp_path)
    fresh = read(person().data(), tmp_path)
    for other in (older, by_hand, fresh):
        assert compacts_at(CLAUDE, other, "work", cache) == 368_000
    assert compacts_at(CLAUDE, fresh, "personal", cache) is None
    assert compacts_at(CLAUDE, read(person(text="x").data().replace(b"opus", b"tiny"), tmp_path), "work", cache) is None


def test_without_a_compaction_it_is_the_window_less_what_is_kept_free(claude, record, tmp_path):
    cache = tmp_path / "cache"
    split_for(CLAUDE, record, "personal", None, cache)
    assert compacts_at(CLAUDE, record, "work", cache) == 167_000


def test_recent_says_how_full_each_session_is(tmp_path):
    compacted_at(8000).save(tmp_path)
    (row,) = recent(CLAUDE, {"work": tmp_path}, cache_dir=tmp_path / "cache")
    assert (row["tokens"], row["limit"], row["share"]) == (6000, 8000, 0.75)


class ToyReader:
    def __init__(self, path: Path):
        self.path = path

    def read(self) -> Record:
        notes = self.path.read_text(encoding="utf-8").split()
        return Record(self.path.stem, title="Toy", model="toy-1", updated="2026-12-17T10:00:00Z", tokens=40,
                      events=[{"kind": "read", "at": "", "path": note} for note in notes], note_chars={"A.md": 40})


class Toy:
    """A second agent program, as a new provider would be written."""

    name = "toy"
    asked = 0

    def transcripts(self, config_dir):
        return sorted(config_dir.glob("*.toy"))

    def open(self, transcript):
        return ToyReader(transcript)

    def glance(self, transcript):
        return ToyReader(transcript).read()

    def split(self, record, config_dir, timeout):
        self.asked += 1
        return Split(40, 100, [{"name": "Talk", "group": "conversation", "tokens": 40}])


def test_another_provider_works_through_the_same_functions(tmp_path, monkeypatch):
    monkeypatch.setitem(PROVIDERS, "toy", Toy())
    (tmp_path / "s1.toy").write_text("A.md ../B.md", encoding="utf-8")
    toy = PROVIDERS["toy"]
    record = toy.open(toy.transcripts(tmp_path)[0]).read()
    assert story(record, tmp_path) == [{"kind": "read", "at": "", "path": "A.md"}]
    split = split_for(toy, record, "personal", None, tmp_path / "cache")
    assert split_for(toy, record, "personal", None, tmp_path / "cache") == split
    assert split.as_json()["parts"] == [{"name": "Talk", "group": "conversation", "tokens": 30},
                                        {"name": "Vault notes", "group": "notes", "tokens": 10}]
    assert toy.asked == 1
    assert sessions.steps_for(toy, record) is None
    (row,) = recent(toy, {"me": tmp_path}, cache_dir=tmp_path / "cache")
    assert (row["account"], row["session"], row["window"]) == ("me", "s1", 100)


def test_updated_is_a_time_the_page_can_read(tmp_path):
    assert dt.datetime.fromisoformat(read(person().data(), tmp_path).updated).tzinfo is not None


# v16 ticket 03: what fills Messages. The transcripts copy the record shapes
# of Claude Code 2.1.352 (v16 facts 2 and 7) with made-up text; the sizes are
# picked so each step's estimate scales by a whole factor, and the expected
# numbers are counted by hand: an item's estimate is its characters / 4, a
# tool call's characters are its name's and its input's values'.

SETUP = Split(30_000, 200_000, [{"name": "System prompt", "group": "setup", "tokens": 8_000},
                                {"name": "Messages", "group": "conversation", "tokens": 22_000}])


def png(width: int, height: int) -> str:
    head = b"\x89PNG\r\n\x1a\n" + (13).to_bytes(4, "big") + b"IHDR"
    return base64.b64encode(head + width.to_bytes(4, "big") + height.to_bytes(4, "big") + b"\x08\x02\x00\x00\x00").decode()


def said(log: Log, mid: str, tokens: int, *blocks: dict, **fields) -> None:
    """One record of the answer `mid`; Claude Code writes one a block."""
    usage = {"input_tokens": 1, "cache_creation_input_tokens": 0, "cache_read_input_tokens": tokens - 1}
    log.add("assistant", message={"id": mid, "model": "claude-opus-5-5", "content": list(blocks), "usage": usage},
            **fields)


def call(call_id: str, name: str, **given) -> dict:
    return {"type": "tool_use", "id": call_id, "name": name, "input": given}


def result(log: Log, call_id: str, content, error: bool = False, **fields) -> None:
    block = {"type": "tool_result", "tool_use_id": call_id, "content": content, **({"is_error": True} if error else {})}
    log.add("user", message={"role": "user", "content": [block]}, **fields)


def attached(log: Log, **attachment) -> None:
    log.add("attachment", attachment=attachment)


def kinds() -> tuple[Log, int]:
    """One record of each kind, parallel calls, a sidechain, a compaction;
    and where the compaction starts."""
    log = Log()
    attached(log, type="hook_success", hookName="SessionStart:startup", stdout="h" * 5000)
    attached(log, type="hook_additional_context", hookName="SessionStart", content=["h" * 400])
    log.prompt("Plan the widget.")
    said(log, "a1", 8_312, {"type": "thinking", "thinking": "x" * 1000})
    said(log, "a1", 8_312, {"type": "text", "text": "Reading."})
    said(log, "a1", 8_312, call("t1", "Read", file_path="/code/a.py"))
    said(log, "a1", 8_312, call("t2", "Bash", command="git status", description="Status"))
    result(log, "t1", "x" * 200)
    result(log, "t2", "y" * 58)
    said(log, "a2", 8_462, call("t3", "mcp__n__read_note", path="A.md"))
    said(log, "a2", 8_462, call("t4", "Skill", skill="tidy"))
    result(log, "t3", json.dumps({"result": "a" * 98}))
    result(log, "t4", "Launching skill: tidy", toolUseResult={"success": True, "commandName": "tidy"})
    log.prompt("Base directory for this skill: " + "b" * 76, isMeta=True)
    said(log, "a3", 8_590, {"type": "text", "text": "Delegating."},
         call("t5", "Agent", description="Survey", prompt="Look around."), call("t6", "Read", file_path="/code/b.py"),
         call("t7", "mcp__browser__screenshot"))
    log.prompt("s" * 9000, isSidechain=True)
    said(log, "side", 900_000, {"type": "text", "text": "z" * 9000}, isSidechain=True)
    result(log, "t5", "s" * 128, toolUseResult={"agentId": "x1", "agentType": "Explore"})
    result(log, "t6", "<tool_use_error>File does not exist.</tool_use_error>", error=True)
    result(log, "t7", [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": png(750, 400)}}])
    attached(log, type="queued_command", prompt="Also the docs", commandMode="prompt")
    attached(log, type="deferred_tools_record", entries=["q" * 900])
    attached(log, type="date", date="2026-12-17")
    said(log, "a4", 9_528, {"type": "text", "text": "Done."})
    said(log, "a5", 9_428, {"type": "text", "text": "OK."}, timestamp="2026-12-17T09:00:00.000Z")
    start = len(log.lines)
    log.compaction(9_428, 3_000)
    log.prompt("S" * 400, isCompactSummary=True)
    attached(log, type="hook_success", hookName="SessionStart:compact", stdout="h" * 5000)
    attached(log, type="hook_additional_context", hookName="SessionStart", content=["h" * 200])
    attached(log, type="instructions", files=[{"path": "/x/CLAUDE.md", "type": "User", "content": "c" * 100}])
    log.prompt("<command-message>tidy</command-message>\n<command-name>/tidy</command-name>")
    log.prompt("t" * 126, isMeta=True)
    said(log, "b1", 8_458, {"type": "text", "text": "OK."})
    said(log, "b2", 8_460, {"type": "text", "text": "Fine."})
    return log, start


def estimate(name: str, kind: str, tokens: int, path: str | None = None, text: str | None = None) -> dict:
    """An item: `name` a fixed label, what may carry content in `target`."""
    item = {"name": name, "kind": kind, "tokens": tokens, "source": "estimate"}
    if path is not None:
        item.update(target=path, target_kind="path")
    if text is not None:
        item.update(target=text, target_kind="text")
    return item


def step(minute: int, tokens: int, growth: int, *items: dict, unscaled: bool = False) -> dict:
    return {"at": at(minute), "tokens": tokens, "growth": growth, "unscaled": unscaled, "items": list(items)}


BEFORE_COMPACTION = [
    step(3, 8_312, 312, estimate("SessionStart", "hook", 300),
         estimate("Your prompt", "prompt", 12, text="Plan the widget.")),
    step(9, 8_462, 150, estimate("Reply", "reply", 21, text="Reading."),
         estimate("Read", "file", 100, path="/code/a.py"), estimate("Bash", "tool", 29, text="git")),
    step(14, 8_590, 128, estimate("Reply", "reply", 15, text="read_note, Skill"),
         {**estimate("read_note", "note", 49, path="A.md"), "tool": "mcp__n__read_note"}, estimate("Skill", "tool", 64, text="tidy")),
    step(23, 9_528, 938, estimate("Reply", "reply", 36, text="Delegating."),
         estimate("Agent", "subagent", 64, text="Survey"), estimate("Read", "tool", 27, path="/code/b.py"),
         estimate("Image", "image", 800, text="screenshot"), estimate("Your prompt", "prompt", 6, text="Also the docs"),
         estimate("Date", "setup_text", 5)),
    {"at": "2026-12-17T09:00:00.000Z", "tokens": 9_428, "growth": -100, "unscaled": True,
     "items": [estimate("Reply", "reply", 1, text="Done.")]},
]


def test_steps_name_what_came_in_before_each_answer(tmp_path):
    log, start = kinds()
    log.lines = log.lines[:start]
    assert CLAUDE.steps(read(log.data(), tmp_path), SETUP) == BEFORE_COMPACTION


def test_a_compaction_starts_the_steps_again_from_the_setup(tmp_path):
    log, _ = kinds()
    record = read(log.data(), tmp_path)
    assert CLAUDE.steps(record, SETUP) == [
        step(32, 8_458, 458, estimate("Compaction summary", "summary", 200), estimate("SessionStart", "hook", 100),
             estimate("CLAUDE.md", "memory_text", 58), estimate("Your prompt", "prompt", 100, text="/tidy")),
        step(33, 8_460, 2, estimate("Reply", "reply", 2, text="OK.")),
    ]
    assert CLAUDE.steps(record) == [
        step(32, 8_458, 5_458, estimate("Compaction summary", "summary", 100), estimate("SessionStart", "hook", 50),
             estimate("CLAUDE.md", "memory_text", 29), estimate("Your prompt", "prompt", 50, text="/tidy"), unscaled=True),
        step(33, 8_460, 2, estimate("Reply", "reply", 2, text="OK.")),
    ]
    assert sessions.steps_for(CLAUDE, record, SETUP) == CLAUDE.steps(record, SETUP)


KINDS = kinds()[0].data()


@settings(max_examples=40, deadline=None)
@given(cuts=st.lists(st.integers(0, len(KINDS)), max_size=12))
def test_steps_read_in_pieces_are_the_steps_read_in_one_go(tmp_path_factory, cuts):
    tmp = tmp_path_factory.mktemp("steps")
    whole = read(KINDS, tmp)
    path = tmp / "pieces" / f"{SESSION}.jsonl"
    path.parent.mkdir()
    path.write_bytes(b"")
    reader = CLAUDE.open(path)
    edges = [0, *sorted(cuts), len(KINDS)]
    for begin, end in zip(edges, edges[1:], strict=False):
        with path.open("ab") as f:
            f.write(KINDS[begin:end])
        reader.read()
    assert reader.read() == whole
    assert CLAUDE.steps(reader.read(), SETUP) == CLAUDE.steps(whole, SETUP)


def test_message_items_sum_each_item_over_the_scaled_steps_and_name_repeats(tmp_path):
    log = Log()
    log.prompt("p" * 40)
    for n, tokens in enumerate((8_010, 8_210, 8_410)):
        said(log, f"r{n}", tokens, call(f"t{n}", "Read", file_path="/code/a.py"))
        result(log, f"t{n}", "x" * 386)
    said(log, "r3", 8_610, {"type": "text", "text": "y" * 40})
    said(log, "r4", 8_600)
    once = {**estimate("Your prompt", "prompt", 10, text="p" * 40), "times": 1}
    file_read = {**estimate("Read", "file", 579, path="/code/a.py"), "times": 3}
    assert sessions.message_items(read(log.data(), tmp_path), SETUP) == {
        "items": [file_read, {**estimate("Reply", "reply", 21, text="Read"), "times": 3}, once],
        "notes": [],
        "repeats": [file_read],
        "unplaced": 10,
    }


def test_a_server_tools_result_carries_its_full_name_so_two_servers_search_apart(tmp_path):
    """Two servers each with a `search`: the page counts each server's calls
    from `tool`, so they are two rows, not one under a shared name."""
    log = Log()
    log.prompt("p" * 40)
    for n, (tool, tokens) in enumerate((("mcp__shop__search", 8_010), ("mcp__docs__search", 8_210), ("mcp__shop__search", 8_410))):
        said(log, f"r{n}", tokens, call(f"t{n}", tool, query="x"))
        result(log, f"t{n}", "x" * 386)
    said(log, "r3", 8_610, {"type": "text", "text": "y" * 40})
    found = sessions.message_items(read(log.data(), tmp_path), SETUP)
    searches = {item["tool"]: item["times"] for item in found["items"] if item["name"] == "search"}
    assert searches == {"mcp__shop__search": 2, "mcp__docs__search": 1}
    assert all("tool" not in item for item in found["items"] if item["name"] != "search")


def test_never_used_names_what_no_call_touched_from_the_tenth_prompt_after_the_compaction(claude, record, tmp_path):
    claude.set("good", SETUP_ITEMS)
    split = split_for(CLAUDE, record, "personal", None, tmp_path / "cache")
    log = Log()
    for n in range(12):
        log.prompt(f"Go {n}")
    said(log, "a1", 50_000, call("t1", "mcp__weather__forecast"), call("t2", "Skill", skill="report"))
    said(log, "s1", 900_000, call("t9", "mcp__my-notes__search", query="x"), isSidechain=True)
    log.compaction(50_000, 3_000)
    log.prompt("<command-message>tidy</command-message>\n<command-name>/tidy</command-name>")
    log.prompt("Ran tidy", isMeta=True)
    said(log, "b1", 30_000, call("t3", "mcp__my__tracker__list_tasks"))
    log.prompt("a hook's text", promptSource="system", origin={"kind": "task-notification"})
    for n in range(8):
        log.prompt(f"Go on {n}")
    assert sessions.never_used(read(log.data(), tmp_path), split) == []
    attached(log, type="queued_command", prompt="And one more", commandMode="prompt")
    assert sessions.never_used(read(log.data(), tmp_path), split) == [
        reported("plan-trip", 120, kind="skill", key="plan-trip"),
    ]
    assert read(log.data(), tmp_path).tokens == 30_000
    assert sessions.never_used(read(log.data(), tmp_path), None) == []


def big_transcript(path: Path, size: int) -> None:
    """Turns as a working session writes them, ~6 kB each, until `size`:
    a prompt now and then, an answer in two records, a tool's result."""
    log = Log()
    turn = 0
    written = 0
    with path.open("w", encoding="utf-8") as out:
        while written < size:
            log.lines = []
            if turn % 20 == 0:
                log.prompt(f"Next part {turn}: " + "words " * 50)
            mid = f"msg_{turn}"
            said(log, mid, 20_000 + turn, {"type": "thinking", "thinking": "t" * 800})
            said(log, mid, 20_000 + turn, {"type": "text", "text": "Looking at it. " * 10},
                 call(f"t{turn}", "Read", file_path=f"/code/widget/f{turn % 50}.py"))
            result(log, f"t{turn}", "    line of code\n" * 250, toolUseResult={"type": "text"})
            attached(log, type="hook_success", hookName="PostToolUse", stdout="")
            text = "".join(line + "\n" for line in log.lines)
            out.write(text)
            written += len(text)
            turn += 1


FIRST_READ = """\
import sys, time
from pathlib import Path
from erudition import commands, sessions
begun = time.process_time()
sessions.PROVIDERS["claude"].open(Path(sys.argv[1])).read()
print(time.process_time() - begun)
"""


def test_a_50_mb_transcript_reads_in_a_few_times_what_its_json_takes_and_again_at_once(tmp_path):
    """And a reader that is asked again says the same, of 2 MB here. The time is the next test's."""
    path = tmp_path / f"{SESSION}.jsonl"
    big_transcript(path, 2_000_000)
    reader = CLAUDE.open(path)
    first = reader.read()
    assert len(first.steps) > 280 and reader.read() == first == CLAUDE.open(path).read()


@pytest.mark.speed
def test_a_long_transcript_reads_in_a_few_times_what_its_json_takes_and_again_at_once(tmp_path, within):
    """Against plain parsing of the same lines, since seconds are the
    machine's: the same code took from 0.7 to 3.2 on CI's. There the read
    took from 2.0 to 3.6 times as long (28 runs, 2026-12-23). Each read is
    held against the parsing right before it: a runner can be twice as slow
    a second later. A hook reads in a process of its own, so the first read of
    a new one has a limit too."""
    path = tmp_path / f"{SESSION}.jsonl"
    big_transcript(path, 50_000_000)

    def parse() -> None:
        with path.open("rb") as lines:
            for line in lines:
                json.loads(line)

    def seconds(work: Callable[[], object]) -> float:
        begun = time.process_time()
        work()
        return time.process_time() - begun

    parsed, first, second = [], [], []
    for _ in range(3):
        reader = CLAUDE.open(path)
        parsed.append(seconds(parse))
        first.append(seconds(reader.read))
        second.append(seconds(reader.read))
    record = reader.read()
    assert len(record.steps) > 7_000 and record == CLAUDE.open(path).read()
    alone = subprocess.run([sys.executable, "-c", FIRST_READ, str(path)], capture_output=True, text=True, timeout=120, check=True)
    read, json_alone = min(zip(first, parsed, strict=True), key=lambda both: both[0] / both[1])
    within(float(alone.stdout), 10 * min(parsed), "the first read of a new process")
    within(read, 5 * json_alone, "a read")
    within(min(second), min(first) / 40, "a read again")


def test_text_not_by_a_person_is_named_by_where_it_came_from(tmp_path):
    log = Log()
    log.prompt("<task-notification>\n<task-id>a1</task-id>\n</task-notification>", promptSource="system",
               origin={"kind": "task-notification"})
    log.prompt("<system-reminder>\nx\n</system-reminder>", promptSource=None)
    said(log, "a1", 8_100, call("t1", "Bash", command="cd /code/widget && git status"),
         call("t2", "Bash", command="  pytest -q"))
    result(log, "t1", "On branch main")
    result(log, "t2", "1 passed")
    said(log, "a2", 8_200)
    record = read(log.data(), tmp_path)
    assert [[(i["kind"], i["name"], i.get("target")) for i in s["items"]] for s in CLAUDE.steps(record, SETUP)] == [
        [("other", "task-notification", "<task-notification> <task-id>a1</task-id> </task-notificati…"),
         ("other", "Text", "<system-reminder> x </system-reminder>")],
        [("reply", "Reply", "Bash"), ("tool", "Bash", "git"), ("tool", "Bash", "pytest")],
    ]
    assert record.prompts == 0


@pytest.mark.parametrize("command, program", [
    ("TOKEN=abc curl -H 'Authorization: abc' https://example.com/abc", "curl"),
    ("S=/x/y python3 /x/y/run.py --key abc", "python3"),
    ("cd /x && A=1 B=2 env C=abc sudo -u abc timeout 30 nice -n 5 exec command /usr/local/bin/rg abc /x", "rg"),
    ("C:\\tools\\abc\\node.exe abc.js", "node.exe"),
])
def test_a_shell_command_is_named_by_its_program_and_nothing_after_it(tmp_path, command, program):
    log = Log()
    said(log, "a1", 8_100, call("t1", "Bash", command=command))
    result(log, "t1", "done")
    said(log, "a2", 8_200)
    (tool,) = [i for s in CLAUDE.steps(read(log.data(), tmp_path), SETUP) for i in s["items"] if i["kind"] == "tool"]
    assert (tool["name"], tool["target"], tool["target_kind"]) == ("Bash", program, "text")


def test_paths_are_targets_named_in_the_vault_by_their_vault_path(tmp_path):
    """A failed read and a file tool's edit of a vault note carry its path
    as a target, so a view can leave it out."""
    vault, main = tmp_path / "my-vault", f"{ON_THIS_DISK}/main.py"
    log = Log(cwd=ON_THIS_DISK)
    said(log, "a1", 8_100, call("t1", "Read", file_path=str(vault / "Private/Diary.md")),
         call("t2", "Edit", file_path=str(vault / "Private/Diary.md"), old_string="a", new_string="b"),
         call("t3", "Write", file_path=main, content="x"))
    result(log, "t1", "<tool_use_error>File does not exist.</tool_use_error>", error=True)
    result(log, "t2", "The file has been updated.")
    result(log, "t3", "File created.")
    said(log, "a2", 8_200)
    found = sessions.message_items(read(log.data(), tmp_path), SETUP, vault)
    assert sorted((i["name"], i["target"], i["target_kind"]) for i in found["items"] if i["kind"] == "tool") == [
        ("Edit", "Private/Diary.md", "path"), ("Read", "Private/Diary.md", "path"), ("Write", main, "path")]


class StepsToy(Toy):
    """A provider whose steps hold a note the record itself doesn't."""

    def steps(self, record, split=None):
        note = {"name": "read_note", "kind": "note", "tokens": 7, "source": "estimate", "target": "A.md",
                "target_kind": "path"}
        return [{"at": "", "tokens": 40, "growth": 7, "unscaled": False, "items": [note]}]


def test_the_notes_come_from_the_providers_own_steps(tmp_path, monkeypatch):
    monkeypatch.setitem(PROVIDERS, "toy", StepsToy())
    (tmp_path / "s1.toy").write_text("A.md", encoding="utf-8")
    toy = PROVIDERS["toy"]
    record = toy.open(toy.transcripts(tmp_path)[0]).read()
    assert split_for(toy, record, "personal", None, tmp_path / "cache").as_json()["parts"] == [
        {"name": "Talk", "group": "conversation", "tokens": 33}, {"name": "Vault notes", "group": "notes", "tokens": 7}]


@pytest.mark.parametrize(("rows", "used", "unused"), [
    (["pdf"], ["anthropic-skills:pdf"], []),
    (["anthropic-skills:deep-research"], ["deep-research"], []),
    (["pdf", "anthropic-skills:pdf"], ["anthropic-skills:pdf"], ["pdf"]),
    (["pdf", "anthropic-skills:pdf"], ["pdf"], ["anthropic-skills:pdf"]),
    (["pdf"], ["notpdf", "acme:pdfs"], ["pdf"]),
])
def test_a_skill_listed_bare_or_prefixed_counts_as_used_under_the_other_spelling(tmp_path, rows, used, unused):
    """`/context` lists some claude.ai sync skills bare (`pdf`) while the
    Skill tool runs them prefixed (`anthropic-skills:pdf`); two rows that
    differ only by the prefix stay two skills."""
    log = Log()
    for n in range(sessions.NEVER_USED_FROM):
        log.prompt(f"Go {n}")
    said(log, "a1", 50_000, *(call(f"t{n}", "Skill", skill=name) for n, name in enumerate(used)))
    split = sessions.Split(60_000, 400_000, [{"name": "Skills", "group": "setup", "tokens": 100, "items": [
        reported(name, 10, kind="claude.ai sync", key=name) for name in rows]}])
    assert [item["name"] for item in sessions.never_used(read(log.data(), tmp_path), split)] == unused



def test_a_record_read_before_keeps_which_subagents_were_at_work(tmp_path):
    """The reader reads on in the same log; what it gave out is as it was."""
    log = Log()
    log.answer(1_000, {"type": "tool_use", "id": "toolu_a", "name": "Agent", "input": {"description": "Survey"}})
    reader = sessions.PROVIDERS["claude"].open(log.save(tmp_path))
    before = reader.read()
    log.add("user", message={"content": [{"type": "tool_result", "tool_use_id": "toolu_a", "content": "Done"}]})
    log.answer(2_000, {"type": "tool_use", "id": "toolu_b", "name": "Agent", "input": {"description": "Look on"}})
    log.save(tmp_path)
    after = reader.read()
    assert [[(one.says, one.is_open) for one in record.subagents.values()] for record in (before, after)] == [
        [("Survey", True)], [("Survey", False), ("Look on", True)]]


REPORT = "<task-notification>\n<task-id>a7</task-id>\n<status>completed</status>\n</task-notification>"


@pytest.mark.parametrize("name", ["Agent", "Task"])
@pytest.mark.parametrize("then, is_open", [
    ((), True),
    ((lambda log: log.prompt("And the rest?"),), True),
    ((lambda log: ends(log, "a7", "toolu_a"),), False),
    ((lambda log: log.prompt("And the rest?"), lambda log: ends(log, "a7", "toolu_a", as_attachment=True)), False),
    ((lambda log: ends(log, "a7", "toolu_a", "failed"),), False),
    ((lambda log: ends(log, "a7", status="stopped"),), False),
    ((lambda log: ends(log, "another", "toolu_other"),), True),
    ((lambda log: log.prompt(f"Why did it say this?\n{REPORT}"),), True),
    ((lambda log: log.prompt(REPORT),), True),
    ((lambda log: log.tool("Read", {"file_path": "/code/report.txt"}, REPORT),), True),
    ((lambda log: messaged(log, "a7", resumed=False),), True),
    ((lambda log: messaged(log, "a7", resumed=False), lambda log: ends(log, "a7", "toolu_a")), False),
    ((lambda log: ends(log, "a7", "toolu_a"), lambda log: messaged(log, "a7", resumed=True)), True),
    ((lambda log: ends(log, "a7", "toolu_a"), lambda log: messaged(log, "a7", resumed=True), lambda log: ends(log, "a7", "toolu_message")), False),
], ids=["launched", "goes on", "reported", "reported between two answers", "failed", "stopped", "another's report", "a person quotes it", "a person pastes it", "a file holds it", "a message waits", "and it ends", "resumed", "ends again"])
def test_a_subagent_in_the_background_ends_with_its_report(tmp_path, name, then, is_open):
    """Its result only says that it was launched, and stays in the turn."""
    log = Log()
    launched(log, "toolu_a", "a7", tool=name)
    for step in then:
        step(log)
    one = read(log.data(), tmp_path).subagents["toolu_a"]
    assert (one.name, one.is_open, one.turn, one.is_compacted) == (name, is_open, None, False)


def test_a_subagent_the_session_waits_for_ends_with_its_result(tmp_path):
    """A message can resume it all the same; it then ends with a report."""
    log = Log()
    log.prompt("Look.")
    log.answer(1_000, {"type": "tool_use", "id": "toolu_a", "name": "Agent", "input": {"description": "Survey"}})
    seen = [read(log.data(), tmp_path).subagents["toolu_a"]]
    log.lines.pop()
    launched(log, "toolu_a", "a7", in_the_background=False)
    for step in (lambda: None, lambda: messaged(log, "a7", resumed=True), lambda: ends(log, "a7", "toolu_message")):
        step()
        seen.append(read(log.data(), tmp_path).subagents["toolu_a"])
    assert [(one.is_open, one.turn) for one in seen] == [(True, 1), (False, None), (True, None), (False, None)]
    assert seen[0].at == seen[1].at < seen[2].at == seen[3].at, "since the call, then since the message"


def test_a_subagent_that_outlasts_a_compaction_is_compacted_once_it_ends(tmp_path):
    """Its launch went with the summary: until its end it stands in the first
    turn of what is left, one resumed later in the turn that resumed it."""
    log = Log()
    launched(log, "toolu_a", "a7")
    log.compaction(100_000, 5_000)
    log.prompt("One.")
    seen = [read(log.data(), tmp_path).subagents["toolu_a"]]
    for step in (lambda: ends(log, "a7", "toolu_a"), lambda: messaged(log, "a7", resumed=True), lambda: ends(log, "a7", "toolu_message")):
        step()
        seen.append(read(log.data(), tmp_path).subagents["toolu_a"])
    assert [(one.is_open, one.turn, one.is_compacted) for one in seen] == [(True, 0, False), (False, None, True), (True, 2, False), (False, None, True)]
