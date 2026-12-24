"""A session's subagents: each one's own window and what it read
(erudition/subagents.py, v21 ticket 14).

The files are made up in the shapes real ones have (counted 2026-12-24, 435
files of Claude Code): `<session>/subagents/agent-<id>.jsonl`, every record
with `isSidechain`, and `agent-<id>.meta.json` beside it. So nothing here
shows that Claude Code still writes them."""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
from pathlib import Path

import pytest
from test_changes import opened
from test_digest import OTHER_SID, WIDGET_SID, world  # noqa: F401 - `world` is a fixture
from test_sessions import SESSION, Log

from erudition import subagents
from erudition.digest import run_digest
from erudition.sessions import SubagentCall
from erudition.subagents import Subagent
from ui_world import link

HOUR = 3_600


def sub(cwd: str = "/code/widget") -> Log:
    """The transcript of a subagent, one minute a record from 10:00."""
    log = Log(cwd=cwd)
    log.base = {**log.base, "isSidechain": True, "agentId": "a"}
    log.prompt("Look into it.")
    return log


def put(transcript: Path, name: str, log: Log | bytes, call: str | None = None, hours_ago: float = 1, **meta) -> Path:
    """The files of the subagent `name`, last written `hours_ago`. `call` is
    the one its meta file names; without it and `meta` there is no such file."""
    folder = transcript.with_suffix("") / "subagents"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"agent-{name}.jsonl"
    path.write_bytes(log if isinstance(log, bytes) else log.data())
    if call or meta:
        said = {"agentType": "general-purpose", "description": f"Do {name}", "spawnDepth": 1, "finished": True, **({"toolUseId": call} if call else {}), **meta}
        path.with_suffix(".meta.json").write_text(json.dumps(said), encoding="utf-8")
    at = path.stat().st_mtime - hours_ago * HOUR
    for file in (path, path.with_suffix(".meta.json")):
        if file.exists():
            os.utime(file, (at, at))
    return path


@pytest.fixture
def config_dir(tmp_path) -> Path:
    return tmp_path / ".claude-acme"


@pytest.fixture
def transcript(config_dir) -> Path:
    return Log().save(config_dir)


def at(minute: int) -> str:
    return f"2026-12-17T10:{minute:02}:00.000Z"


def test_each_subagent_with_its_call_its_window_and_what_it_read(config_dir, transcript):
    """Finished, running, started by another one, without a meta file, one
    whose call nobody knows, and one that compacted; the newest first."""
    finished = sub()                                                                             # 10:00
    finished.tool("Read", {"file_path": "/code/widget/a.py"}, "x" * 40, tokens=9_000)
    finished.tool("mcp__n__read_note", {"path": "Memory/style.md"}, "Short", tokens=163_000)
    finished.tool("Read", {"file_path": "/code/widget/a.py"}, "x" * 40, tokens=120_000)          # to 10:06
    running = sub("/code/other")
    running.answer(12_000, {"type": "tool_use", "id": "toolu_open", "name": "Agent", "input": {"description": "Deeper"}})
    deeper = sub()
    deeper.tool("Read", {"file_path": "/code/widget/deep.py"}, "x", tokens=3_000)
    compacted = sub()
    compacted.answer(150_000)
    compacted.compaction(170_000, 8_000)
    compacted.answer(20_000)
    put(transcript, "finished", finished, "toolu_1", 6)
    put(transcript, "running", running, "toolu_2", 5, agentType="Explore")
    put(transcript, "deeper", deeper, "toolu_open", 4, spawnDepth=2)
    put(transcript, "alone", sub(), None, 3)
    put(transcript, "lost", sub(), "toolu_nobody", 2)
    put(transcript, "compacted", compacted, "toolu_3", 1)
    model = "claude-opus-5-5"
    assert subagents.of(transcript, config_dir) == [
        Subagent("toolu_3", False, "Do compacted", "general-purpose", model, 170_000, at(0), at(3), 1, {}, {}, ("/code/widget",)),
        Subagent("toolu_nobody", False, "Do lost", "general-purpose", "", 0, at(0), at(0), 0, {}, {}, ("/code/widget",)),
        Subagent("", False, "", "", "", 0, at(0), at(0), 0, {}, {}, ("/code/widget",)),
        Subagent("toolu_2", True, "Do deeper", "general-purpose", model, 3_000, at(0), at(2), 0, {"/code/widget/deep.py": 1}, {}, ("/code/widget",)),
        Subagent("toolu_2", False, "Do running", "Explore", model, 12_000, at(0), at(1), 0, {}, {}, ("/code/other",)),
        Subagent("toolu_1", False, "Do finished", "general-purpose", model, 163_000, at(0), at(6), 0,
                 {"/code/widget/a.py": 2, "Memory/style.md": 1}, {}, ("/code/widget",)),
    ]
    assert subagents.of(transcript.with_name(f"{SESSION[:-1]}6.jsonl"), config_dir) == []


# --- files as they are found ----------------------------------------------------------------


def one_read(path: str, tokens: int = 5_000) -> Log:
    log = sub()
    log.tool("Read", {"file_path": path}, "x", tokens=tokens)
    return log


def told(transcript: Path, config_dir: Path) -> list[tuple[str, list[str]]]:
    return [(one.call, list(one.reads)) for one in subagents.of(transcript, config_dir)]


def test_a_file_that_ends_in_the_middle_of_a_line_is_read_up_to_there(config_dir, transcript):
    log = one_read("/code/widget/a.py")
    log.tool("Read", {"file_path": "/code/widget/b.py"}, "x")
    put(transcript, "a", log.data()[:-20], "toolu_1")
    assert told(transcript, config_dir) == [("toolu_1", ["/code/widget/a.py"])]
    put(transcript, "a", log, "toolu_1")
    assert told(transcript, config_dir) == [("toolu_1", ["/code/widget/a.py", "/code/widget/b.py"])]


@pytest.mark.parametrize("now, expected", [
    (one_read("/code/widget/new.py"), [("toolu_1", ["/code/widget/new.py"])]), (b"", []), (b"not json\n[1]\n{}\n", [])])
def test_a_file_that_shrank_is_read_from_its_start(config_dir, transcript, now, expected):
    long = one_read("/code/widget/a.py")
    long.prompt("x" * 5_000)
    put(transcript, "a", long, "toolu_1")
    assert told(transcript, config_dir) == [("toolu_1", ["/code/widget/a.py"])]
    put(transcript, "a", now, "toolu_1")
    assert told(transcript, config_dir) == expected


def test_a_file_that_cant_be_opened_is_out_or_as_it_was_and_read_later(config_dir, transcript, monkeypatch):
    """The refusal stands in for a program that holds the file on Windows."""
    put(transcript, "known", one_read("/code/widget/a.py"), "toolu_1", 2)
    assert told(transcript, config_dir) == [("toolu_1", ["/code/widget/a.py"])]
    grown = one_read("/code/widget/a.py")
    grown.tool("Read", {"file_path": "/code/widget/b.py"}, "x")
    held = {put(transcript, "known", grown, "toolu_1", 2), put(transcript, "new", one_read("/code/widget/c.py"), "toolu_2", 3),
            put(transcript, "meta", one_read("/code/widget/d.py"), "toolu_3", 4).with_suffix(".meta.json")}
    real = Path.open

    def refuse(path: Path, *args, **kwargs):
        if path in held:
            raise PermissionError(13, "held by another program", str(path))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", refuse)
    monkeypatch.setattr(Path, "read_bytes", lambda path: refuse(path, "rb").read())
    assert told(transcript, config_dir) == [("toolu_1", ["/code/widget/a.py"])] and subagents.look(transcript, config_dir).one_is_unread
    held.clear()
    assert told(transcript, config_dir) == [("toolu_1", ["/code/widget/a.py", "/code/widget/b.py"]), ("toolu_2", ["/code/widget/c.py"]),
                                            ("toolu_3", ["/code/widget/d.py"])]
    assert not subagents.look(transcript, config_dir).one_is_unread


@pytest.mark.parametrize("meta", [b"", b"{", b"[1]", b"\xff\xfe", b"[" * 100_000, b'{"toolUseId": 7, "description": null, "agentType": ["x"]}'])
def test_a_broken_meta_file_leaves_the_call_unknown(config_dir, transcript, meta):
    path = put(transcript, "a", one_read("/code/widget/a.py"), "toolu_1")
    path.with_suffix(".meta.json").write_bytes(meta)
    (one,) = subagents.of(transcript, config_dir)
    assert (one.call, one.description, one.type, list(one.reads)) == ("", "", "", ["/code/widget/a.py"])


def test_only_a_subagents_own_files_are_read(config_dir, transcript):
    """Claude Code keeps other things in the folder too."""
    folder = put(transcript, "a", one_read("/code/widget/a.py"), "toolu_1").parent
    (folder / "agent-b.jsonl").mkdir()
    (folder / "model-calls").mkdir()
    for name in ("model-calls/agent-c.jsonl", "notes.jsonl", "agent-d.txt"):
        (folder / name).write_bytes(sub().data())
    assert told(transcript, config_dir) == [("toolu_1", ["/code/widget/a.py"])]


@pytest.mark.parametrize("linked", ["the session's folder", "the subagents' folder", "a transcript", "a meta file"])
def test_nothing_is_opened_outside_the_accounts_folder(tmp_path, config_dir, transcript, linked):
    """A link of the account's own leads to another account's session."""
    theirs = Log().save(tmp_path / ".claude")
    path = put(theirs, "a", one_read("/code/widget/hidden.py"), "toolu_theirs")
    folder = transcript.with_suffix("") / "subagents"
    if linked == "the session's folder":
        link(transcript.with_suffix(""), theirs.with_suffix(""))
    elif linked == "the subagents' folder":
        folder.parent.mkdir()
        link(folder, path.parent)
    elif linked == "a transcript":
        folder.mkdir(parents=True)
        link(folder / path.name, path)
    else:
        put(transcript, "a", one_read("/code/widget/a.py"))
        link(folder / "agent-a.meta.json", path.with_suffix(".meta.json"))
    found: list = []
    assert opened(lambda: found.extend(told(transcript, config_dir)), tmp_path / ".claude") == set()
    assert found == ([("", ["/code/widget/a.py"])] if linked == "a meta file" else [])


@pytest.mark.parametrize("leads", ["out of it", "inside"])
def test_a_link_whose_file_cant_be_asked_just_now_is_judged_by_where_it_leads(tmp_path, config_dir, transcript, monkeypatch, leads):
    """The list has nothing of it but its name, and by the time it is opened
    its file may answer again."""
    theirs = put(Log().save(tmp_path / ".claude" if leads == "out of it" else config_dir / "moved"), "a", one_read("/code/widget/a.py"), "toolu_1")
    folder = transcript.with_suffix("") / "subagents"
    folder.mkdir(parents=True)
    link(folder / theirs.name, theirs)
    ask = os.stat

    def held(path, *args, **kwargs):
        if Path(os.fspath(path)).name == theirs.name and Path(os.fspath(path)).parent == folder and kwargs.get("follow_symlinks", True):
            raise PermissionError(13, "held", str(path))
        return ask(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", held)
    found: list = []
    seen = opened(lambda: found.extend(told(transcript, config_dir)), tmp_path / ".claude")
    assert (seen, found) == (set(), [] if leads == "out of it" else [("", ["/code/widget/a.py"])])


@pytest.mark.parametrize("linked", ["the session's folder", "the files"])
def test_a_link_inside_the_accounts_folder_is_followed(config_dir, transcript, linked):
    moved, folder = config_dir / "moved", transcript.with_suffix("")
    path = put(moved / "x.jsonl", "a", one_read("/code/widget/a.py"), "toolu_1")
    if linked == "the files":
        (folder / "subagents").mkdir(parents=True)
        for file in (path, path.with_suffix(".meta.json")):
            link(folder / "subagents" / file.name, file)
    else:
        link(folder, moved / "x")
    assert told(transcript, config_dir) == [("toolu_1", ["/code/widget/a.py"])]


def test_the_newest_are_read_and_no_more(config_dir, transcript, monkeypatch):
    monkeypatch.setattr(subagents, "MOST", 3)
    for n in range(5):
        put(transcript, f"{n}", sub(), f"toolu_{n}", hours_ago=n)
    seen = opened(lambda: subagents.of(transcript, config_dir), transcript.parent)
    assert sorted(path.name for how, path in seen if how == "read" and path.suffix == ".jsonl") == ["agent-0.jsonl", "agent-1.jsonl", "agent-2.jsonl"]
    assert [one.call for one in subagents.of(transcript, config_dir)] == ["toolu_0", "toolu_1", "toolu_2"]


def test_a_file_is_read_again_only_once_it_changed(config_dir, transcript):
    first, second = put(transcript, "a", one_read("/code/widget/a.py"), "toolu_1", 2), put(transcript, "b", sub(), "toolu_2")
    before = subagents.of(transcript, config_dir)

    def read() -> set[str]:
        return {path.name for how, path in opened(lambda: subagents.of(transcript, config_dir), transcript.parent) if how == "read"}

    assert read() == set() and subagents.of(transcript, config_dir) == before
    put(transcript, "a", one_read("/code/widget/c.py"), "toolu_1", 2)
    assert read() == {first.name, first.with_suffix(".meta.json").name}
    second.with_suffix(".meta.json").write_text('{"toolUseId": "toolu_9"}', encoding="utf-8")
    assert sorted(told(transcript, config_dir)) == [("toolu_1", ["/code/widget/c.py"]), ("toolu_9", [])]


def test_only_so_many_files_are_kept(tmp_path, config_dir, monkeypatch):
    """Of all sessions together, those asked for last."""
    monkeypatch.setattr(subagents, "KEPT", 2)
    first, second = (Log().save(config_dir, session) for session in (SESSION, f"{SESSION[:-1]}7"))
    for path in (first, second):
        for name in ("a", "b"):
            put(path, name, one_read("/code/widget/a.py"))

    def read_again(path: Path) -> int:
        return len({one for how, one in opened(lambda: told(path, config_dir), tmp_path) if how == "read" and one.name.endswith(".jsonl")})

    assert [read_again(path) for path in (first, first, second, second, first)] == [2, 0, 2, 0, 2]


def called(minutes_ago: float) -> SubagentCall:
    at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes_ago)
    return SubagentCall("Agent", "Survey", at.isoformat(), 0)


def test_how_far_the_subagents_have_got_is_told_without_opening_a_file(tmp_path, config_dir, transcript):
    """The open calls, how many of these and of the files are of the last
    half hour, and the files' number and size: those of the account's own
    alone."""
    def told_now(*calls: SubagentCall) -> tuple:
        return tuple(subagents.progress(transcript, config_dir, calls, dt.datetime.now(dt.timezone.utc)))

    assert told_now() == (0, 0, 0, 0) and told_now(called(29), called(31)) == (2, 1, 0, 0)
    path = put(transcript, "a", one_read("/code/widget/a.py"), "toolu_1", hours_ago=31 / 60)
    size = path.stat().st_size + path.with_suffix(".meta.json").stat().st_size
    found: list = []
    assert {how for how, _ in opened(lambda: found.append(told_now(called(31))), tmp_path)} == {"listed"}
    with path.open("ab") as file:
        file.write(b"{}\n")
    put(transcript, "b", b"", hours_ago=31 / 60)
    assert found == [(1, 0, 1, size)] and told_now(called(31)) == (1, 1, 2, size + 3)
    path.parent.rename(tmp_path / "theirs")
    link(path.parent, tmp_path / "theirs")
    assert told_now(called(31)) == (1, 0, 0, 0)


@pytest.mark.parametrize("minutes, theirs, is_moving", [
    (0, (), True), (29, (), True), (31, (), False), (31, (29,), True), (90, (31, 29), True), (90, (31, 45), False), (0, (31,), True)],
    ids=["just called", "no file yet", "never a file", "its file", "one it started", "all still", "just resumed"])
def test_a_subagent_moves_while_one_of_its_files_did_or_its_call_is_new(config_dir, transcript, minutes, theirs, is_moving):
    for n, ago in enumerate(theirs):
        put(transcript, f"{n}", sub(), "toolu_1", hours_ago=ago / 60)
    now = dt.datetime.now(dt.timezone.utc)
    assert subagents.is_moving(called(minutes), subagents.of(transcript, config_dir), now) is is_moving


def test_subagents_that_say_they_started_each_other_have_no_call(config_dir, transcript):
    def starts(call: str) -> Log:
        log = sub()
        log.answer(1_000, {"type": "tool_use", "id": call, "name": "Agent", "input": {}})
        return log

    put(transcript, "a", starts("toolu_b"), "toolu_a", 3)
    put(transcript, "b", starts("toolu_a"), "toolu_b", 2)
    put(transcript, "deep", starts("toolu_deeper"), "toolu_deep", 1)
    put(transcript, "itself", starts("toolu_itself"), "toolu_itself", 0.5)
    assert [(one.call, one.is_nested) for one in subagents.of(transcript, config_dir)] == [("", True), ("toolu_deep", False), ("", True), ("", True)]


def test_a_file_that_only_the_shell_named_keeps_how_it_was_named(config_dir, transcript):
    """One that a tool was given lies where it says. A command that failed
    read nothing, and one that went elsewhere first may have read another."""
    log = sub()
    log.tool("Bash", {"command": "cat a.py b.py"}, "text")
    log.tool("Bash", {"command": "pushd ../other && cat c.py"}, "text")
    log.tool("Bash", {"command": "cat c.py"}, "no such file", error=True)
    log.tool("Read", {"file_path": "/code/widget/b.py"}, "x")
    put(transcript, "a", log, "toolu_1")
    (one,) = subagents.of(transcript, config_dir)
    assert {path: [(way.named.given, way.placed is not None) for way in ways] for path, ways in one.by_shell.items()} == {
        "/code/widget/a.py": [("a.py", True)], "/code/widget/c.py": [("c.py", False)]}


def test_the_digest_drafts_what_it_drafted_without_them(world, tmp_path):
    """From the same vault, for a session with a subagent that says and did
    more, and one of another session that worked in the project's repo."""
    def drafted() -> tuple[str, dict[str, bytes]]:
        said = run_digest(world.ctx(), backfill=True).text()
        return said, {str(path.relative_to(world.vault)): path.read_bytes() for path in sorted(world.vault.rglob("*")) if path.is_file()}

    shutil.copytree(world.vault, tmp_path / "before")
    without = drafted()
    assert any(b"Fixed the widget" in text for text in without[1].values())
    shutil.rmtree(world.vault)
    shutil.copytree(tmp_path / "before", world.vault)
    for session in (WIDGET_SID, OTHER_SID):
        log = sub(str(world.repo))
        log.prompt("and more")
        log.tool("Edit", {"file_path": str(world.repo / "f1.txt"), "old_string": "1", "new_string": "2"}, "ok")
        put(world.tdir / f"slug/{session}.jsonl", "one", log, "toolu_1")
    assert drafted() == without
