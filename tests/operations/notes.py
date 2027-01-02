"""Notes, Log lines, memories, captures, objectives, pins and rendered views."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from moments import HOST, SYSTEMS, Known, Operation, Stage, Step, World, hook, page, tool
from moments import command as a_command
from operations.worlds import DAILY, HIDDEN, MANIFEST, NOTEBOOK, OF_TUNDRA, TODAY
from operations.worlds import vault as lay_vault

# --- worlds ------------------------------------------------------------------------------------------------------------------

GARDEN, TUNDRA, ORCHARD = "01-Projects/Garden/Garden.md", "01-Projects/Tundra/Tundra.md", "Memory/orchard.md"
INDEX = "Memory/MEMORY.md"
LINE_OF_ORCHARD = "- [Orchard](orchard.md): Where the quince stands\n"
LONG_AGO = 7200
"""Seconds: older than what a write that still runs leaves beside it."""


def _with_memories(stage: Stage) -> None:
    lay_vault(stage)
    stage.write(f"vault/{INDEX}", f"# Memories\n\n{LINE_OF_ORCHARD}- [Wall](wall.md): Which wall\n")


def _id(*parts: str) -> str:
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:32]


def _said_by(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


ORCHARD_TEXT = "---\nname: orchard\ndescription: Where the quince stands\nmetadata:\n  type: project\n---\n\nThe quince stands by the wall.\n"
ORCHARD_ID, ORCHARD_VERSION = _id("vault", "orchard.md"), _said_by(ORCHARD_TEXT)
ORCHARD_UNDO = _id(ORCHARD_ID, ORCHARD_VERSION)
TRASH = "vault/.erudition/memory-trash"


def _orchard_deleted(stage: Stage, days_ago: int) -> None:
    """As a delete leaves it: the copy, its record, and the index without the line."""
    when = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days_ago)).isoformat(timespec="seconds")
    stage.write(f"{TRASH}/{ORCHARD_UNDO}.md", ORCHARD_TEXT)
    stage.write(f"{TRASH}/{ORCHARD_UNDO}.json", json.dumps({
        "schema": 1, "id": ORCHARD_ID, "place": "vault", "name": "orchard.md", "version": ORCHARD_VERSION, "deleted": when,
        "index": [{"at": 2, "after": "\n", "line": LINE_OF_ORCHARD}]}, indent=1))
    (stage.vault / ORCHARD).unlink()
    stage.write(f"vault/{INDEX}", "# Memories\n\n- [Wall](wall.md): Which wall\n")


def _with_a_deleted_memory(stage: Stage) -> None:
    _with_memories(stage)
    _orchard_deleted(stage, days_ago=1)


def _with_a_broken_index(stage: Stage) -> None:
    lay_vault(stage)
    stage.write("vault/.erudition/search.db", "not a database, " * 200)
    stage.write("vault/.erudition/search.db-journal", "of the damaged one")


def _with_old_trash(stage: Stage) -> None:
    """Doctor ran today. Else the page that is refreshed starts it beside the answer, where it writes nothing: whether its runs
    or the answer come first, and how often the answer is made, hangs on how long this machine takes to start a program."""
    _with_memories(stage)
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    stage.write(f"vault/.erudition/doctor/{HOST}/personal.json", json.dumps({"schema": 1, "generated_at": now, "host": HOST, "checks": [], "failed": False}))
    _orchard_deleted(stage, days_ago=40)
    for path in (stage.root / TRASH).iterdir():
        os.utime(path, (path.stat().st_mtime - 40 * 86400,) * 2)


HERD = "home/.claude-work/.claude/projects/-code-Tundra/memory/herd.md"
HERD_TEXT = "---\nname: herd\ndescription: How many there are\n---\n\nForty reindeer.\n"
HERD_ID = _id("tundra/-code-Tundra", "herd.md")


def _with_tundras_own(stage: Stage) -> None:
    """The second account with an inbox and the pin in its zone, and a memory in its own config folder."""
    from erudition.access import write_lock
    from erudition.manifest import load_manifest

    lay_vault(stage)
    manifest = MANIFEST.format(host=HOST, code=stage.code.as_posix(), more="")
    stage.write("vault/System/machines.toml", manifest.replace('notes = ["01-Projects/Tundra"]', 'notes = ["01-Projects/Tundra", "00-Inbox/Tundra", "System/pins.toml"]'))
    write_lock(stage.vault, load_manifest(stage.vault).access)
    stage.write(HERD, HERD_TEXT)
    stage.write(HERD.replace("herd.md", "MEMORY.md"), "- [Herd](herd.md): How many there are\n")


HERD_UNDO = _id(HERD_ID, _said_by(HERD_TEXT))


def _with_tundras_deleted(stage: Stage) -> None:
    """Its memory in the trash of the vault, as a delete leaves it, and the index of its folder without the line."""
    _with_tundras_own(stage)
    when = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).isoformat(timespec="seconds")
    stage.write(f"{TRASH}/{HERD_UNDO}.md", HERD_TEXT)
    stage.write(f"{TRASH}/{HERD_UNDO}.json", json.dumps({
        "schema": 1, "id": HERD_ID, "place": "tundra/-code-Tundra", "name": "herd.md", "version": _said_by(HERD_TEXT), "deleted": when,
        "index": [{"at": 0, "after": None, "line": "- [Herd](herd.md): How many there are\n"}]}, indent=1))
    (stage.root / HERD).unlink()
    stage.write(HERD.replace("herd.md", "MEMORY.md"), "- [Dogs](dogs.md): Their names\n")


def _without_todays(stage: Stage) -> None:
    lay_vault(stage)
    (stage.vault / DAILY).unlink()


def _as_it_came(stage: Stage) -> None:
    """Never written to by Erudition on this machine."""
    import shutil

    lay_vault(stage)
    shutil.rmtree(stage.vault / ".erudition", ignore_errors=True)


def _with_what_was_left(stage: Stage) -> None:
    """A writer was killed two hours ago: its lock and its temp file are there."""
    lay_vault(stage)
    for rel, text in ((".write-0123456789abcdef0123456789abcdef.erudition.tmp", "- [[Garden]] Pla"), ("log.lock", f"2147483643 {HOST}")):
        path = stage.write(f"vault/.erudition/{rel}", text)
        os.utime(path, (path.stat().st_mtime - LONG_AGO,) * 2)


def _with_git(stage: Stage) -> None:
    """A repo of its own without a sync, in which each write of Erudition's is committed by itself."""
    lay_vault(stage)
    stage.write("vault/.gitignore", ".erudition/\nDashboard.md\nCURRENT.md\n")
    for words in (("init", "-q", "-b", "main"), ("add", "-A"), ("commit", "-q", "-m", "first")):
        stage.git(*words)


def _with_a_repo(stage: Stage) -> None:
    """A project whose repo is on this machine, so that the Dashboard names its hot spots; and what 0.30 left of a
    view, with a person's own file of such a name."""
    lay_vault(stage)
    for rel, text in (("CURRENT.md", "# Current (rendered 2026-12-05 09:14, this-mac)\n"), ("System/Installed.md", "My own words.\n")):
        path = stage.write(f"vault/{rel}.tmp", text)
        os.utime(path, (path.stat().st_mtime - LONG_AGO,) * 2)
    stage.write(f"vault/{GARDEN}", "---\ntype: project\nrepo: Garden\n---\n\n# Garden\n\n## Objectives\n- [ ] Cook marmalade\n")
    stage.write("code/Garden/bed.txt", "Deep enough.\n")
    for words in (("init", "-q", "-b", "main"), ("add", "-A"), ("commit", "-q", "-m", "first")):
        stage.git(*words, at="code/Garden")


def _with_rules(stage: Stage) -> None:
    """A skill of the vault's with a rule in it that names no check."""
    from erudition.access import write_lock
    from erudition.manifest import load_manifest

    lay_vault(stage, '\n[bootstrap]\nskills_dir = "System/skills"\n')
    stage.write("vault/System/skills/prune/SKILL.md", "---\nname: prune\ndescription: How to prune\n---\n\n- Never prune in June.\n- Always clean the saw.\n")
    write_lock(stage.vault, load_manifest(stage.vault).access)


def _old(text: str, name: str) -> str:
    return f"---\nname: {name}\ndescription: {text[:30]}\ncreated: 2026-01-02\n---\n\n{text}\n"


SAW_ID, TUNDRAS_SAW_ID = _id("vault", "saw.md"), _id("tundra/-code-Tundra", "saw.md")
KEPT, TUNDRAS_KEPT = (f"vault/.erudition/memory-keep/{account}/{id}.json" for account, id in (("personal", SAW_ID), ("tundra", TUNDRAS_SAW_ID)))


def _twins_in(stage: Stage, folder: str) -> None:
    lay_vault(stage)
    for name in ("saw", "saw-again"):
        stage.write(f"{folder}/{name}.md", _old("The saw hangs in the shed behind the door, and it is to be oiled after each use and never lent to anybody.", name))


def _with_twins(stage: Stage) -> None:
    _twins_in(stage, "vault/Memory")


def _with_tundras_twins(stage: Stage) -> None:
    _twins_in(stage, HERD.rpartition("/")[0])


def _with_one_kept(stage: Stage) -> None:
    _with_twins(stage)
    said = {"schema": 1, "id": SAW_ID, "text": _said_by((stage.vault / "Memory/saw.md").read_text(encoding="utf-8")), "at": dt.datetime.now(dt.timezone.utc).isoformat()}
    stage.write(KEPT, json.dumps(said) + "\n")


ON_THE_PAGE = ("erudition.server", "erudition.ui")
"""What takes a second to load, and is loaded once for the plays of such a world."""
MEMORIES = World("a vault with a list of memories", _with_memories, hidden=HIDDEN)
DELETED = World("a memory in the trash", _with_a_deleted_memory, hidden=HIDDEN, loads=ON_THE_PAGE)
OLD_TRASH = World("a memory in the trash for forty days", _with_old_trash, hidden=HIDDEN, loads=ON_THE_PAGE)
TUNDRAS = World("a second account with an inbox, the pin and a memory", _with_tundras_own, account="tundra", hidden=HIDDEN, loads=ON_THE_PAGE)
NO_DAILY = World("a day without its Daily", _without_todays, hidden=HIDDEN)
NEW_HERE = World("a vault without .erudition", _as_it_came, hidden=HIDDEN)
LEFT = World("what a killed writer left", _with_what_was_left, hidden=HIDDEN)
COMMITS = World("a vault that commits each write", _with_git, env={"ERUDITION_AUTO_COMMIT": "1"}, hidden=HIDDEN)
REPO = World("a project with its repo", _with_a_repo, hidden=HIDDEN)
BROKEN_INDEX = World("a damaged search index", _with_a_broken_index, hidden=HIDDEN)
RULES = World("a vault with a skill", _with_rules, hidden=HIDDEN)
TWINS = World("two memories that say the same", _with_twins, hidden=HIDDEN, loads=ON_THE_PAGE)
TUNDRAS_DELETED = World("a memory of the second account's in the trash", _with_tundras_deleted, account="tundra", hidden=HIDDEN, loads=ON_THE_PAGE)
TUNDRAS_TWINS = World("two memories of the second account's that say the same", _with_tundras_twins, account="tundra", hidden=HIDDEN, loads=ON_THE_PAGE)
ALL_KEPT = World("one of them kept", _with_one_kept, hidden=HIDDEN, loads=ON_THE_PAGE)

BOOK, TUNDRAS_BOOK, LISTED = (
    replace(world, name=f"{world.name}, on the page", loads=ON_THE_PAGE) for world in (NOTEBOOK, OF_TUNDRA, MEMORIES))

# --- what is done -----------------------------------------------------------------------------------------------------------


def _pins(stage: Stage) -> None:
    """Stands in for PyPI, which says that the version was published by this project."""
    from erudition import pins

    pins.published = lambda version: None


class _AfterAnEdit:
    """The note of a capture is edited, and the page, which got no answer, sends the capture again.

    Half a minute went by, by which the tool made Erudition's own files older and no note: the note's `captured:` too, here."""

    def __init__(self, send: Any) -> None:
        self.send, self.ready = send, send.ready

    def __call__(self, stage: Stage) -> str:
        for path in (stage.vault / "00-Inbox").glob("*seeds.md"):
            text = path.read_text(encoding="utf-8")
            earlier = re.sub(r"(?<=captured: )\S+", lambda found: (dt.datetime.fromisoformat(found[0]) - dt.timedelta(seconds=30)).isoformat(timespec="seconds"), text)
            path.write_bytes((earlier + "Two bags.\n").encode())
        said = self.send(stage)
        for path in (stage.vault / "00-Inbox").glob("*seeds.md"):
            if "Two bags." not in (text := path.read_text(encoding="utf-8")):
                path.write_bytes((text + "Two bags.\n").encode())
        return said


def _finds(word: str, *notes: str) -> Callable[[Stage], str]:
    """A search for `word`, whose answer is kept beside the vault, so that it is compared."""
    def search(stage: Stage) -> str:
        said = tool("search_notes", query=word)(stage)
        stage.write("found/notes.txt", "".join(f"{note}: {note in said}\n" for note in notes))
        return said
    return search


def _has(rel: str, *words: str) -> Callable[[Stage], bool | None]:
    """Whether a file holds all of `words`, or none of them; None for a part."""
    def look(stage: Stage) -> bool | None:
        path = stage.root / rel
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        found = {word in text for word in words}
        return found.pop() if len(found) == 1 else None
    return look


def _is_gone(*rels: str) -> Callable[[Stage], bool | None]:
    def look(stage: Stage) -> bool | None:
        found = {not (stage.root / rel).exists() for rel in rels}
        return found.pop() if len(found) == 1 else None
    return look


def _is_ignored(stage: Stage) -> list[str]:
    """`.erudition/` has to be kept out of git from the moment that it says so."""
    ignore = stage.vault / ".erudition" / ".gitignore"
    return [] if not ignore.exists() or "*" in ignore.read_text(encoding="utf-8").splitlines() else [".erudition/.gitignore ignores nothing"]


def _views_are_there(stage: Stage) -> bool | None:
    found = {(stage.vault / rel).exists() for rel in ("CURRENT.md", "Dashboard.md", "System/Installed.md", ".erudition/hotspots.json")}
    return found.pop() if len(found) == 1 else None


def _is_indexed(stage: Stage) -> bool:
    import contextlib
    import sqlite3

    with contextlib.closing(sqlite3.connect(stage.vault / ".erudition" / "search.db")) as database:
        try:
            return database.execute("SELECT count(*) FROM pages").fetchone()[0] > 0
        except sqlite3.Error:
            return False


GONE = r"wasn't finished"
"""The vault went while it wrote, so the answer says that it doesn't know."""
DONE = (r'^200.*"state": "done"',)
BUSY = (r"^50", r'"state": "changed"')
"""The page says that it isn't known, or what there is now."""
LOGS = {"project": "Garden", "what": "Pruned the apple tree", "outcome": "it has light"}
MEMORY = {"type": "project", "name": "Pruning", "description": "When to prune", "content": "In March (stated 2027-01-01).\n", "sessions": "2027-01-01"}
IS_SAVED = (r"^Written: [^;]*; indexed in", r"^Written: .*\(it was there already\)")
SAVED = f"vault/Memory/project_{MEMORY['name'].lower()}.md"
PIN = a_command("pin", "99.0.0")
SEEDS = page("/api/capture", {"id": "0a1b2c3d4e5f6a7b", "text": "Buy apple seeds"})


def _note(name: str, world: World, run: Step, rel: str, **more: Any) -> Operation:
    return Operation(name, world, run, done=(r"^Written",), unsure=(GONE, *more.pop("unsure", ())), touches=(f"vault/{rel}",), **more)


def _objective(name: str, request: dict[str, Any], world: World = BOOK, rel: str = GARDEN, unsure: tuple[str, ...] = (), **more: Any) -> Operation:
    return Operation(name, world, page("/api/objectives", {"path": rel, "request": request}, **more), DONE, (*BUSY, *unsure), touches=(f"vault/{rel}",))


OPERATIONS = [
    Operation("append a Log line", NOTEBOOK, tool("append_log_line", **LOGS), done=(r"^Logged",), unsure=(GONE,), touches=(f"vault/{DAILY}",)),
    Operation("append a Log line with an id", NOTEBOOK, tool("append_log_line", **LOGS, id="0a1b2c3d"),
              done=(r"^Logged", r"^Already logged"), unsure=(GONE,), touches=(f"vault/{DAILY}",)),
    Operation("begin a Daily", NO_DAILY, tool("append_log_line", **LOGS, id="0a1b2c3d"), done=(r"^Logged", r"^Already logged"), unsure=(GONE,),
              touches=(f"vault/{DAILY}", "vault/Templates/Daily.md")),
    Operation("append a Log line by the second account", OF_TUNDRA, tool("append_log_line", project="Tundra", what="Counted them", outcome="forty", id="0a1b2c3d"),
              done=(r"^Logged", r"^Already logged"), unsure=(GONE,), touches=(f"vault/{DAILY}",)),
    Operation("append a Log line after a killed writer", LEFT, tool("append_log_line", **LOGS, id="0a1b2c3d"),
              done=(r"^Logged", r"^Already logged"), unsure=(GONE,), touches=(f"vault/{DAILY}",)),

    _note("write a note", NOTEBOOK, tool("write_note", path="01-Projects/Garden/Apples.md", content="# Apples\n\nThree sorts.\n"),
          "01-Projects/Garden/Apples.md", unsure=(r"already exists",)),
    _note("write a note by the second account", OF_TUNDRA, tool("write_note", path="01-Projects/Tundra/Sledges.md", content="# Sledges\n\nTwo of them.\n"),
          "01-Projects/Tundra/Sledges.md", unsure=(r"already exists",)),
    _note("write the first note", NEW_HERE, tool("write_note", path="01-Projects/Garden/Trees/Apples.md", content="# Apples\n\nThree sorts.\n"),
          "01-Projects/Garden/Trees/Apples.md", unsure=(r"already exists",), asks=_is_ignored),
    _note("write over a note", NOTEBOOK, tool("write_note", path=GARDEN, content="# Garden\n\nAll new.\n", overwrite=True), GARDEN),
    _note("append to a note", NOTEBOOK, tool("append_to_note", path=GARDEN, content="Mow it in May.\n"), GARDEN),
    _note("append to a note by the second account", OF_TUNDRA, tool("append_to_note", path=TUNDRA, content="Wax the sledge.\n"), TUNDRA),
    _note("replace words in a note", NOTEBOOK, tool("str_replace_in_note", path=GARDEN, old_string="Cook marmalade", new_string="Cook jam"), GARDEN,
          unsure=(r"^No match found",)),
    _note("replace words in a note by the second account", OF_TUNDRA,
          tool("str_replace_in_note", path=TUNDRA, old_string="Count the reindeer", new_string="Count them again"), TUNDRA, unsure=(r"^No match found",)),
    _note("write a note that is committed", COMMITS, tool("write_note", path=GARDEN, content="# Garden\n\nAll new.\n", overwrite=True), GARDEN),

    Operation("save a memory", MEMORIES, tool("save_memory", **MEMORY), IS_SAVED, (GONE, r"^Written: .*; not indexed"), touches=(SAVED, f"vault/{INDEX}")),
    Operation("save the first memory", NOTEBOOK, tool("save_memory", **MEMORY), IS_SAVED, (GONE, r"^Written: .*; not indexed"), touches=(SAVED, f"vault/{INDEX}")),
    Operation("save a memory that is committed", COMMITS, tool("save_memory", **MEMORY), IS_SAVED, (GONE, r"^Written: .*; not indexed"), touches=(SAVED, f"vault/{INDEX}")),
    Operation("save a memory anew", MEMORIES, tool("save_memory", **{**MEMORY, "name": "orchard"}, overwrite=True), IS_SAVED, (GONE, r"^Written: .*; not indexed"),
              touches=("vault/Memory/project_orchard.md", f"vault/{INDEX}")),

    Operation("add to the inbox", BOOK, SEEDS, (*DONE, r'^200.*"state": "kept"'), BUSY, touches=("vault/00-Inbox/*",)),
    Operation("add to the inbox, edit it and send it again", BOOK, SEEDS, (*DONE, r'^200.*"state": "kept"'), BUSY, touches=("vault/00-Inbox/*",),
              again=False, then=_AfterAnEdit(SEEDS)),
    Operation("add to the inbox by the second account", TUNDRAS, page("/api/capture", {"id": "0a1b2c3d4e5f6a7b", "text": "Buy salt"}, account="tundra"),
              (*DONE, r'^200.*"state": "kept"'), BUSY, touches=("vault/00-Inbox/Tundra/*",)),

    _objective("tick an objective", {"do": "tick", "line": "- [ ] Cook marmalade"}),
    _objective("add an objective", {"do": "add", "text": "Sweep the path", "section": "Later"}, unsure=(r"already there",)),
    _objective("move an objective", {"do": "move", "line": "- [ ] Cook marmalade", "section": "Later"}),
    _objective("tick an objective by the second account", {"do": "tick", "line": "- [ ] Count the reindeer"}, TUNDRAS_BOOK, TUNDRA, account="tundra"),

    Operation("change a memory", LISTED, page("/api/memories/change", {"id": ORCHARD_ID, "version": ORCHARD_VERSION, "text": ORCHARD_TEXT + "And a pear.\n"}),
              DONE, BUSY, touches=(f"vault/{ORCHARD}",)),
    Operation("delete a memory", LISTED, page("/api/memories/delete", {"id": ORCHARD_ID, "version": ORCHARD_VERSION}), DONE, (*BUSY, r'"state": "busy"'),
              touches=(f"vault/{ORCHARD}", f"vault/{INDEX}")),
    Operation("bring a memory back", DELETED, page("/api/memories/undo", {"undo": ORCHARD_UNDO}), DONE, (*BUSY, r'"state": "busy"', r"^404"),
              touches=(f"vault/{ORCHARD}", f"vault/{INDEX}")),
    Operation("bring a memory back by the second account", TUNDRAS_DELETED, page("/api/memories/undo", {"undo": HERD_UNDO}, account="tundra"), DONE,
              (*BUSY, r'"state": "busy"', r"^404"), whole=(HERD, HERD.replace("herd.md", "MEMORY.md"))),
    Operation("change a memory by the second account", TUNDRAS,
              page("/api/memories/change", {"id": HERD_ID, "version": _said_by(HERD_TEXT), "text": HERD_TEXT + "And two dogs.\n"}, account="tundra"), DONE, BUSY,
              whole=(HERD,)),
    Operation("delete a memory by the second account", TUNDRAS, page("/api/memories/delete", {"id": HERD_ID, "version": _said_by(HERD_TEXT)}, account="tundra"),
              DONE, (*BUSY, r'"state": "busy"'), whole=(HERD, HERD.replace("herd.md", "MEMORY.md"))),
    Operation("empty the trash", OLD_TRASH, page("/api/refresh", {}), (), (r".",), is_there=_is_gone(f"{TRASH}/{ORCHARD_UNDO}.md", f"{TRASH}/{ORCHARD_UNDO}.json")),

    Operation("raise the pin", NOTEBOOK, PIN, (r"is pinned \(was", r"is already pinned"), ready=_pins, touches=("vault/System/pins.toml",)),
    Operation("raise the pin by the second account", TUNDRAS, PIN, (r"is pinned \(was", r"is already pinned"), ready=_pins, touches=("vault/System/pins.toml",)),
    Operation("accept the rules", RULES, a_command("lint", "--accept-rules"), (r"^accepted", r"the same"), touches=("vault/System/*.json",)),

    Operation("build the search index anew", NOTEBOOK, tool("rebuild_search_index"), (r"^Rebuilt",), is_there=_is_indexed, then=_finds("quince", GARDEN, ORCHARD)),
    Operation("build a damaged search index anew", BROKEN_INDEX, tool("rebuild_search_index"), (r"^Rebuilt",), is_there=_is_indexed,
              then=_finds("quince", GARDEN, ORCHARD)),
    Operation("render the views", REPO, hook("session-start", session_id="0000-now", source="startup"), (), (r".",), is_there=_views_are_there),

    Operation("see what is new", TUNDRAS_BOOK, page("/api/refresh", {}, account="tundra"), (), (r".",), is_there=_has("vault/.erudition/ui-seen-tundra.json", '"shown"')),
    Operation("mark what is new as seen", BOOK, page("/api/seen", {"at": f"{TODAY}T00:00:00+00:00", "decided": f"{TODAY}"}), (r'^200.*"marked_at"',),
              is_there=_has("vault/.erudition/ui-marked.json", '"marked_at"')),
    Operation("keep a memory", TWINS, page("/api/memory-keep", {"id": SAW_ID, "keep": True}), (r'^200.*"kept": 1', r'^200 {"state": "done"}'), (r"^50",),
              is_there=_has(KEPT, '"text"')),
    Operation("keep a memory by the second account", TUNDRAS_TWINS, page("/api/memory-keep", {"id": TUNDRAS_SAW_ID, "keep": True}, account="tundra"),
              (r'^200.*"kept": 1', r'^200 {"state": "done"}'), (r"^50",), is_there=_has(TUNDRAS_KEPT, '"text"')),
    Operation("keep nothing any longer", ALL_KEPT, page("/api/memory-keep", {"all": True, "keep": False}), (r'^200.*"kept": 0', r'^200 {"state": "done"}'), (r"^50",),
              is_there=_is_gone(KEPT)),
]

# --- what is wrong ---------------------------------------------------------------------------------------------------------

TEMP_AWAY, INDEXED = "remove vault/.erudition/.write-*.erudition.tmp#1", "database vault/.erudition/search.db#1"
SAID_AGAIN = "backlog: whoever got no answer says it again, and nothing tells that from the same words said on purpose; with an id the Log line is clean"
NOT_COMMITTED = "backlog: the answer names what git said, so nobody calls again, and nothing commits the file before its next change"
FULL_FOR_GIT = ("Linux", "macOS")
"""On Windows a stand-in plays the full disk, which a program that Erudition starts doesn't meet: its git commits."""
NO_RECORD = "backlog: the copy of a memory that was brought back stays in the trash until its thirty days are over"
NO_SENTENCE = "backlog: `lint --accept-rules` ends in a traceback when the map or the interface is held, and nothing is written"
NOBODY_NEEDS_IT = ("no fault: the same call again needs this lock no more, and whoever does takes it at once, since its holder is gone. "
                   "The page's server lives on when it is held on Windows: then it is free after half a minute")
TRASH_LOCK, TAKEOVER, MIRROR_LOCK = (f"vault/.erudition/{name}" for name in ("memory-trash.lock", "log.lock.takeover", "mirror-*.lock"))
LAST_LOCK = {
    "append a Log line after a killed writer": [(way, f"remove {TAKEOVER}#1", TAKEOVER) for way in ("killed", "moved", "held")],
    "delete a memory": [(way, f"remove {TRASH_LOCK}#1", TRASH_LOCK) for way in ("killed", "moved", "held")],
    "bring a memory back": [*((way, f"remove {TRASH_LOCK}#1", TRASH_LOCK) for way in ("killed", "moved", "held")),
                            *((way, f"remove {TRASH}/*.md#1", TRASH_LOCK) for way in ("killed", "moved"))],
    "bring a memory back by the second account": [
        *((way, event, lock) for way in ("killed", "moved") for event in (f"remove {TRASH}/*.md#1", f"remove {TRASH_LOCK}#1") for lock in (TRASH_LOCK, MIRROR_LOCK)),
        ("held", f"remove {TRASH_LOCK}#1", TRASH_LOCK), *((way, f"remove {MIRROR_LOCK}#1", MIRROR_LOCK) for way in ("killed", "moved", "held"))],
    "empty the trash": [(way, f"remove {TRASH_LOCK}#1", TRASH_LOCK) for way in ("killed", "moved", "held")],
    "delete a memory by the second account": [
        *((way, f"remove {MIRROR_LOCK}#1", MIRROR_LOCK) for way in ("killed", "moved", "held")), ("held", f"remove {TRASH_LOCK}#1", TRASH_LOCK),
        *((way, event, lock) for way, event in (("killed", f"remove {TRASH_LOCK}#1"), ("moved", f"remove {TRASH_LOCK}#1"), ("moved", f"remove {HERD}#1"),
                                                ("moved", "remove vault/.erudition/.write-*.erudition.tmp#3")) for lock in (TRASH_LOCK, MIRROR_LOCK))],
}
"""The operations that were through with their work when they were interrupted, with the locks that they still had."""
KNOWN: list[Known] = [
    *(Known(operation, "killed", "R4", event, note, SAID_AGAIN, line=line)
      for operation, note, line in (("append a Log line", f"vault/{DAILY}", r"^\+ - \[\[Garden\]\] Pruned the apple tree → it has light \(manual\)$"),
                                    ("append to a note", f"vault/{GARDEN}", r"^\+ (Mow it in May\.)?$"),
                                    ("append to a note by the second account", f"vault/{TUNDRA}", r"^\+ (Wax the sledge\.)?$"))
      for event in (TEMP_AWAY, INDEXED, "the end")),
    *(Known("write a note that is committed", way, "R4", event, "git status", NOT_COMMITTED, systems, line=rf"^\+ ( M|M ) {GARDEN}$")
      for way, systems, events in (
          ("moved", SYSTEMS, (TEMP_AWAY, "remove vault/.erudition/log.lock#1", INDEXED, "start git rev-parse#1", "start git add#1", "start git commit#1")),
          ("full", FULL_FOR_GIT, (INDEXED, "start git add#1", "start git commit#1")))
      for event in events),
    *(Known("save a memory that is committed", way, "R4", event, file, NOT_COMMITTED, systems, line=line)
      for way, systems, events in (
          ("moved", SYSTEMS, ("remove vault/.erudition/.write-*.erudition.tmp#2", "remove vault/.erudition/log.lock#2", "start git rev-parse#2", "start git add#2", "start git commit#2")),
          ("full", FULL_FOR_GIT, ("start git add#2", "start git commit#2")))
      for event in events for file, line in (("committed files", rf"^- {INDEX}$"), ("git status", rf"^\+ (\?\?|A ) {INDEX}$"))),
    *(Known(operation, "killed", "R5", "start git *", "vault/.git/*.lock", "ticket 06: a lock of git's stays", cut=True)
      for operation in ("write a note that is committed", "save a memory that is committed")),
    *(Known(operation, "killed", "R4", "start git *", file, "ticket 06: what the lock of git's keeps from being committed", cut=True, beside="vault/.git/*.lock", line=line)
      for operation, file, line in (("write a note that is committed", "git status", rf"^\+ ( M|M ) {GARDEN}$"),
                                    ("save a memory that is committed", "git status", rf"^\+ (\?\?|A ) ({INDEX}|Memory/project_pruning\.md)$"),
                                    ("save a memory that is committed", "committed files", rf"^- ({INDEX}|Memory/project_pruning\.md)$"))),
    *(Known(operation, way, "R4", f"remove {TRASH}/*.md#1", f"{TRASH}/*.md", NO_RECORD, line=line)
      for operation, line in (
          ("bring a memory back", r"^\+ (---|name: orchard|description: Where the quince stands|metadata:|  type: project|The quince stands by the wall\.)?$"),
          ("bring a memory back by the second account", r"^\+ (---|name: herd|description: How many there are|Forty reindeer\.)?$"))
      for way in ("killed", "moved", "held")),
    Known("accept the rules", "held", "crash", "read vault/System/*.toml#1", "PermissionError", NO_SENTENCE),
    *(Known(operation, way, "R5", event, lock, NOBODY_NEEDS_IT) for operation, found in LAST_LOCK.items() for way, event, lock in found),
]
NOT_PLAYED: dict[str, str] = {
    "pins.py fetch": "puts a downloaded wheel into the folder of an install, which ticket 09 plays; nothing of a note calls it",
    "dailynote.py delete": "takes a note away for a thread that is brought over, and for the vault's move of old files: the operations of sync and threads play it",
    "logline.py vault_lock": "only hands on `file_lock`, whose events each Log line here shows",
    "memories.py Memories._trash_lock": "only hands on `file_lock`, whose events the deleted memory shows",
    "logline.py _never_written": "renames a lock to its own name on Windows, to ask whether somebody has it open: the file is the same before and after",
}
