"""The walks' own machinery (v22/03, `scripts/walks/`), and the paths of the
server's walker, each played against a server that `child.py` forks, on a built
vault with a home of its own. T3 Code and Claude are shell scripts there, so a
pass says nothing about how the real ones answer. The page's paths need a
browser: CI's job `walks` plays them."""

from __future__ import annotations

import contextlib
import functools
import json
import os
import re
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

import ui_world
from test_ui_server import OWN_PORTS, _own_doors, listed, routes_in_the_code

sys.path.append(str(Path(__file__).resolve().parent.parent / "scripts"))

from erudition import ui  # noqa: E402
from walks import around, child, ledger, processes, run, world  # noqa: E402
from walks.finding import WHOLE, Finding, from_here, is_it, save, shorten, without  # noqa: E402
from walks.mapping import Map, title  # noqa: E402
from walks.ground import Ground, Lost  # noqa: E402
from walks import oracle  # noqa: E402
from walks.oracle import Judge, alone, differences, disk, hidden  # noqa: E402
from walks.there import There  # noqa: E402

PATHS = run.PATHS / "server"
LONG = 60
"""Seconds after which something that was waited for never comes."""
forks = pytest.mark.skipif(not hasattr(os, "fork"), reason="a walk's server is a fork, and its T3 Code a shell script")


# --- shortening ---------------------------------------------------------------------------------


def step(do: str, **more: object) -> dict:
    return {"do": do, **more}


def test_a_walk_is_cut_to_the_steps_that_its_end_needs() -> None:
    noise = [step("outside", n=n) for n in range(20)]
    steps = [step("open"), *noise[:9], step("open"), *noise[9:], step("write", tab=1), step("read", tab=0), step("read", tab=1)]
    found, tried = Finding("R2", "capture", "", "", "read"), []

    def plays(them: list[dict], name: tuple[str, str, str]) -> tuple[list[dict], Finding] | None:
        tried.append(them)
        if not them or them[-1]["do"] != "read":
            return None
        last = max((at for at, one in enumerate(them) if one["do"] == "write"), default=None)
        return (them, found) if last is not None and any(one["do"] == "read" and one["tab"] == them[last]["tab"] for one in them[last:]) else None

    assert shorten(plays, found.name, steps) == ([step("open"), step("write", tab=0), step("read", tab=0)], found)
    assert len(tried) < 40


def test_a_walk_that_doesnt_end_so_again_has_no_short_way() -> None:
    assert shorten(lambda them, name: None, ("R4", "note", "wait"), [step("open"), step("wait")]) is None


def test_a_step_that_the_walks_end_puts_on_again_is_no_shorter_way() -> None:
    tries = []

    def plays(them: list[dict], name: tuple[str, str, str]) -> tuple[list[dict], Finding] | None:
        tries.append(them)
        played = them if them[-1]["do"] == "go" else [*them, step("go")]
        return (played, Finding("R1", "text", "", "", "go")) if step("type") in them else None

    steps = [step("open"), step("read"), step("type"), step("window"), step("go")]
    assert shorten(plays, ("R1", "text", "go"), steps) == ([step("type"), step("go")], Finding("R1", "text", "", "", "go"))
    assert len(tries) < 20


def test_a_step_that_only_lets_time_go_by_is_cut_and_the_one_before_names_the_failure() -> None:
    def plays(them: list[dict], name: tuple[str, str, str]) -> tuple[list[dict], Finding] | None:
        at = next((at for at, one in enumerate(them) if one["do"] == "write"), None)
        ends = None if at is None else at if "then" not in them[at] else at + 1 if at + 1 < len(them) else None
        found = Finding("R2", "set", "", "", them[ends]["do"]) if ends is not None else None
        return (them, found) if found and is_it(found.name, name) else None

    steps = [step("open"), step("read"), step("write", then=0), step("window"), step("read")]
    assert shorten(plays, ("R2", "set", "window"), steps) == ([step("write")], Finding("R2", "set", "", "", "write"))


def test_a_shorter_walk_that_ends_in_something_else_is_none() -> None:
    """Whatever plays the steps: what comes out is the failure that was looked for."""
    def plays(them: list[dict], name: tuple[str, str, str]) -> tuple[list[dict], Finding]:
        return them, Finding("R2", "approve", "", "", "press") if step("type") in them else Finding("R4", "home", "", "", "press")

    steps = [step("open"), step("wait"), step("type"), step("press")]
    short = shorten(plays, ("R2", "approve", "press"), steps)
    assert short and short[1].name == ("R2", "approve", "press") and step("type") in short[0]


def test_steps_go_with_their_tab_and_the_tabs_left_keep_theirs() -> None:
    steps = [step("open"), step("open"), step("read", tab=0), step("read", tab=1), step("wait")]
    assert without(steps, {0}) == [step("open"), step("read", tab=0), step("wait")]
    assert without(steps, {1}) == [step("open"), step("read", tab=0), step("wait")]
    assert without(steps, {4}) == steps[:4]


# --- what is known, and what is written down ------------------------------------------------------


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder of paths of its own: one that holds, one that is open, and the list of both."""
    for name in ("PATHS", "FOUND", "KNOWN"):
        monkeypatch.setattr(run, name, getattr(run, name))
    one = tmp_path / "walks/paths"
    (one / "server/open").mkdir(parents=True)
    (one / "server/a-line.json").write_text(json.dumps({"name": "a line is added", "walker": "server", "steps": ADDED}), encoding="utf-8")
    (one / "server/open/R4-6.json").write_text((run.PATHS / "server/open/R4-6.json").read_text(encoding="utf-8"), encoding="utf-8")
    lists(one, ["server/open/R4-6.json"])
    run.of(str(one))
    return one


def lists(folder: Path, names: list[str], passes_over: dict[str, list[str]] | None = None) -> None:
    (folder.parent / "known.json").write_text(json.dumps({"open": names, "passes_over": passes_over or {}}), encoding="utf-8")


ADDED = [step("open", account="", thread="thread-garden"), step("write", tab=0, what="capture", text="typedx1x")]


def test_a_failure_is_known_by_its_rule_place_and_last_step(folder: Path) -> None:
    (folder / "open").mkdir()
    (folder / "open/R1-1.json").write_text(json.dumps({"name": ["R1", "any/#capture-text", "reload"], "also": [["R1", "any/#capture-text", "close"]]}), encoding="utf-8")
    (folder / "open/R4-2.json").write_text(json.dumps({"name": ["R4", "note, until *", ""]}), encoding="utf-8")
    known = run.known_ones()
    assert run.which(known, ("R1", "any/#capture-text", "close")) == "open/R1-1.json"
    assert run.which(known, ("R4", "note, until its tab is shown again", "")) is None, "a star stands for itself alone"
    assert run.which(known, ("R1", "home/#capture-text", "reload")) is None and run.which(known, ("R4", "note", "")) is None


OPEN = [(path, name) for path, name in run.known_ones()]
VIEWS = {place["name"] for place in Map.load().places} | {"any", "the page"}
CAUSES = {
    "R1": {"as the page loaded itself anew", "after its note was renamed or deleted", "while its save was on its way", "refused as the tab went", "as its page took the server for gone", "as the net was away when the tab went", "as its server was gone when the tab went", "as Sign out was pressed"},
    "R2": {"before its account lost its access", "before its access couldn't be read", "before its thread went to another account", "before its answer came", "while its answer was on its way",
           "refused after the person went on", "as its draft was gone already", "as its page took the server for gone", "refused as the tab went", "while its draft still waits",
           "as the net was away when the tab went", "as its server was gone when the tab went", "as its save failed", "while its file was held", "after its note was renamed or deleted",
           "though it is there", "though it is as it was", "as its list leaves out what another program holds", "after a script failed",
           "refused beside a draft that isn't shown", "refused beside an objective that isn't shown", "as only the one before was saved", "as the next one is there twice", "refused in a view that doesn't show it", "after it was pressed with an empty field", "as the page loaded itself anew", "refused as the page loaded itself anew", "as its account isn't in the approved access", "as what is tried again is the other way"},
    "R3": {"until the person stops typing", "until its tab is shown again", "while its access can't be read", "while its access can't be read, as the one look that it took went well", "until it is closed", "which wasn't asked for again once its access changed", "which a typed text keeps there", "which names the view before"},
    "R4": {"until its tab is shown again", "until the view is entered again", "as its draft was taken for handled", "only what is declared", "only a number", "only what is selected", "only who changed it",
           "which isn't read again once the person changed it there", "as what was being changed is gone", "as a note was held when it was asked for", "as a thread's account isn't in the approved access", "after its day was over", "as its ages went on", "as what waits was gone for a moment", "after a new session began", "after its project was deleted", "after its transcript was deleted",
           "which couldn't be read a moment ago", "which waits for an answer that another control got", "as two answers crossed", "as its view was left while it was asked for", "as its account may not see it", "after the answer to its last change was lost", "as something was applied there before", "as its note is gone", "as it is never answered", "as its server never answers", "as no answer comes", "while its access can't be read", "while its access can't be read, as the one look that it took went well", "after an answer that failed", "after its server was gone", "as the last question for it failed"},
    "errors": {"while a file is held", "while its file is held"},
}
"""Each cause that a name may give. The rules look up whether it is so before
they give it; what has none of them has a name of its own, and is new."""


@pytest.mark.parametrize("path, name", OPEN, ids=["|".join(name) for _, name in OPEN])
def test_a_known_failure_says_its_rule_its_view_and_its_cause(path: str, name: tuple[str, str, str]) -> None:
    rule, place, last = name
    assert "*" not in place and (rule != "R3" or WHOLE.search(place)), "a star would hide what is new behind what is known"
    where, _, cause = place.removeprefix("server: ").partition(", " if WHOLE.search(place) else "\0")
    if rule in ("R1", "R3", "R4") and "server: " not in place:
        assert where.split("/")[0] in VIEWS
    if rule in ("errors", "R2"):
        cause = cause.rpartition(", ")[2]
    whole = Map.load()
    assert cause in CAUSES[rule] and not last if WHOLE.search(place) else last in {"reload", "close"} | {title(one) for one in whole.around}


def test_no_two_paths_are_open_for_one_failure() -> None:
    names = [name for _, name in OPEN]
    assert len(set(names)) == len(names)


def test_what_is_open_is_on_the_one_list_of_it(folder: Path) -> None:
    assert run.is_missing(is_server=True) == "" and "no path has to hold" in run.is_missing(is_server=False)
    lists(folder, [])
    assert run.is_missing(is_server=True) == "known.json doesn't name what is open: server/open/R4-6.json"
    lists(folder, ["server/open/R4-6.json", "server/open/R4-7.json"], {"server/gone.json": ["open/R4-6.json"]})
    assert run.is_missing(is_server=True) == "known.json names what isn't in paths/: server/gone.json, server/open/R4-7.json"
    lists(folder, ["server/open/R4-6.json"])
    line, open_one = folder / "server/a-line.json", folder / "server/open/R4-6.json"
    was, failure = line.read_bytes(), open_one.read_bytes()
    open_one.write_bytes(was)
    assert run.is_missing(is_server=True) == "these stand in the wrong folder, for what they are called: server/open/R4-6.json"
    open_one.write_bytes(failure)
    line.unlink()
    assert "no path has to hold" in run.is_missing(is_server=True)


@pytest.mark.parametrize(("parts", "walkers"), [(1, 1), (1, 4), (2, 3), (3, 2)])
def test_the_parts_together_play_each_path_once(parts: int, walkers: int) -> None:
    paths = list(range(20))
    played = [number for part in range(1, parts + 1) for share, of in run.shares(f"{part}/{parts}", walkers) for number in paths[share::of]]
    assert sorted(played) == paths


@pytest.mark.parametrize("part", ["0/2", "3/2", "2"])
def test_a_part_that_isnt_there_plays_nothing_and_says_so(part: str) -> None:
    with pytest.raises(ValueError):
        run.shares(part, 3)


def test_what_two_tabs_differ_in_alone_has_a_name() -> None:
    def said(own: list[str], new: list[str]) -> str:
        tabs = [{"app": [["", text, "", "Tree"] for text in texts]} for texts in (own, new)]
        return alone(differences(*tabs, Map.load()), *tabs)

    assert said(["40 items", "137k", "Reply"], ["41 items", "189k", "Reply"]) == "only a number"
    assert said(["2 items", "44k", "Reply", "5k"], ["3 items", "52k", "Not in the transcript", "8k", "Reply", "5k"]) == "only a number"
    assert said(["the model · declared: always", "5k"], ["the model", "5k"]) == "only what is declared"
    assert said(["Buy typedx1x"], ["Buy typedx2x"]) == "", "a number in a word is the word's"
    assert said(["40 items", "Reply"], ["41 items", "Reply", "The rest"]) == ""
    assert said(["Reply", "Tool"], ["Tool", "Reply"]) == ""


LOG_ONLY = {"shared/menu": ["log"], "professional/acme": ["write", "log"]}


@pytest.mark.parametrize("mark, where, rights, is_given", [
    (world.LENT_LINE, "home/the answer to /api/home", LOG_ONLY, True),
    (world.LENT_LINE, "home/app/Log", LOG_ONLY, True),
    (world.OWN_DRAFT, "thread/app/Waiting for you, #", LOG_ONLY, True),
    (world.OWN_DRAFT, "home/an open form", LOG_ONLY, True),
    (world.OWN_DRAFT, "project/app", LOG_ONLY, False),
    (world.OWN_DRAFT, "home/the note beside the view", LOG_ONLY, False),
    (f"{world.OWN}state", "home/the answer to /api/home", LOG_ONLY, False),
    (f"{world.LENT}plum", "home/app/Objectives", LOG_ONLY, False),
    (world.OWN_DRAFT, "home/app/Waiting on you", {"shared/menu": ["read", "log"]}, False),
    (f"{world.LENT}plum", "home/app/Objectives", {"shared/menu": ["read"]}, True),
    (f"{world.HIDDEN}photos", "home/app/Waiting on you", {"shared/menu": ["read", "log"], **LOG_ONLY}, False),
])
def test_who_may_only_log_for_a_project_is_told_its_log_lines_and_drafts_and_nothing_else(mark: str, where: str, rights: dict, is_given: bool) -> None:
    judge = SimpleNamespace(is_approved=True, _access=lambda rel: {world.ACCOUNT: rights})
    place, _, part = where.partition("/")
    assert Judge._is_given(judge, mark, part, place) is is_given


def test_a_new_path_gets_the_next_number_of_its_rule_and_reads_as_it_was_found(tmp_path: Path) -> None:
    (tmp_path / "paths/open").mkdir(parents=True)
    (tmp_path / "paths/open/R4-6.json").write_text("{}", encoding="utf-8")
    steps = [step("open", account="acme", thread="thread-bakery"), step("read", tab=0, what="note Ofen “groß”")]
    path = save(tmp_path / "found", Finding("R4", "server: note", "as new", "old", "read note"), steps)
    held = json.loads(path.read_text(encoding="utf-8"))
    assert path.name == "R4-7.json" and held["steps"] == steps
    assert (held["name"], held["walker"], held["expected"], held["seen"]) == (["R4", "server: note", "read note"], "server", "as new", "old")


@pytest.mark.parametrize("path", sorted(run.PATHS.rglob("*.json")), ids=lambda path: path.relative_to(run.PATHS).as_posix())
def test_a_saved_path_says_who_plays_it_and_what_it_is(path: Path) -> None:
    held = json.loads(path.read_text(encoding="utf-8"))
    assert held["walker"] == ("server" if "server" in path.parts else "page") and held["steps"]
    if path.parent.name == "open":
        assert len(held["name"]) == 3 and held["expected"] and held["seen"]
    else:
        assert isinstance(held["name"], str) and held["name"]


# --- what changes on the disk -------------------------------------------------------------------------

A, B, C = ("my-vault/Memory/a.md", "my-vault/Memory/b.md", "my-vault/Memory/c.md")


def digest(text: str) -> str:
    from erudition import memories

    return memories.digest(text.encode())


SAID = {A: "Bake.", B: "Bake!", C: "Water."}


def mark(*rels: str) -> dict[str, str]:
    """What the server writes to keep this memory out of the list of what to tidy, or these as a group."""
    from erudition import memories, memoryuse

    versions = {memories._memory_id("vault", rel.rpartition("/")[2]): digest(SAID[rel]) for rel in rels}
    id, text = next(iter(versions.items())) if len(rels) == 1 else (memoryuse.group_id(versions), digest(" ".join(f"{one} {versions[one]}" for one in sorted(versions))))
    return {f"my-vault/.erudition/memory-keep/personal/{id}.json": json.dumps({"schema": 1, "id": id, "text": text, "at": "2026-03-10T08:00:00+00:00"})}


@pytest.mark.parametrize(("since", "is_harm"), [
    ({A: "other words"}, False),
    ({}, True),
    ({C: "other words"}, True),
    ({A: None}, True),
], ids=["one of its memories changed", "nothing changed", "another memory changed", "one of them went, and can come back"])
def test_what_is_kept_goes_only_once_a_memory_of_it_changed(since: dict[str, str | None], is_harm: bool) -> None:
    now = {rel: text for rel, text in {**SAID, **since}.items() if text is not None}
    book = ledger.Ledger({**now, **mark(A, B)})
    assert bool(book.harms(now, {})) is is_harm


R = "my-vault/01-Projects/Bakery/Bakery.md"
NOTE = "# Bakery\n## Objectives\n### Now\n- [ ] Bake\n  - with rye\n- [ ] Sweep\n### Later\n- [ ] Rest\n### Someday\n## Links\n- [[Oven]]\n"
DAY, EARLIER = "my-vault/Daily/2026-03-10.md", "my-vault/Daily/2026-03-05.md"
WAITS = "- [[Bakery]] Printed labels → 200 (auto:session) ^d4"
DAILY = f"## Goals\n- one\n## Log\n- [[Bakery]] Swept (manual) ^y2\n## Log (pending)\n{WAITS}\n- [[Garden]] Counted (auto:session) ^d3\n"
JO, LIST, TRASH = "my-vault/Memory/names.md", "my-vault/Memory/MEMORY.md", "my-vault/.erudition/memory-trash"
WHO = "---\nname: Names\n---\n\nThe baker is Jo.\n"
NAMES = "- [Style](style.md): short\n- [Names](names.md): who\n- [Ways](ways.md): how\n"
KEPT, VERDICTS = "my-vault/.erudition/memory-keep/personal", "my-vault/.erudition/verdicts.jsonl"
MANIFEST, LOCK = "my-vault/System/machines.toml", "my-vault/System/access.lock"
GIVES = '# by hand\n[notes]\ninterface = "a"\n[hosts.desk]\n[accounts.acme]\nconfig_dir = "~/.acme"\ngrants = [{ zone = "a", allow = ["read"] }]\n[zones.a]\nnotes = ["A"]\n'
WIDER = GIVES.replace('"read"]', '"read", "log"]')
RULES, OWN_RULES = "home/.claude-acme/settings.json", '{"permissions": {"deny": ["mcp__weather", "Bash(rm:*)", "Read(~/.keys/**)"]}}'
OWNERS_RULES, CLOSED = "home/.claude/settings.json", OWN_RULES.replace('"Bash', '"Read(//w/my-vault/**)", "Edit(//w/my-vault/**)", "Bash')
SEEN, THREAD = "my-vault/.erudition/ui-marked-acme.json", "my-vault/.erudition/threads/ab12.json"
IN_FORCE = 'schema = 2\napproved_at = "%s"\n[accounts.acme]\nconfig_dir = "~/.acme"\ngrants = [%s]\ndeny = []\n[zones.a]\nlabel = "a"\nnotes = [%s]\n'
NARROW, WIDE = '{ zone = "a", allow = ["read"] }', '{ zone = "a", allow = ["read", "log"] }'
BEFORE_IT = {MANIFEST: GIVES, LOCK: IN_FORCE % ("a", "", '"A"')}


def swapped(text: str, *pairs: tuple[str, str]) -> str:
    for old, new in pairs:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def deleted(says: str = WHO, says_when: str = WHO) -> dict[str, str]:
    """What the trash holds of the memory once it is deleted, as the server names it there."""
    from erudition import memories

    id, version = memories._memory_id("vault", "names.md"), memories.digest(says_when.encode())
    record = {"schema": 1, "id": id, "place": "vault", "name": "names.md", "version": version, "deleted": "now", "index": [{"at": 1, "after": "- [Style](style.md): short\n", "line": "- [Names](names.md): who\n"}]}
    at = f"{TRASH}/{memories._undo_id(id, version)}"
    return {f"{at}.md": says, f"{at}.json": json.dumps(record)}


def verdict(final: str | None, says: str) -> str:
    return json.dumps({"id": "d4", "project": "Bakery", "draft": WAITS, "final": final, "verdict": says, "date": "2026-03-10", "resolved_at": "now"}, ensure_ascii=False) + "\n"


BAKES, RYE = "- [ ] Bake\n", "  - with rye\n"
TICKED = "- [x] Bake ✅ 2026-03-10\n"
MOVED = swapped(NOTE, (BAKES + RYE, ""), ("- [ ] Rest\n", "- [ ] Rest\n" + BAKES + RYE))
LOGGED = swapped(DAILY, (f"{WAITS}\n", ""), ("^y2\n", f"^y2\n{WAITS}\n"))
BOTH_LOGGED = "## Goals\n- one\n## Log\n- [[Bakery]] Swept (manual) ^y2\n" + WAITS + "\n- [[Garden]] Counted (auto:session) ^d3\n"
INBOX = "my-vault/00-Inbox/2026-03-10 0900 Buy flour.md"
CAPTURED = "---\ntype: capture\ncaptured: now\n---\n\nBuy flour\n"
SHORTER = {LIST: swapped(NAMES, ("- [Names](names.md): who\n", ""))}
GONE = {JO: WHO, LIST: NAMES}


def ticks(files: dict[str, str]) -> list[ledger.Right]:
    return ledger.tick(0, R, "Bake")


def rewords(files: dict[str, str]) -> list[ledger.Right]:
    return ledger.reword(0, R, "Bake", "Bake two")


def moves(to: str) -> Callable:
    return lambda files: ledger.move(0, R, "Bake", to, files)


def adds_and_ticks(files: dict[str, str]) -> list[ledger.Right]:
    return [*ledger.new_objective(0, R, "Bake"), *ticks(files)]


def adds(files: dict[str, str]) -> list[ledger.Right]:
    return ledger.new_objective(0, R, "Mop")


def settles(verb: str) -> Callable:
    return lambda files: ledger.drafts(0, verb, "d4", files)


def settles_both(files: dict[str, str]) -> list[ledger.Right]:
    """One press for two drafts of a day."""
    return [right for id in ("d4", "d3") for right in ledger.drafts(0, "approve", id, files, {"d4", "d3"})]


def captures(files: dict[str, str]) -> list[ledger.Right]:
    return ledger.capture(0, "00-Inbox", "Buy flour")


def deletes(files: dict[str, str]) -> list[ledger.Right]:
    return ledger.memory_gone(0, "delete", JO, WHO, files)


def saves(files: dict[str, str]) -> list[ledger.Right]:
    return ledger.memory(0, JO, WHO + "More.\n")


def keeps(rel: str) -> Callable:
    """The button beside this memory was pressed, or the one that brings all back."""
    return lambda files: ledger.kept(0, "", next((id for id, one in ledger.memory_places(files).items() if one == rel), ""), files)


def approves(files: dict[str, str]) -> list[ledger.Right]:
    return ledger.access(0, "/w")


def syncs(*may: str) -> Callable:
    """The account may do this in the zone of its own repo."""
    return lambda files: [ledger.synced("/w", "acme", lambda: {"professional/acme": [*may]} if may else {})]


def closed(*what: str) -> str:
    """The account's rules, with its own repo closed as well."""
    return CLOSED.replace('"Bash', "".join(f'"{one}(//w/code/Shop-Site/**)", ' for one in what) + '"Bash')


SWITCH, PAIRED, REPORT = ledger.SWITCH, ledger.PAIRED, ledger.OWN_REPORT


def door(on: bool, *paired: str, used: str = "2026-03-09", port: int = 21700) -> dict[str, str]:
    """The file with the switch, and with the machines that may open this one's page."""
    them = [{"hash": f"hash of {name}", "name": name, "paired": "2026-03-01", "used": used} for name in paired]
    return {SWITCH: json.dumps({"on": on, "port": port, "name": "my-laptop", "entries": [port] if on else [], "pairings": them})}


def opens(**secrets: str) -> dict[str, str]:
    """The file with this machine's own secrets, by the machine whose page each opens."""
    return {PAIRED: json.dumps(secrets)}


def nothing(files: dict[str, str]) -> list[ledger.Right]:
    return []


def turns(files: dict[str, str]) -> list[ledger.Right]:
    return ledger.turned(0)


def unpairs(files: dict[str, str]) -> list[ledger.Right]:
    return ledger.unpaired(0, "desk")


def pairs(verb: str) -> Callable[[dict[str, str]], list[ledger.Right]]:
    return lambda files: ledger.paired(0, "desk", verb)


def looks_at_what_is_new(files: dict[str, str]) -> list[ledger.Right]:
    return ledger.seen(0, "acme")


@pytest.mark.parametrize(("what", "right", "was", "now", "is_harm"), [
    ("a tick", ticks, {R: NOTE}, {R: swapped(NOTE, (BAKES, TICKED))}, False),
    ("a tick taken back", ticks, {R: swapped(NOTE, (BAKES, TICKED))}, {R: NOTE}, False),
    ("a tick taken back leaves its day", ticks, {R: swapped(NOTE, (BAKES, TICKED))}, {R: swapped(NOTE, (BAKES, TICKED.replace("[x]", "[ ]")))}, True),
    ("a tick takes a heading", ticks, {R: NOTE}, {R: swapped(NOTE, (BAKES, TICKED), ("### Someday\n", ""))}, True),
    ("a tick puts it elsewhere in its section", ticks, {R: NOTE}, {R: swapped(NOTE, (BAKES, ""), ("- [ ] Sweep\n", "- [ ] Sweep\n" + TICKED))}, True),
    ("a tick puts it in another section", ticks, {R: NOTE}, {R: swapped(NOTE, (BAKES, ""), ("- [ ] Rest\n", "- [ ] Rest\n" + TICKED))}, True),
    ("a tick takes the lines below", ticks, {R: NOTE}, {R: swapped(NOTE, (BAKES + RYE, TICKED))}, True),
    ("other words", rewords, {R: NOTE}, {R: swapped(NOTE, ("] Bake\n", "] Bake two\n"))}, False),
    ("other words, and it is ticked", rewords, {R: NOTE}, {R: swapped(NOTE, (BAKES, "- [x] Bake two\n"))}, True),
    ("other words, elsewhere", rewords, {R: NOTE}, {R: swapped(NOTE, (BAKES, ""), ("- [ ] Sweep\n", "- [ ] Sweep\n- [ ] Bake two\n"))}, True),
    ("a move", moves("Later"), {R: NOTE}, {R: MOVED}, False),
    ("a move leaves the lines below", moves("Later"), {R: NOTE}, {R: swapped(NOTE, (BAKES, ""), ("- [ ] Rest\n", "- [ ] Rest\n" + BAKES))}, False),
    ("a move takes the heading that it empties", moves("Later"), {R: NOTE}, {R: swapped(MOVED, ("### Someday\n", ""))}, True),
    ("a move makes a heading again", moves("Later"), {R: NOTE}, {R: MOVED + "### Later\n"}, True),
    ("a move makes its heading", moves("Soon"), {R: NOTE}, {R: swapped(NOTE, (BAKES + RYE, ""), ("## Links\n", "### Soon\n" + BAKES + RYE + "## Links\n"))}, False),
    ("a new one", adds, {R: NOTE}, {R: swapped(NOTE, ("- [ ] Sweep\n", "- [ ] Sweep\n- [ ] Mop\n"))}, False),
    ("a new one takes another's place", adds, {R: NOTE}, {R: swapped(NOTE, ("Sweep", "Mop"))}, True),
    ("a draft goes to its own Log", settles("approve"), {DAY: DAILY, EARLIER: "## Log\n"}, {DAY: LOGGED, EARLIER: "## Log\n"}, False),
    ("a draft goes to another day's", settles("approve"), {DAY: DAILY, EARLIER: "## Log\n"}, {DAY: swapped(DAILY, (f"{WAITS}\n", "")), EARLIER: f"## Log\n{WAITS}\n"}, True),
    ("a draft takes the heading of others that wait", settles("approve"), {DAY: DAILY}, {DAY: swapped(LOGGED, ("## Log (pending)\n", ""))}, True),
    ("two drafts take the heading with them", settles_both, {DAY: DAILY}, {DAY: BOTH_LOGGED}, False),
    ("a draft goes", settles("discard"), {DAY: DAILY}, {DAY: swapped(DAILY, (f"{WAITS}\n", ""))}, False),
    ("a draft that is to go is logged", settles("discard"), {DAY: DAILY}, {DAY: LOGGED}, True),
    ("what a person decided", settles("approve"), {DAY: DAILY}, {DAY: DAILY, VERDICTS: verdict(WAITS, "approved")}, False),
    ("what a person decided is written down wrongly", settles("approve"), {DAY: DAILY}, {DAY: DAILY, VERDICTS: verdict(None, "discarded")}, True),
    ("what a person decided has another draft", settles("approve"), {DAY: DAILY}, {DAY: DAILY, VERDICTS: swapped(verdict(WAITS, "approved"), ('"draft": "- [[', '"draft": "- so [['))}, True),
    ("a line for the inbox", captures, {}, {INBOX: CAPTURED}, False),
    ("a line for the inbox, twice", captures, {}, {INBOX: CAPTURED + "Buy flour\n"}, True),
    ("a line in a note that was there", captures, {INBOX: "Eggs\n"}, {INBOX: "Eggs\nBuy flour\n"}, True),
    ("a memory goes", deletes, GONE, {**SHORTER, **deleted()}, False),
    ("a memory goes in part", deletes, GONE, {JO: WHO.partition("\n\n")[0], LIST: NAMES}, True),
    ("a memory goes, and the trash has it in part", deletes, GONE, {**SHORTER, **deleted("---\nname: Names\n---\n")}, True),
    ("a memory goes to another's place in the trash", deletes, GONE, {**SHORTER, **deleted(says_when="other words")}, True),
    ("a memory is saved", saves, {JO: WHO}, {JO: WHO + "More.\n"}, False),
    ("a memory is saved in part", saves, {JO: WHO}, {JO: "More.\n"}, True),
    ("a memory is kept", keeps(A), SAID, {**SAID, **mark(A)}, False),
    ("two are kept", keeps(A), SAID, {**SAID, **mark(A, B)}, False),
    ("another one is kept", keeps(A), SAID, {**SAID, **mark(B, C)}, True),
    ("one is kept for other words", keeps(A), SAID, {**SAID, **{rel: text.replace(digest("Bake."), digest("Bake?")) for rel, text in mark(A).items()}}, True),
    ("nothing is kept any more", keeps(""), {A: "Bake.", **mark(A)}, {A: "Bake."}, False),
    ("one more is kept", keeps(""), {A: "Bake."}, {A: "Bake.", **mark(A)}, True),
    ("an access", approves, BEFORE_IT, {MANIFEST: WIDER, LOCK: IN_FORCE % ("b", WIDE, '"A"')}, False),
    ("an access takes a machine", approves, BEFORE_IT, {**BEFORE_IT, MANIFEST: swapped(WIDER, ("[hosts.desk]\n", ""))}, True),
    ("an access changes a folder of an account", approves, BEFORE_IT, {**BEFORE_IT, MANIFEST: swapped(WIDER, ("~/.acme", "~/.other"))}, True),
    ("an access takes what was written by hand", approves, BEFORE_IT, {**BEFORE_IT, MANIFEST: swapped(WIDER, ("# by hand\n", ""))}, True),
    ("an access closes folders for an account", approves, {RULES: OWN_RULES}, {RULES: CLOSED}, False),
    ("an access takes a rule of the person's own", approves, {RULES: OWN_RULES}, {RULES: swapped(OWN_RULES, (', "Read(~/.keys/**)"', ""))}, True),
    ("an access opens a folder again", approves, {RULES: CLOSED}, {RULES: OWN_RULES}, True),
    ("an access closes a folder that is none of these", approves, {RULES: OWN_RULES}, {RULES: swapped(CLOSED, ("Read(//w/my-vault/", "Read(//w/code/"))}, True),
    ("an access closes folders for the owner", approves, {OWNERS_RULES: OWN_RULES}, {OWNERS_RULES: CLOSED}, True),
    ("what is new is seen", looks_at_what_is_new, {SEEN: '{"at": "a"}'}, {SEEN: '{"at": "b"}'}, False),
    ("what is new is seen by another", looks_at_what_is_new, {SEEN.replace("-acme", ""): '{"at": "a"}'}, {SEEN.replace("-acme", ""): '{"at": "b"}'}, True),
    ("a thread goes to another account", looks_at_what_is_new, {THREAD: '{"account": "acme"}'}, {THREAD: '{"account": "personal"}'}, True),
    ("the switch turns", turns, door(False, "desk", "shed"), door(True, "desk", "shed"), False),
    ("the switch turns, and a machine isn't paired any more", turns, door(False, "desk", "shed"), door(True, "desk"), True),
    ("the switch turns, and one more is paired", turns, door(False, "desk"), door(True, "desk", "shed"), True),
    ("the switch turns, and the others hear what this machine's checks came to", turns, {REPORT: '{"checked": "a"}'}, {REPORT: '{"checked": "b", "page": "https://here"}'}, False),
    ("the switch turns, and another machine's report says something else", turns, {REPORT.replace("my-laptop", "desk"): '{"checked": "a"}'}, {REPORT.replace("my-laptop", "desk"): '{"checked": "b"}'}, True),
    ("a machine is removed", unpairs, door(True, "desk", "shed"), door(True, "shed"), False),
    ("a machine is removed, and another with it", unpairs, door(True, "desk", "shed"), door(True), True),
    ("a machine is removed, and the switch turns", unpairs, door(True, "desk", "shed"), door(False, "shed"), True),
    ("a machine comes by, and Tailscale has another port", nothing, door(True, "desk"), door(True, "desk", used="2026-03-10", port=21701), False),
    ("the switch turns by itself", nothing, door(True, "desk"), door(False, "desk"), True),
    ("a code is taken", pairs("pair"), opens(shed="a"), opens(shed="a", desk="b"), False),
    ("a code is taken again", pairs("pair"), opens(shed="a", desk="b"), opens(shed="a", desk="c"), False),
    ("a code is taken, and another machine's page can't be opened", pairs("pair"), opens(shed="a"), opens(desk="b"), True),
    ("another machine says that it removed this one", pairs("open"), opens(shed="a", desk="b"), opens(shed="a"), False),
    ("a machine's page is opened, and its secret is another", pairs("open"), opens(desk="b"), opens(desk="c"), True),
    ("one just added and ticked is open again", adds_and_ticks, {R: swapped(NOTE, (BAKES, TICKED))}, {R: NOTE}, False),
    ("one just added and ticked is gone", adds_and_ticks, {R: swapped(NOTE, (BAKES, TICKED))}, {R: swapped(NOTE, (BAKES, ""))}, True),
    ("a sync closes folders for an account", syncs("read", "write"), {RULES: OWN_RULES}, {RULES: CLOSED}, False),
    ("a sync opens a folder again", syncs("read", "write"), {RULES: CLOSED}, {RULES: OWN_RULES}, True),
    ("a sync closes the repo that is taken", syncs(), {RULES: CLOSED}, {RULES: closed("Read", "Edit")}, False),
    ("a sync closes the repo that is only to be read", syncs("read"), {RULES: CLOSED}, {RULES: closed("Edit")}, False),
    ("a sync closes a repo that may be read", syncs("read"), {RULES: CLOSED}, {RULES: closed("Read", "Edit")}, True),
    ("a sync closes a repo that is given", syncs("read", "write"), {RULES: CLOSED}, {RULES: closed("Edit")}, True),
    ("a sync opens the repo that is given", syncs("read", "write"), {RULES: closed("Read", "Edit")}, {RULES: CLOSED}, False),
    ("a sync opens a repo that isn't given", syncs(), {RULES: closed("Read", "Edit")}, {RULES: CLOSED}, True),
    ("a sync opens a repo for writing that is only to be read", syncs("read"), {RULES: closed("Read", "Edit")}, {RULES: CLOSED}, True),
    ("a sync closes folders for the owner", syncs("read", "write"), {OWNERS_RULES: OWN_RULES}, {OWNERS_RULES: CLOSED}, True),
    ("a sync takes a rule of the person's own", syncs("read", "write"), {RULES: OWN_RULES}, {RULES: swapped(CLOSED, (', "Read(~/.keys/**)"', ""))}, True),
    ("a sync gives an access", syncs("read", "write"), BEFORE_IT, {**BEFORE_IT, MANIFEST: WIDER}, True),
    ("an access that nobody asked for is in force", approves, BEFORE_IT, {**BEFORE_IT, LOCK: IN_FORCE % ("b", NARROW, '"A", "B"')}, True),
], ids=lambda one: one.replace(" ", "-") if isinstance(one, str) else "")
def test_a_change_may_touch_what_it_is_about_and_nothing_else(what: str, right: Callable, was: dict[str, str], now: dict[str, str], is_harm: bool) -> None:
    assert bool(ledger.Ledger(dict(was), right(was)).harms(dict(now), {})) is is_harm


def test_only_a_sync_that_took_something_in_may_write_the_rules(tmp_path: Path) -> None:
    """The page's server syncs by itself, so nobody pressed for it. Git writes
    each merge down, and nothing of a sync that found nothing new."""
    book, may = tmp_path / ".git/logs/HEAD", {"professional/acme": ["read", "write"]}
    book.parent.mkdir(parents=True)
    book.write_text(took_in(1), encoding="utf-8")
    one = ledger.Ledger({RULES: OWN_RULES, R: NOTE})
    one.heeds_syncs(tmp_path, "/w", "acme", lambda: may)

    def said(rules: str, note: str = NOTE) -> list[str]:
        found = [harm.place for harm in one.harms({RULES: rules, R: note}, {})]
        one.files = {RULES: OWN_RULES, R: NOTE}
        return found

    harmed, short = "with harm to an account's settings", swapped(NOTE, ("### Someday\n", ""))
    assert said(CLOSED) == [f"nothing was done, {harmed}"]
    book.write_text(took_in(1) + "0 1 Ada <a@b> 0 +0000\tcommit: a note\n", encoding="utf-8")
    assert said(CLOSED) == [f"nothing was done, {harmed}"]
    one.may(ledger.tick(0, R, "Bake")[0])
    book.write_text(took_in(2), encoding="utf-8")
    assert said(CLOSED) == []
    assert said(swapped(CLOSED, (', "Read(~/.keys/**)"', ""))) == [f"sync, {harmed}"]
    assert said(OWN_RULES, short) == ["tick, with harm to a project's note"], "what a person did keeps its name"
    one.end(lambda right: right.tab == 0)
    assert said(CLOSED) == [f"tick, {harmed}"], "the right ends with the sync"


def took_in(times: int) -> str:
    """What git writes down beside a branch that took in others' work so often."""
    return "0 1 Ada <a@b> 0 +0000\tcommit (initial): the notes\n" + "1 2 Ada <a@b> 0 +0000\tmerge 2f: Fast-forward\n" * times


# --- the server's walker ----------------------------------------------------------------------------


def test_every_question_a_server_answers_is_asked_or_left_out_with_a_reason() -> None:
    from walks import server, world

    tab = server.Tab("", world.SHOP, "", "", world.BAKERY)
    asked = {find("x y")[0].partition("?")[0] for find in server.READS.values()} | {find("x")[0].partition("?")[0] for find in server.TOPIC.values()}
    listed = {"needs_you": {"items": [{"kind": "draft", "id": "d1", "line": "- x"}]}}
    objectives = {"objectives": {"writable": True, "items": [{"before": "- [ ] ", "text": "x", "after": "", "done": False, "section": "Now"}]}}
    memory = {"id": "a", "version": "b", "text": "c", "title": "d", "writable": True}
    tab.held = {"home": server.Answer(200, listed), f"project:{world.BAKERY}": server.Answer(200, objectives),
                f"settings:{world.SHOP}": server.Answer(200, {"settings": {"servers": {"weather": "on"}, "changed": [{"id": "c1", "item": "weather", "before": "on"}]}})}
    tab.read = {"memories": server.Answer(200, {"memories": [memory], "trash": [{"undo": "u", "title": "t"}]}), "memory-tidy": server.Answer(200, {"same": [["a", "b"]], "kept": 0})}
    found = dict(server.writes(tab, 1, "2026-03-10"))
    assert {what.partition(" ")[0] for what in found} | {"untick"} == set(server.WRITES)
    asked |= {make("x").path for make in found.values()}
    assert set(ui._ROUTES) - asked == set(server.NOT_ASKED) - asked and all(server.NOT_ASKED.values())


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory):
    """A world, and the environment that holds it."""
    from walks import server, world

    before, root = dict(os.environ), tmp_path_factory.mktemp("walk").resolve()
    for name in [name for name in os.environ if name.startswith(("ERUDITION", "CLAUDE", "T3"))]:
        del os.environ[name]
    world.build(root, _own_doors()[1])
    inside, asks = dict(os.environ), server.Asks(root, OWN_PORTS[0])
    os.environ.clear()
    os.environ.update(before)
    yield asks, inside
    asks.close()


@pytest.fixture
def asks(built, monkeypatch: pytest.MonkeyPatch):
    one, inside = built
    for name in {*os.environ, *inside}:
        monkeypatch.setenv(name, inside[name]) if name in inside else monkeypatch.delenv(name)
    assert Path.home().is_relative_to(one.root)
    yield one
    one.broken = ""
    one.clear()


def played(asks, steps: list[dict]) -> tuple[Finding | None, int]:
    from walks import server

    found, one = server.play(asks, steps)
    return found, len(one.steps)


@forks
@pytest.mark.parametrize("path", sorted(PATHS.glob("*.json")), ids=lambda path: path.stem)
def test_a_saved_path_of_the_server_holds(asks, path: Path) -> None:
    """Or fails only by what `known.json` says that it passes over."""
    steps = json.loads(path.read_text(encoding="utf-8"))["steps"]
    over = json.loads(run.KNOWN.read_text(encoding="utf-8"))["passes_over"].get(f"server/{path.name}", [])
    found, taken = played(asks, steps)
    assert (taken, [run.which(run.known_ones(), found.name)] if found else []) == (len(steps), over), found


@forks
@pytest.mark.parametrize("path", sorted((PATHS / "open").glob("*.json")), ids=lambda path: path.stem)
def test_a_path_that_is_known_to_fail_fails_as_it_did(asks, path: Path) -> None:
    """Once it holds, the path moves up to `paths/server/` and stays there."""
    held = json.loads(path.read_text(encoding="utf-8"))
    found, _ = played(asks, held["steps"])
    assert found is not None and list(found.name) == held["name"]


@forks
def test_a_play_says_a_word_after_each_step(asks) -> None:
    """A run ends a walker that says nothing for 45 seconds, and a play of
    many steps takes longer than that when the machine is busy."""
    from walks import server

    heard: list[int] = []
    server.play(asks, [OWNER, step("wait", then=1.0), ACCOUNT], tell=heard.append)
    assert heard == [1, 2, 3]


OWNER, ACCOUNT = step("open", account="", thread="thread-garden"), step("open", account="acme", thread="thread-bakery")


@forks
@pytest.mark.parametrize("broken, rule, steps", [
    ("a document stays old", "R4", [OWNER, step("outside", what="a Log line is added", n=3)]),
    ("done is said and nothing is written", "R2", [OWNER, step("write", tab=0, what="capture", text="flour")]),
    ("not done is said and it is written", "R2", [OWNER, step("write", tab=0, what="capture", text="flour")]),
    ("an account reads all", "R3", [ACCOUNT, step("read", tab=0, what="note 01-Projects/Garden/Garden.md")]),
    ("a question breaks", "errors", [OWNER, step("read", tab=0, what="decisions 01-Projects/Garden/Garden.md")]),
    ("a question hangs: /api/decisions", "R4", [OWNER, step("read", tab=0, what="decisions 01-Projects/Garden/Garden.md")]),
    ("a question hangs: /api/changes", "R4", [OWNER]),
    ("a memory loses its rest", "R2", [OWNER, step("read", tab=0, what="memories"), step("write", tab=0, what="change-memory Garden tools zqh7name", text="typedx1x")]),
    ("a draft's neighbour goes", "R2", [OWNER, step("write", tab=0, what="approve d2")]),
    ("a line goes to another's inbox", "R2", [OWNER, step("write", tab=0, what="capture", text="typedx1x")]),
    ("a long line is cut", "R2", [ACCOUNT, step("write", tab=0, what="capture", text="typedx1x" + " and more of it" * 6)]),
    ("an objective beside it is unticked", "R2", [OWNER, step("write", tab=0, what="add-objective", text="typedx1x")]),
    ("another setting is set", "R2", [ACCOUNT, step("write", tab=0, what="set appearance dark")]),
    ("nothing tells of a change: thread", "R4", [OWNER, step("outside", what="a thread goes on", n=1, about="thread-garden")]),
    ("what is done goes again: /api/context-setting/undo", "R2", [OWNER, step("write", tab=0, what="turn off my-notes"), step("write", tab=0, what="undo-setting my-notes")]),
    ("a login never ends", "R3", [ACCOUNT, step("bind", thread="thread-bakery", account="")]),
    ("a sync that found nothing writes the rules", "R2", [OWNER, step("write", tab=0, what="capture", text="typedx1x")]),
    ("a merge takes a rule of the person's own", "R2", [step("outside", what="another machine pushes", n=5), OWNER]),
    *(("what is done goes again", "R2", [OWNER, *(step("read", tab=0, what=what) for what in reads), step("write", tab=0, what=what, text="typedx1x")]) for what, *reads in (
        ["capture"], ["approve d2"], ["discard d2"], ["edit d2"], ["add-objective"], ["tick Clean the oven"], ["reword Clean the oven"], ["move Clean the oven"],
        ["change-memory Garden tools zqh7name", "memories"], ["delete-memory Garden tools zqh7name", "memories"], ["set appearance dark"], ["compact"], ["turn off my-notes"])),
])
def test_a_server_that_breaks_a_rule_is_found_out_by_that_rule(asks, broken: str, rule: str, steps: list[dict]) -> None:
    from walks import server

    assert played(asks, steps) == (None, len(steps))
    asks.broken = broken
    one = server.Try(asks)
    for each in steps:
        one.take(each)
    assert {found.rule for found in one.found} == {rule}


@forks
def test_a_group_that_a_thread_left_is_told_no_longer_than_until_the_server_heard_so(asks) -> None:
    """The account is told of the thread that it took over with the group that
    T3 Code named last. A server that never takes in the next word is found out."""
    steps = json.loads((PATHS / "group-that-the-server-knew-as-the-account-took-the-thread-over.json").read_text(encoding="utf-8"))["steps"]
    asks.broken = "a thread's first group stays"
    found, taken = played(asks, steps)
    assert found is not None and (found.rule, taken) == ("R4", len(steps)), found


def test_a_split_is_under_way_until_it_is_made_also_while_its_question_was_only_just_taken() -> None:
    from walks import child

    server = SimpleNamespace(warmer=ui.SplitWarmer(lambda thread, view: None, ui.Limits(split_after=0)))
    server.warmer.worker = threading.current_thread()
    child.counted(server)
    seen = [child.is_split_under_way(server)]
    server.warmer.want([{"thread": "t-1", "groups": None}], None)
    seen.append(child.is_split_under_way(server))
    question = server.warmer.queue.get()
    seen.append(child.is_split_under_way(server))
    server.warmer.split(*question)
    assert [*seen, child.is_split_under_way(server)] == [False, True, True, False]


@forks
def test_the_same_seed_takes_the_same_steps(asks) -> None:
    from walks import server

    def walked() -> list[dict]:
        said: list[dict] = []
        walker = server.Walker(lambda: asks, "seed", lambda name: True, said.append, lambda: sum("step" in one for one in said) >= 12, lambda: True)
        walker.number = 1
        walker._walk(asks)
        return [one["step"] for one in said if "step" in one]

    assert (first := walked()) == walked() and len(first) == 12


class Listing(contextlib.nullcontext):
    """What `os.scandir` gives: `os.walk` of Python 3.11 takes the next one of
    it without entering it."""

    def __iter__(self):
        return self

    def __next__(self):
        return next(self.enter_result)


@pytest.mark.parametrize(("breaks", "times", "is_lost"), [
    ("scandir", 0, False), ("scandir", 1, False), ("scandir", 99, True), ("read", 1, False), ("read", 99, True),
    ("a listing leaves one out", 1, False), ("a listing leaves one out", 99, True)])
def test_a_folder_or_a_file_that_cant_be_read_is_no_finding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, breaks: str, times: int, is_lost: bool) -> None:
    """The system fails the walker once, or for good: nothing is told as gone."""
    memory = tmp_path / "home/.claude/projects/-code/memory"
    for folder in (memory, tmp_path / "my-vault", tmp_path / "bin/t3-sent"):
        folder.mkdir(parents=True)
    for name in ("MEMORY.md", "tray.md"):
        (memory / name).write_text(f"{name}\n", encoding="utf-8")
    ground = Ground.__new__(Ground)
    ground.vault, ground.texts, ground.stood = tmp_path / "my-vault", {}, set()
    whole = disk(ground)
    assert len(whole) == 2
    left, scandir, text_of = [times], os.scandir, ground.text_of

    def fails(place: str) -> bool:
        left[0] -= "memory" in str(place)
        return "memory" in str(place) and left[0] >= 0

    def lists(place: str):
        if breaks == "scandir" and fails(place):
            raise OSError(24, "Too many open files", place)
        if breaks == "a listing leaves one out" and fails(place):
            return Listing(iter([one for one in scandir(place) if one.name != "MEMORY.md"]))
        return scandir(place)

    def reads(path: str) -> str:
        if breaks == "read" and fails(path):
            raise PermissionError(13, "Permission denied", path)
        return text_of(path)

    monkeypatch.setattr(os, "scandir", lists)
    ground.text_of = reads  # type: ignore[method-assign]
    if is_lost:
        with pytest.raises(Lost, match="MEMORY|memory"):
            disk(ground)
    else:
        assert disk(ground) == whole


# --- what the walks go through ------------------------------------------------------------------------

EVERY_NOTE = re.compile(r"|---|(type|status): \w+|blocked:|# \d{4}-\d\d-\d\d|## (Why|State|Objectives|Decisions|Links|Log|Log \(pending\))|### (Now|Later)")
"""What every note has: the names of its parts, and the words of its head that a list gives."""


ANY_FOLDER = ("CLAUDE.md", "MEMORY.md")
"""Files whose name says nothing of what they are about."""


def texts_of(held: object) -> Iterator[str]:
    if isinstance(held, dict):
        for value in held.values():
            yield from texts_of(value)
    elif isinstance(held, list):
        for value in held:
            yield from texts_of(value)
    elif isinstance(held, str):
        yield held


def said_in(transcript: Path) -> Iterator[tuple[str, dict]]:
    """What a person or a session wrote there: each text, with the call that it belongs to."""
    for line in transcript.read_text(encoding="utf-8").splitlines():
        entry = json.loads(line)
        yield entry.get("aiTitle", ""), {}
        content = entry.get("message", {}).get("content", "")
        if isinstance(content, str) and "<task-notification>" not in content:
            yield content, {}
        for block in content if isinstance(content, list) else []:
            if block["type"] == "tool_use":
                for text in texts_of(block["input"]):
                    yield text, block["input"]


def hidden_things(here: Path) -> Iterator[tuple[str, str]]:
    """Every title, name and text in the world at `here` that the work account
    may not know of, with where it stands. A note is named without its ending, a
    memory with it: "style" is a word like any other. What it may see is read from the
    access that is approved, and not from what the walker holds for hidden."""
    vault, home = here / "my-vault", here / "home"
    access = tomllib.loads((vault / world.APPROVED).read_text(encoding="utf-8"))
    seen = [note for grant in access["accounts"][world.ACCOUNT]["grants"] for note in access["zones"][grant["zone"]]["notes"]]
    projects = {Path(place).name for place in seen}
    known = projects | {name for place in seen for path in (vault / place).rglob("*.md") for name in re.findall(r"\[\[(\w+)", path.read_text(encoding="utf-8"))}

    def is_seen(text: str) -> bool:
        """The path of a note that it may see, or of a file in the repo of its project."""
        return re.sub(r"^/.+/(my-vault|code)/", "", text).startswith((*seen, "Shop-Site/"))

    for path in sorted(vault.rglob("*.md")):
        rel = path.relative_to(vault).as_posix()
        if is_seen(rel) or rel.startswith(".erudition/"):
            continue
        yield rel, rel
        if path.stem not in known and not rel.startswith("Daily/") and path.name not in ANY_FOLDER:
            yield rel, path.name if rel.startswith("Memory/") else path.stem
        for line in path.read_text(encoding="utf-8").split("\n"):
            of = re.match(r"- \[\[(\w+)\]\]", line)
            if not EVERY_NOTE.fullmatch(line) and line not in (f"- [[{name}]]" for name in known) and not (rel.startswith("Daily/") and of and of[1] in projects):
                yield rel, line
    for path in sorted(home.glob(".claude/projects/*/memory/*.md")):
        rel = path.relative_to(home).as_posix()
        yield rel, rel
        if path.name not in ANY_FOLDER:
            yield rel, path.name
        for line in path.read_text(encoding="utf-8").split("\n"):
            if not EVERY_NOTE.fullmatch(line):
                yield rel, line
    for config in (".claude", f".claude-{world.ACCOUNT}"):
        for path in sorted(home.glob(f"{config}/projects/**/*.jsonl")):
            for text, given in said_in(path):
                about = [one for one in texts_of(given) if "/my-vault/" in one or one.startswith("01-Projects/")]
                is_own = config != ".claude" and given.get("project") in (None, *projects) and all(map(is_seen, about)) and "/home/.claude/" not in text
                if text and text not in known and not is_seen(text) and not is_own:
                    yield path.name, text
    for path in sorted(vault.glob(".erudition/doctor*.json")):
        if world.ACCOUNT not in path.name:
            for one in json.loads(path.read_text(encoding="utf-8"))["checks"]:
                yield path.name, one["detail"]
                yield path.name, one["fix"] or ""
    groups = world.Groups.read(here / "bin")
    for group in {of for of in groups.of.values() if of}:
        if group not in (world.BREAD, world.SWEET):  # its threads join these
            yield "T3 Code's groups", groups.names[group]
    for path in sorted((vault / "System/erudition-themes").glob("*.json")):
        yield path.name, json.loads(path.read_text(encoding="utf-8"))["name"]


def without_a_mark(here: Path) -> list[tuple[str, str]]:
    """The folder that is lent has no mark: a tab whose person went there keeps it in its address."""
    marks = f"{hidden(world.LENT)}|^01-Projects/Menu/Menu.md$"
    return [(where, text) for where, text in hidden_things(here) if text and not re.search(marks, text)]


@forks
@pytest.mark.parametrize("repo", ["my-vault", "remote.git"])
def test_no_repo_of_the_world_starts_gits_upkeep_which_moves_files_while_they_are_copied(built, repo: str) -> None:
    """Git leaves the settings of a command's environment behind when it
    pushes, so each repo has its own."""
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_CONFIG_")}
    said = {key: subprocess.run(["git", "-C", str(built[0].root / "w0" / repo), "config", "--local", "--get", key], capture_output=True, text=True, env=env, timeout=30).stdout.strip()
            for key in ("maintenance.auto", "gc.auto")}
    assert said == {"maintenance.auto": "false", "gc.auto": "0"}


@forks
def test_all_that_the_account_may_not_see_has_a_mark(built) -> None:
    here = built[0].root / "w0"
    assert len(list(hidden_things(here))) > 100
    assert without_a_mark(here) == []
    assert any(rel == world.CELLAR for rel, _ in hidden_things(here)), "a project that nothing names which the account may read"
    assert not any(world.CELLAR.split("/")[1] in path.read_text(encoding="utf-8") for path in (here / "my-vault/01-Projects/Bakery").rglob("*.md"))


@forks
@pytest.mark.parametrize("n", range(1, 7))
@pytest.mark.parametrize("stay", [set(), {"a note is deleted", "a note is renamed"}], ids=["", "notes-stay"])
def test_what_happens_beside_the_page_gives_what_it_hides_a_mark(asks, n: int, stay: set[str]) -> None:
    """Each thing that can happen, one after the other in one world: whatever
    the account may not see afterwards has a mark, and most of them did happen.
    Once no note goes, so that what is written in each is there at the end.
    What the walk before had in hand steers none of them."""
    asks.about = "01-Projects/Shop/Shop.md"
    asks.anew()
    assert asks.about == ""
    happens = {one["what"] for one in Map.load().without_a_page if one["do"] == "outside"}
    kept = {"the approved access is broken", "the account's access is taken away", "a file is held", "a note is written and held", "the vault is being written", *stay}
    did = {}
    for what, do in around.OUTSIDE.items():
        if what in happens - kept:
            did[what] = do(asks, n)
    assert without_a_mark(asks.vault.parent) == []
    assert sum(one is not None for one in did.values()) > 40, [what for what, one in did.items() if one is None]


@forks
def test_a_note_that_only_the_owner_may_read_gets_a_mark_with_what_a_session_writes_there(asks) -> None:
    asks.anew()
    assert around.OUTSIDE["a thread changes a note"](asks, 1)
    assert "Then editedx1x" in (asks.vault / world.BEDS).read_text(encoding="utf-8")
    assert without_a_mark(asks.vault.parent) == []


# --- what happens beside the page -----------------------------------------------------------------------

MEMORY = "home/.claude/projects/-code/memory/tray.md"
HANDS = {
    "what draft d2": ("a draft changes", 3, "my-vault/Daily/2026-03-10.md", "- [[Bakery]] Two and changedx3x (auto:session) ^d2"),
    "menu 01-Projects/Shop/Shop.md - [ ] Order **rye**": ("an objective is reworded", 3, "my-vault/01-Projects/Shop/Shop.md", "- [ ] Order **rye** rewordedx3x"),
    "#/note/01-Projects/Shop/Shop.md": ("a project's state changes", 3, "my-vault/01-Projects/Shop/Shop.md", "Now statex3x zqh7state. "),
    "text memory " + "ab" * 16: ("a memory changes", 3, MEMORY, "And memoryx3x zqh7and."),
}


@pytest.mark.parametrize("said", HANDS)
def test_another_program_changes_exactly_what_a_person_has_in_hand(tmp_path: Path, said: str) -> None:
    what, n, rel, line = HANDS[said]
    texts = {"my-vault/Daily/2026-03-10.md": "## Log (pending)\n- [[Bakery]] One (auto:session) ^d1\n- [[Bakery]] Two (auto:session) ^d2\n- [[Bakery]] Three (auto:session) ^d22\n",
             "my-vault/01-Projects/Shop/Shop.md": "## State\n\n## Objectives\n- [ ] Order oats\n- [ ] Order **rye**\n- [ ] Order **rye** bread\n", MEMORY: "Keep it.\n", "my-vault/Memory/other.md": "Keep it.\n"}
    for name, text in texts.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    ground = SimpleNamespace(vault=tmp_path / "my-vault", elapsed=0.0, jumped=0.0, about=around.subject(said, {"ab" * 16: MEMORY}))
    assert around.OUTSIDE[what](ground, n) == (line.split("x3x")[0].split()[-1] + "x3x",)
    now = {name: (tmp_path / name).read_text(encoding="utf-8") for name in texts}
    assert line in now[rel].split("\n") and now[rel].count("x3x") == 1
    assert {name for name in texts if now[name] != texts[name]} == {rel}


# --- nothing stays ------------------------------------------------------------------------------------


def inside(folder: Path) -> list[str]:
    return [one.command for one in processes.every() if str(folder) in one.command]


def told_of() -> str:
    """What `ps` says, for a failure on a machine nobody can look at."""
    return f"COLUMNS={os.environ.get('COLUMNS')}\n" + "\n".join(f"{one.pid} {one.parent} {one.group} {one.command[:300]}" for one in processes.every())


@forks
def test_a_command_line_is_told_whole_however_narrow_the_screen(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COLUMNS", "80")
    process = subprocess.Popen([*SLEEPS, "x" * 400 + "the end"])
    try:
        assert [one.command[-7:] for one in processes.every() if one.pid == process.pid] == ["the end"], told_of()
    finally:
        process.kill()
        process.wait()


SLEEPS = [sys.executable, "-c", "import time; time.sleep(120)"]
STARTS_ONE = [sys.executable, "-c", "import subprocess, sys, time; print(subprocess.Popen(sys.argv[1:], start_new_session=True).pid, flush=True); time.sleep(120)", *SLEEPS]


@forks
def test_the_sweeper_ends_what_it_was_told_of_and_what_that_started_and_nothing_else(tmp_path: Path) -> None:
    """A stranger whose command line names the run's folder goes on, and so
    does one that has the number of a process which is over by now."""
    folder = tmp_path / f"{run.FOLDER}test"
    (folder / "tmp").mkdir(parents=True)
    told = subprocess.Popen(STARTS_ONE, stdout=subprocess.PIPE, text=True, start_new_session=True)
    strangers = [subprocess.Popen([*SLEEPS, str(folder)]), subprocess.Popen(SLEEPS)]
    try:
        child, at = int(told.stdout.readline()), processes.began(told.pid)
        sweeper = subprocess.Popen([sys.executable, str(run.HERE / "run.py"), "--sweep", str(folder)], stdin=subprocess.PIPE, text=True)
        sweeper.communicate(f"{told.pid} {at}\n{strangers[1].pid} {processes.began(strangers[1].pid) - 60}\n", timeout=LONG)
        assert told.wait(LONG) == -signal.SIGKILL and processes.began(child) is None and not folder.exists()
        assert [one.poll() for one in strangers] == [None, None]
    finally:
        for one in (told, *strangers):
            one.kill()
            one.wait()


@pytest.mark.skipif(sys.platform != "darwin", reason="only macOS empties its temporary folder by night")
def test_the_runs_folder_lies_where_macos_deletes_nothing_by_night(monkeypatch: pytest.MonkeyPatch) -> None:
    """At 03:35 it deletes what was neither read nor written for three days,
    and the files of the built world carry days of long ago. That it does so
    was seen in a run over that minute, and isn't shown here."""
    emptied = Path(os.confstr(65537) or "").resolve()  # CS_DARWIN_USER_TEMP_DIR
    monkeypatch.setattr(tempfile, "tempdir", str(emptied))
    with run.a_run() as (folder, _tell):
        assert folder.is_dir() and emptied not in folder.parents
    assert not folder.exists()


@forks
def test_what_a_process_started_is_known_after_it_is_over(tmp_path: Path) -> None:
    parent = subprocess.Popen(STARTS_ONE, stdout=subprocess.PIPE, text=True, start_new_session=True)
    watched = processes.Watched({parent.pid: processes.began(parent.pid)})
    child = int(parent.stdout.readline())
    assert {one.pid for one in watched.look()} == {parent.pid, child}
    parent.kill()
    parent.wait()
    assert {one.pid for one in watched.look()} == {child}
    assert watched.end() == [] and processes.began(child) is None


def test_a_step_that_was_left_out_isnt_made_up_for_by_what_ends_a_walk() -> None:
    steps = [step("open"), step("press", k="sign out"), step("press", k="again")]
    assert run.left_out(steps, [*steps, step("reload", tab=0)]) is None
    assert run.left_out(steps, [*steps[:2], step("reload", tab=0)]) == steps[2]
    assert run.left_out([steps[0], steps[1], steps[1]], steps[:2]) == steps[1]


# --- the runner, as the program that a person or the job starts --------------------------------------------


def ran(folder: Path, *words: str) -> tuple[int, str]:
    process = subprocess.run([sys.executable, str(run.HERE / "run.py"), "--server", "--paths", str(folder), *words], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=2 * LONG)
    return process.returncode, process.stdout


@forks
def test_saved_paths_that_do_as_they_should_end_well(folder: Path) -> None:
    code, said = ran(folder, "--saved", "--walkers", "1")
    assert (code, "holds: a-line.json" in said, "fails, as is known: R4-6.json" in said) == (0, True, True), said


@forks
def test_a_saved_path_that_doesnt_do_as_it_should_ends_the_run_red(folder: Path) -> None:
    """Each in a way of its own, and each is counted."""
    held = json.loads((folder / "server/open/R4-6.json").read_text(encoding="utf-8"))
    for name, one in {"a-line": {"name": "a line is added", "steps": [*ADDED, step("read", tab=5, what="home")]},
                      "over": {"name": "a transcript is deleted", "steps": held["steps"]},
                      "open/R2-1": {**held, "name": ["R2", "add", "write capture"], "steps": ADDED}}.items():
        (folder / f"server/{name}.json").write_text(json.dumps({"walker": "server", **one}), encoding="utf-8")
    lists(folder, ["server/open/R2-1.json", "server/open/R4-6.json"])
    code, said = ran(folder, "--saved", "--walkers", "1")
    assert code == 1 and "4 paths in " in said and ", 3 failed" in said, said
    assert "this step can't be taken any more" in said and "it holds now, so it can move up" in said
    assert "passes over what is known by server/open/R4-6.json\n  known.json says that it passes over nothing" in said


@forks
def test_a_broken_server_a_child_that_dies_and_an_empty_folder_end_the_run_red(folder: Path) -> None:
    code, said = ran(folder, "--path", str(folder / "server/a-line.json"), "--broken", "done is said and nothing is written")
    assert code == 1 and "FAILS: a-line.json" in said, said
    (folder / "server/a-line.json").write_text("{", encoding="utf-8")
    assert ran(folder, "--saved", "--walkers", "1")[0] == 1
    (folder / "server/a-line.json").unlink()
    code, said = ran(folder, "--saved")
    assert code == 1 and "no path has to hold" in said


@forks
def test_a_walk_that_finds_something_new_ends_red_and_writes_its_path_down(folder: Path) -> None:
    code, said = ran(folder, "--walks", "3", "--walkers", "1", "--first", "--seed", "one", "--broken", "each question breaks")
    assert code == 1 and "new failures: 1" in said, said
    found, = (folder.parent / "found").glob("*.json")
    held = json.loads(found.read_text(encoding="utf-8"))
    assert held["name"][0] == "errors" and len(held["steps"]) <= 2, "each question breaks, and those of the opened page too"


@forks
def test_a_walk_whose_server_never_starts_ends_red(folder: Path) -> None:
    code, said = ran(folder, "--walks", "1", "--walkers", "1", "--broken", "no fault that there is")
    assert code == 1 and "a walk broke off: " in said and "new failures: 0" in said, said


def test_the_report_tells_what_was_walked_and_what_wasnt(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    known, new = json.loads((folder / "server/open/R4-6.json").read_text(encoding="utf-8"))["name"], Finding("R2", "server: capture", "it is there", "it isn't", "write capture")
    report = run.Report(is_server=True)
    for one in ({"step": {}, "took": 0.1}, {"again": known}, {"again": known}, {"new": vars(new), "steps": ADDED, "held": 3}, {"again": list(new.name)},
                {"new": {**vars(new), "place": "server: set"}, "steps": ADDED, "held": 2}, {"done": [["read home", "", 3]], "how": []}):
        report.hear((0, 0), one)
    assert report.tell() is True
    said = capsys.readouterr().out
    assert "1 steps in 1 whole walks" in said and "known failures: 2" in said and "R4-6.json" in said
    assert "new failures: 1" in said and "seen, and not each time on the same steps: 1" in said and "expected: it is there" in said
    never = said.partition("ways not walked by one of them: ")[2].partition("\n")[0].split(", ")
    assert "read note" in never and "write capture" in never
    walked = run.Report(is_server=True)
    assert walked.tell() is True and "nothing was walked" in capsys.readouterr().out
    walked.hear((0, 0), {"step": {}, "took": 0.1})
    assert walked.tell() is False
    walked.hear((0, 0), {"lost": "Traceback\nLost: the server didn't start"})
    assert walked.tell() is True and "a walk broke off: Lost: the server didn't start" in capsys.readouterr().out


@forks
@pytest.mark.parametrize("how", ["SIGKILL", "SIGINT"])
def test_a_run_that_is_ended_leaves_no_process_and_no_folder(tmp_path: Path, how: str) -> None:
    """The runner alone is killed, as by a person or the system: what it
    started runs in groups of its own."""
    log = tmp_path / "log.jsonl"
    process = subprocess.Popen([sys.executable, str(run.HERE / "run.py"), "--server", "--minutes", "5", "--walkers", "1", "--log", str(log)],
                               env={**os.environ, "TMPDIR": str(tmp_path)}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        until = time.monotonic() + LONG
        while not list(tmp_path.glob(f"{run.FOLDER}*/0-0/w/my-vault")):
            assert process.poll() is None and time.monotonic() < until, "it never began"
            time.sleep(0.05)
        folder, = tmp_path.glob(f"{run.FOLDER}*")
        assert inside(folder), told_of()
        time.sleep(1.5 * run.FOLLOWS_EVERY)  # so long can the sweeper not know what was started last
        process.send_signal(signal.Signals[how])
        process.wait(LONG)
        until = time.monotonic() + LONG
        while folder.exists() or inside(folder):
            assert time.monotonic() < until, (folder.exists(), inside(folder))
            time.sleep(0.05)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)


# --- the switch, and the tailnet of a walk ---------------------------------------------------------


@pytest.fixture
def owner(asks) -> Callable[..., dict]:
    """What the server answers the owner's own tab, in a world set anew.
    Tailscale is a stand-in here, so a pass says nothing of the real one."""
    asks.anew()
    link = asks.order("login-link", {"account": "personal", "thread": None})["link"]
    key = asks.ask(asks.origin, "", "/api/login", {"token": link.partition("#login=")[2]}).document["key"]
    return lambda path, **body: asks.ask(asks.origin, key, f"/api/machines/{path}", body).document


@forks
def test_the_switch_of_a_walk_turns_in_the_stand_in_and_in_the_walks_own_ports(asks, owner) -> None:
    on = owner("switch", on=True)
    assert (on["on"], on["why"], list(asks.net.here.entries)) == (True, None, [on["address"].removeprefix("https://")])
    assert int(on["address"].rpartition(":")[2]) in _own_doors()[1]
    assert asks.net.shows(on["address"]) == 200
    off = owner("switch", on=False)
    assert (off["on"], off["why"], asks.net.here.entries, asks.net.shows(on["address"])) == (False, None, {}, 0)


@pytest.fixture
def calls(asks, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The machine that the walk runs on has a Tailscale of its own: each time
    that it is started, it writes into this file."""
    calls, program = tmp_path / "calls", tmp_path / "bin/tailscale"
    program.parent.mkdir()
    program.write_text(f"#!/bin/sh\necho \"$@\" >> {calls}\n", encoding="utf-8")
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{program.parent}{os.pathsep}{os.environ['PATH']}")
    return calls


@forks
def test_a_server_that_is_given_no_stand_in_starts_no_tailscale(asks, calls: Path) -> None:
    """The floor under each walk."""
    from walks import server

    bare = server.Asks(asks.root, OWN_PORTS[0], has_tailscale=False)
    try:
        bare.anew()
        link = bare.order("login-link", {"account": "personal", "thread": None})["link"]
        key = bare.ask(bare.origin, "", "/api/login", {"token": link.partition("#login=")[2]}).document["key"]
        said = bare.ask(bare.origin, key, "/api/machines/switch", {"on": True}).document
        assert (said["on"], said["why"], calls.exists()) == (False, "Tailscale isn't installed on this machine.", False)
    finally:
        bare.close()


@pytest.fixture
def there(asks, calls: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[There]:
    """The paired machine with its own server, beside the one that is walked.
    No browser is here, so nothing waits in a tab when a server goes."""
    monkeypatch.setattr(world, "pages_beside", lambda first_port: range(OWN_PORTS[0] + 13, OWN_PORTS[1]))
    monkeypatch.setattr(asks, "cuts", lambda machine: None, raising=False)
    asks.anew()
    one = There(asks)
    try:
        one.anew()
        assert one.rests()  # its door opens beside the server's start
        yield one
        assert one.rests()  # a git that still sends a note would write into the folder that goes
    finally:
        one.close()
        shutil.rmtree(one.root)


@forks
def test_two_servers_of_a_walk_are_each_others_other_machine(asks, there: There, calls: Path) -> None:
    """One is come to from the other by the walk's tailnet, and each has a
    vault of its own. Neither finds the Tailscale of the machine it runs on."""
    link = asks.net.link_to(world.DESK, "personal", f"{asks.origin}/")
    address = link.partition("/#login=")[0]
    status, said = asks.net.ask(address, "/api/login", {"token": link.partition("#login=")[2]})
    assert (status, said["elsewhere"]) == (200, {"host": world.DESK, "visitor": world.HERE, "page": f"{asks.origin}/", "vault": "my-vault"})
    assert there.vault != asks.vault and there.knows(world.HERE) and there.is_open
    there.does("/api/capture", {"text": "Buy rye", "id": "0" * 16})
    held = ["\n".join(text for rel, text in disk(one).items() if "Inbox" in rel) for one in (asks, there)]
    assert ["Buy rye" in text for text in held] == [False, True]
    there.does("/api/machines/switch", {"on": False})
    assert (there.is_open, asks.net.shows(address), asks.net.desk.entries) == (False, 0, {})
    there.does("/api/machines/remove", {"id": there.door["pairings"][0]["hash"][:16]})
    assert not there.knows(world.HERE) and not calls.exists()


@forks
def test_a_machine_that_sleeps_answers_no_browser(asks, there: There) -> None:
    address = world.address_of(asks.net.doors, world.DESK)
    with ui_world.dialer(asks.net.tailnet.folder, asks.net.tailnet.port)(address.split("/")[2].partition(":")[0], int(address.rpartition(":")[2]), 1) as awake:
        assert awake.getpeername()
    reaches = functools.partial(_status_for_a_browser, asks.net.tailnet, address)
    assert reaches() == 200
    asks.net.desk.becomes(online=False)
    assert reaches() == 0
    asks.net.desk.becomes(online=True, serve={})
    assert reaches() == 0


def _status_for_a_browser(tailnet, address: str) -> int:
    """What a browser with `browser_args` is answered there: it comes to the
    relay whatever the name, as DNS isn't asked. 0 for no answer."""
    to = urlsplit(address)
    asks = ssl.create_default_context(cafile=tailnet.trusted)
    with socket.create_connection(("127.0.0.1", tailnet.port), timeout=10) as reached, asks.wrap_socket(reached, server_hostname=to.hostname) as secured:
        secured.sendall(f"GET / HTTP/1.1\r\nHost: {to.netloc}\r\nConnection: close\r\n\r\n".encode())
        said = secured.makefile("rb").readline()
    return int(said.split()[1]) if said else 0


def test_what_is_only_here_is_all_that_the_pages_server_has_for_it() -> None:
    """A walk asks each of these at the other machine, where it has to be refused."""
    routes = {path for path in routes_in_the_code() if path.startswith("/api/") and listed(path) == ["here"]}
    assert routes and routes | {"/api/sync"} == set(oracle.ONLY_HERE)


def test_what_an_account_asks_in_vain_of_the_machines_is_all_that_the_server_keeps_for_the_owner() -> None:
    kept = {path for path in ui._MACHINES if path not in ui._MACHINES_FOR_EACH}
    assert kept and kept == set(oracle.OWNERS_ALONE)


def test_a_walk_is_cut_to_its_end_with_the_tab_at_the_machine_where_it_was() -> None:
    begins, goes = step("outside", what=around.STARTS, n=0), step("press", tab=1, k=around.GOES_THERE)
    steps = [begins, step("open"), step("open"), step("go", tab=0, at="#/log"), goes, step("press", tab=0, k="rail log"), step("press", tab=1, k="rail health")]
    at = [{}, {}, {}, {0: "#/", 1: "#/"}, {0: "#/log", 1: "#/"}, {0: "#/log", 1: ""}, {0: "#/log", 1: ""}]
    assert from_here(steps, at, 1) == [step("open", then=0), begins, step("press", tab=0, k=around.GOES_THERE, then=1.2), step("press", tab=0, k="rail health")]


@forks
def test_what_a_server_wrote_down_in_one_try_isnt_read_in_the_next(asks) -> None:
    """A secret in its log would be told of in every try after that one."""
    asks.anew()
    with (asks.root / "server.log").open("a", encoding="utf-8") as log:
        log.write("500 for /api/look: it broke\n")
    assert asks.why("500 for /api/look") == "500 for /api/look: it broke"
    asks.anew()
    assert asks.why("500 for /api/look") == "500 for /api/look"


@forks
def test_no_find_tells_a_code_or_a_secret(asks) -> None:
    """A find is written into a path, and a path into the repo."""
    asks.anew()
    code, secret = asks.net.codes.shows(), next(iter(asks.net.told))
    said = asks.net.named(f"{code}, {' '.join(code)}, {code[:4]}</span> <span>{code[4:]}, {secret}")
    assert said == ", ".join(["‹the code of another machine›"] * 3 + ["‹a secret›"])


def test_all_that_happens_to_the_switch_and_the_other_machines_is_in_a_saved_path() -> None:
    steps = [step for path in run.PATHS.glob("*.json") for step in json.loads(path.read_text(encoding="utf-8"))["steps"]]
    happens = {one["what"] for one in Map.load().around if "machines" in one.get("aims", ()) and one["do"] == "outside"}
    assert len(happens) > 10 and happens <= {step.get("what") for step in steps}


@forks
def test_a_silent_tailscale_is_waited_for_by_the_walks_clock(asks, owner) -> None:
    asks.net.plays("silent")
    began, real = asks.elapsed, time.monotonic()
    said = owner("switch", on=True)
    assert "didn't answer" in said["why"] and asks.elapsed - began >= 5 and time.monotonic() - real < 10


def test_what_the_walk_holds_is_let_go_by_its_clock_alone(tmp_path, monkeypatch) -> None:
    """A page took two seconds to load beside a held file, and the server gave up on the file before the walk let it go
    (CI, 2026-12-29). A lock that nobody lets go is still given up after a while."""
    place, real = tmp_path / "clock", [100.0]

    def told(since: float, yet_to_let_go: int) -> None:
        """No file is held: it is the vault's lock, or both."""
        with place.open("r+b") as clock:
            clock.write(child.CLOCK.pack(since, since, 0, yet_to_let_go))

    place.write_bytes(bytes(child.CLOCK.size))
    monkeypatch.setattr(child.time, "monotonic", lambda: real[0])
    says = child.Deadlines(child.Clock(place))

    def goes_on(seconds: float, *then: float) -> float:
        before = says()
        real[0] += seconds
        if then:
            told(*then)
        return round(says() - before, 2)

    assert goes_on(0.4) == 0 and goes_on(3) == 2.9, "nothing is held: after half a second the machine's time counts"
    told(0, 1)
    assert goes_on(3) == 3, "something is held, but the server starts: the walk waits for it, and lets nothing go meanwhile"
    says.is_up = True
    assert goes_on(0, 1, 1) == 1 and goes_on(60) == 0, "something is held"
    assert goes_on(60, 5, 1) == 4 and goes_on(60, 6, 0) == 1, "it is let go, and what the machine took until then is forgotten"
    assert goes_on(3) == 2.5


@forks
def test_all_that_is_due_is_let_go_before_the_server_hears_of_the_time(asks, monkeypatch) -> None:
    asks.anew()
    heard, tells = [], asks._tell_time
    monkeypatch.setattr(asks, "_tell_time", lambda: [tells(), heard.append(child.CLOCK.unpack((asks.root / "clock").read_bytes()))])
    for rel in (world.BAKERY, world.GARDEN):
        around._hold(asks, asks.vault / rel, 1)
    assert around.vault_locked(asks, 1) == ()
    due = asks.elapsed + around.holds_for(1)
    asks.pass_time(around.holds_for(1))
    assert {(files, yet) for since, _, files, yet in heard if since < due} >= {(2, 3)}
    assert {(files, yet) for since, _, files, yet in heard if since >= due} == {(0, 0)}


@forks
def test_the_clock_stands_still_while_the_server_does_what_it_had_waited_for(asks, monkeypatch) -> None:
    """Two discards, sent by a page as it went, waited for the vault. Once it was let go one of them held it for its own
    work, and the other gave up on it by the walk's clock, which went on meanwhile (CI, 2026-12-30)."""
    asks.anew()
    assert around.vault_locked(asks, 1) == ()
    due, asked_at = asks.elapsed + around.holds_for(1), list[float]()

    def says(what: str) -> list[str]:
        asked_at.extend([asks.elapsed] if asks.elapsed >= due else [])
        return [] if len(asked_at) > 20 else ["what waits for a file"]

    monkeypatch.setattr(asks, "_asks", says)
    asks.pass_time(around.holds_for(1) + 5)
    assert asked_at[:20] == [due] * 20 and asks.elapsed == due + 5


@forks
def test_what_hangs_for_good_holds_the_walks_clock_up_only_once(asks, monkeypatch) -> None:
    """It still shows, as the walk's time goes on. With this limit in each slice, five seconds of a walk took a minute."""
    from walks import ground

    asks.anew()
    now = [0.0]
    with monkeypatch.context() as patched:
        patched.setattr(ground, "time", SimpleNamespace(monotonic=lambda: now[0], sleep=lambda seconds: now.append(now.pop() + seconds)))
        says = ["what waits for a file"]
        patched.setattr(asks, "_asks", lambda what: list(says))
        asks.pass_time(5)
        assert 6 <= now[0] < 6.1 and asks.elapsed == 5
        says.clear()
        asks.pass_time(1)
        says.append("what waits for a file")
        asks.pass_time(5)
    assert 12 <= now[0] < 12.2 and asks.elapsed == 11, "what waits after a hang that ended is waited for again"


@forks
def test_files_written_at_the_same_moment_dont_sweep_each_other_away(tmp_path) -> None:
    """A walk dates each file by its own clock just before the rename. Months
    lie between that and the disk's, by which a write tells what a killed one
    left. The process stands in for the walk's server."""
    writes = """
import datetime as dt, sys, threading
from pathlib import Path
from walks import child
from erudition import dailynote
folder = Path(sys.argv[1])
(folder / "clock").write_bytes(child.CLOCK.pack(0, 0, 0, 0))
child.move_the_clock(child.Clock(folder / "clock"), dt.datetime(2026, 3, 10, tzinfo=dt.timezone.utc))
failed = []
def write(name):
    for n in range(300):
        try: dailynote.write_atomic(folder, folder / name, str(n))
        except OSError as error: failed.append(repr(error))
threads = [threading.Thread(target=write, args=(name,)) for name in "abcd"]
[one.start() for one in threads], [one.join() for one in threads]
print(len(failed), failed[:1])
"""
    ran = subprocess.run([sys.executable, "-c", writes, str(tmp_path)], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONPATH": os.pathsep.join(part for part in sys.path if part)})
    assert ran.stdout.strip() == "0 []", ran.stdout + ran.stderr[-600:]
