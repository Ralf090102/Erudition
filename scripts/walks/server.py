"""The server's walker: the same world and the same disturbances, without a
browser.

A tab here is what the page asks and keeps: it logs in, follows its documents by
their tags as `live.js` does, reads what a view reads, and writes what a button
sends. After each step, once two seconds were quiet, every document that a tab
holds and everything it read is compared with what a new server says, which
starts from the disk alone (rule R4). What a write says is done is looked up on
the disk, and what it says isn't done has to have left the disk alone (R2). No
answer holds what its account may not see (R3), and none is a 500.

  {"do": "open", "account": "acme", "thread": "thread-bakery"}
  {"do": "show", "tab": 0, "path": "01-Projects/Bakery/Bakery.md"}
  {"do": "read", "tab": 0, "what": "note 01-Projects/Bakery/Oven.md"}
  {"do": "write", "tab": 0, "what": "approve d5", "text": "…"}
  {"do": "again", "tab": 0}
  {"do": "outside", "what": "a note is renamed", "n": 7}"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import random
import re
import signal
import time
import traceback
from collections import Counter, deque
from collections.abc import Callable, Iterable, Iterator
from contextlib import suppress
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from urllib.parse import quote

from walks import around, holds, ledger, world
from walks.finding import Finding, Name, Step, is_it, shorten
from walks.ground import Ground
from walks.mapping import Map
from walks.oracle import comes_last, disk, draft_lands, draft_line, draft_stands, given, hidden, in_the_trash, is_done_on, memory_places, notes, objective_counts

Body = dict[str, Any]
Files = dict[str, str]
THEN = 3.0
QUIET = 2.0
MOST_TABS = 3
MOST_READ = 5
"""How many of the documents it read last a tab still has open."""
STEPS = 16
LATER = ("a thread goes on", "a thread asks", "a thread is answered", "a thread ends", "a thread compacts", "T3 Code is gone", "T3 Code is silent", "T3 Code answers nonsense")
"""After these some time goes by more often: for a while a thread counts as working, and T3 Code's word holds."""


@dataclass(frozen=True)
class Answer:
    status: int
    document: Any
    tag: str = ""

    @property
    def is_made(self) -> bool:
        return self.status == 200 and isinstance(self.document, dict)


GONE = Answer(0, None)
"""No server was there."""
ANSWERS = 10
"""Seconds in which a server that runs answers each question."""


@dataclass
class Write:
    """What a button sends, and how the disk shows that it was done."""

    path: str
    body: Body
    is_done: Callable[[Any], bool]
    holds: Callable[[Files, Files], str | None]
    """None when the disk after it shows it, given the disk before and after."""
    may: list[ledger.Right] = field(default_factory=list)
    """What it may change beside the server's own books."""


@dataclass
class Tab:
    account: str
    thread: str
    key: str
    page: str
    project: str
    viewed: str = ""
    """Another thread that the owner looks at; any page of the owner's may."""
    held: dict[str, Answer] = field(default_factory=dict)
    """The followed documents by their topics."""
    read: dict[str, Answer] = field(default_factory=dict)
    last: Write | None = None
    before: tuple[int, Files] = field(default=(0, {}))
    """After how many steps it was sent first, and the disk as it was then."""
    is_out: bool = False
    """Whether its login ended by something that happened: it never comes back."""

    @property
    def shown(self) -> str:
        return self.viewed or self.thread

    def topics(self) -> list[str]:
        return ["home", "active", f"thread:{self.shown}", f"settings:{self.shown}", f"project:{self.project}"]

    def document(self, topic: str) -> dict[str, Any]:
        found = self.held.get(topic)
        return found.document if found and found.is_made else {}


# --- what is asked ----------------------------------------------------------------------------

NOTES = (world.BAKERY, world.GARDEN, world.MENU)
TOPIC = {"home": lambda about: ("/api/home?poll=1", None), "active": lambda about: ("/api/active", {}), "thread": lambda about: ("/api/thread", {"thread": about}),
         "project": lambda about: ("/api/project", {"path": about}), "settings": lambda about: (f"/api/context-settings?thread={quote(about)}", None)}
READS: dict[str, Callable[[str], tuple[str, Body | None]]] = {
    "note": lambda about: ("/api/note", {"path": about}),
    "objectives": lambda about: ("/api/objectives", {"path": about}),
    "decisions": lambda about: ("/api/decisions", {"path": about}),
    "roadmap": lambda about: ("/api/roadmap", {"path": about}),
    "inputs": lambda about: ("/api/inputs", {"path": about}),
    "activity": lambda about: ("/api/project", {"path": about, "page": 1}),
    "search": lambda about: ("/api/search", {"query": about, "project": None, "archive": len(about) % 2 == 0}),
    "memories": lambda about: ("/api/memories", {}),
    "memory-tidy": lambda about: ("/api/memory-tidy", {}),
    "load-tree": lambda about: ("/api/load-tree", {"thread": about}),
    "routine": lambda about: ("/api/routine", {"thread": about}),
    "split": lambda about: ("/api/split", {"thread": about}),
    "unnamed": lambda about: ("/api/unnamed", {"thread": about.split(" ")[0], "at": about.split(" ")[1]}),
    "look": lambda about: ("/api/look", {}),
    "image": lambda about: (f"/api/image?path={quote(about)}", None),
    "access": lambda about: ("/api/access", {}),
}
"""What a view reads when it is entered, by the first word of a step's `what`."""
NOT_ASKED = {
    "/api/upgrade": "it installs a version from PyPI", "/api/count": "it only counts, and nothing of a walk shows it to another account",
    "/api/thread": "a tab follows it", "/api/active": "a tab follows it",
}
"""Routes of the server that no read or write asks, each with its reason."""
WRITES = ("approve", "discard", "edit", "capture", "add-objective", "tick", "untick", "reword", "move", "change-memory", "delete-memory",
          "restore-memory", "keep-memory", "set", "turn", "undo-setting", "compact", "seen", "sync", "refresh", "fold-group")
"""The first words of what `writes` gives."""
FIRST = {"change-memory": ("read memories",), "delete-memory": ("read memories",), "restore-memory": ("read memories", "write delete-memory", "read memories"),
         "keep-memory": ("read memory-tidy",), "undo-setting": ("write turn",)}
"""What a tab does before it has a button for these."""


def reads(tab: Tab) -> dict[str, list[str]]:
    """What the tab can read now, by its kind."""
    marks = tab.document(f"thread:{tab.shown}").get("story") or {}
    cuts = [one["at"] for one in marks.get("events", []) if one.get("kind") == "compacted" and one.get("unnamed")]
    found = {
        "note": [world.OVEN, world.BEDS, world.SECRET, world.BAKERY, world.GARDEN, world.MENU, world.DAILY, "01-Projects/Nowhere.md"],
        "objectives": [*NOTES], "decisions": [*NOTES], "roadmap": [*NOTES], "inputs": [*NOTES], "activity": [*NOTES],
        "search": ["oven", "Bakery", "bed", world.HIDDEN, "zzz"], "memories": [""], "memory-tidy": [""], "look": [""], "image": ["01-Projects/Bakery/oven.png"],
        "load-tree": [tab.shown, *world.THREADS], "routine": [tab.shown, *world.THREADS], "split": [tab.shown], "unnamed": [f"{tab.shown} {at}" for at in cuts],
        "access": [""],
    }
    return {kind: [f"{kind} {about}".rstrip() for about in them] for kind, them in found.items()}


def _is_done(answer: Any) -> bool:
    return answer.get("state") == "done"


def writes(tab: Tab, n: int, today: str, files: Files | None = None) -> Iterator[tuple[str, Callable[[str], Write]]]:
    """What the tab has a button for now, with what it sends. The text is what
    a person would type: each of a step's own."""
    yield from _draft_writes(tab, files or {})
    yield "capture", lambda text: Write("/api/capture", {"id": f"walk-{n}", "text": text}, _is_done, lambda was, now: _once(now, f"my-vault/{world.INBOXES[tab.account]}/", text),
                                        ledger.capture(0, world.INBOXES[tab.account], text))
    project = tab.document(f"project:{tab.project}").get("objectives") or {}
    if project.get("writable"):
        items = [{**one, "line": one.get("line") or f"{one['before']}{one['text']}{one['after']}"} for one in project.get("items", [])]
        yield from _objective_writes(f"my-vault/{tab.project}", tab.project, items, today, files or {})
    listed = tab.read.get("memories")
    if listed and listed.is_made:
        yield from _memory_writes(listed.document, files or {})
    yield from _setting_writes(tab, files or {})
    yield from _group_writes(tab)
    yield "seen", lambda text: Write("/api/seen", {"at": f"{today}T09:00:00+01:00"}, lambda answer: "marked_at" in answer, lambda was, now: None, ledger.seen(0, tab.account))
    yield "sync", lambda text: Write("/api/sync", {}, lambda answer: "sync" in answer, lambda was, now: None)
    yield "refresh", lambda text: Write("/api/refresh", {}, lambda answer: "rail" in answer, lambda was, now: None)
    yield "compact", lambda text: Write("/api/compact", {"thread": tab.shown, "instructions": text}, lambda answer: "asked" in answer,
                                        lambda was, now: _once(now, "bin/t3-sent/", text), ledger.sent(0, tab.shown, text))
    tidy = tab.read.get("memory-tidy")
    if tidy and tidy.is_made:
        for ids in tidy.document["same"]:
            id = hashlib.sha256("".join(sorted(ids)).encode()).hexdigest()[:16]
            yield f"keep-memory {id}", lambda text, id=id: Write("/api/memory-keep", {"id": id, "keep": True}, lambda answer: "same" in answer, lambda was, now: _is_kept(now, id),
                                                                     ledger.kept(0, tab.account, id, files or {}))
        if tidy.document["kept"]:
            yield "keep-memory none", lambda text: Write("/api/memory-keep", {"all": True, "keep": False}, lambda answer: "same" in answer, lambda was, now: None, ledger.kept(0, tab.account, "", {}))


def _is_kept(now: Files, id: str) -> str | None:
    return None if any(re.fullmatch(rf"my-vault/.erudition/memory-keep/[^/]+/{id}.json", rel) for rel in now) else "no file keeps it"


def _once(now: Files, folder: str, text: str) -> str | None:
    count = sum(body.count(text) for rel, body in now.items() if rel.startswith(folder))
    return None if count == 1 else f"“{text}” stands {count} times in {folder}"


def _is_line(now: Files, id: str, line: str) -> str | None:
    seen = draft_line(now, id)
    return None if seen == line.rstrip() else f"what was approved is “{seen}”, not “{line}”"


def _draft_writes(tab: Tab, files: Files) -> Iterator[tuple[str, Callable[[str], Write]]]:
    waiting = (tab.document("home").get("needs_you") or {}).get("items", []) + (tab.document(f"thread:{tab.shown}").get("drafts") or [])
    for one in {one["id"]: one for one in waiting if one.get("kind") == "draft"}.values():
        id, line = one["id"], one["line"]

        def stands(now: Files, want: tuple[int, int], id: str = id) -> str | None:
            found = draft_stands(now, id)
            return None if found == want else f"the draft {id} stands {found[0]} times in the Log and {found[1]} times among what waits"

        def approve(text: str, id: str = id, line: str = line, stands: Callable = stands) -> Write:
            return Write("/api/drafts", {"approve": [id], "expected": {id: line}}, lambda answer: id in answer["approved"], lambda was, now: stands(now, (1, 0)) or draft_lands(was, now, id) or _is_line(now, id, line), ledger.drafts(0, "approve", id, files))

        def discard(text: str, id: str = id, line: str = line, stands: Callable = stands) -> Write:
            return Write("/api/drafts", {"discard": [id], "expected": {id: line}}, lambda answer: id in answer["discarded"], lambda was, now: stands(now, (0, 0)), ledger.drafts(0, "discard", id, files))

        def edit(text: str, id: str = id, line: str = line, stands: Callable = stands) -> Write:
            return Write("/api/drafts", {"edits": {id: text}, "expected": {id: line}}, lambda answer: id in answer["approved"],
                         lambda was, now: stands(now, (1, 0)) or draft_lands(was, now, id) or _is_line(now, id, ledger.approved(line, text, "", tab.account)), ledger.drafts(0, "approve", id, files))

        yield f"approve {id}", approve
        yield f"discard {id}", discard
        yield f"edit {id}", edit


def _objective_writes(rel: str, path: str, items: list[dict[str, Any]], today: str, files: Files) -> Iterator[tuple[str, Callable[[str], Write]]]:
    def ask(holds: Callable[[Files, Files], str | None], **request: Any) -> Write:
        words = ledger.words_of(request["line"]) if "line" in request else request["text"]
        may = {"add": lambda: ledger.new_objective(0, rel, words), "tick": lambda: ledger.tick(0, rel, words), "untick": lambda: ledger.tick(0, rel, words),
               "reword": lambda: ledger.reword(0, rel, words, request["text"]), "move": lambda: ledger.move(0, rel, words, request["section"], files)}
        return Write("/api/objectives", {"path": path, "request": request}, _is_done, holds, may[request["do"]]())

    def counts(words: str, open_: int, done: int) -> Callable[[Files, Files], str | None]:
        def holds(was: Files, now: Files) -> str | None:
            before, after = objective_counts(was.get(rel, ""), words), objective_counts(now.get(rel, ""), words)
            return None if after == (before[0] + open_, before[1] + done) else f"“{words}” was open and done {before} times, and is {after} times"
        return holds

    def moved(words: str, section: str) -> Callable[[Files, Files], str | None]:
        return lambda was, now: comes_last(was.get(rel, ""), now.get(rel, ""), words, section)

    section = None if path == world.MENU else "Now"
    yield "add-objective", lambda text: ask(lambda was, now: counts(text, 1, 0)(was, now) or moved(text, section or "")(was, now), do="add", text=text, section=section)
    twice = {one["line"] for one in items if sum(other["line"] == one["line"] for other in items) > 1}
    for one in items:
        line, words = one["line"], one["text"]
        if line in twice:
            continue
        if one["done"]:
            yield f"untick {words}", lambda text, line=line, words=words: ask(counts(words, 1, -1), do="untick", line=line)
        else:
            yield f"tick {words}", lambda text, line=line, words=words: ask(lambda was, now: counts(words, -1, 1)(was, now) or (None if is_done_on(now.get(rel, ""), words, today) else "its line isn't done today"), do="tick", line=line)
        yield f"reword {words}", lambda text, line=line, is_done=one["done"]: ask(counts(text, int(not is_done), int(is_done)), do="reword", line=line, text=text)
        to = "Later" if one["section"] != "Later" else "Now"
        yield f"move {words}", lambda text, line=line, words=words, to=to: ask(moved(words, to), do="move", line=line, section=to)


def _memory_writes(listed: dict[str, Any], files: Files) -> Iterator[tuple[str, Callable[[str], Write]]]:
    places, trash = memory_places(files), in_the_trash(files)

    def is_there(now: Files, id: str) -> str | None:
        return now.get(memory_places(now).get(id, ""))

    for one in listed["memories"]:
        if not one["writable"]:
            continue
        id, version, whole, title = one["id"], one["version"], one["text"], one["title"]

        def change(text: str, id: str = id, version: str = version, whole: str = whole) -> Write:
            body = {"id": id, "version": version, "text": f"{whole.rstrip()}\n{text}\n"}
            return Write("/api/memories/change", body, _is_done, lambda was, now: None if text in (is_there(now, id) or "") else f"“{text}” isn't in the memory's file",
                         ledger.memory(0, places.get(id, ""), body["text"]))

        def delete(text: str, id: str = id, version: str = version, whole: str = whole) -> Write:
            return Write("/api/memories/delete", {"id": id, "version": version}, _is_done, lambda was, now: "the memory's file is still there" if is_there(now, id) is not None else "the list of the memories still names it" if ledger.listed(places.get(id, ""), now) else None,
                         ledger.memory_gone(0, "delete", places.get(id, ""), files.get(places.get(id, ""), whole), files))

        yield f"change-memory {title}", change
        yield f"delete-memory {title}", delete
    for one in listed["trash"]:
        rel, whole = trash.get(one["undo"], ("", ""))
        yield f"restore-memory {one['title']}", lambda text, undo=one["undo"], rel=rel, whole=whole: Write(
            "/api/memories/undo", {"undo": undo}, _is_done,
            lambda was, now: ledger.not_back(rel, whole, ledger.listed_before(undo, was), now),
            ledger.memory_gone(0, "restore", rel, whole, files, undo))


def _setting_writes(tab: Tab, files: Files) -> Iterator[tuple[str, Callable[[str], Write]]]:
    who = tab.account or "personal"
    for name, values in (("today_lines", (5, 20)), ("idle_hours", (0, 2, 12)), ("appearance", ("dark", "light")), ("near_limit", (60, 90)), ("breakdown_open", ("all", "none"))):
        for value in values:
            yield f"set {name} {value}", lambda text, name=name, value=value: Write(
                "/api/settings", {name: value}, lambda answer: "settings" in answer,
                lambda was, now: None if json.loads(now.get(f"my-vault/{world.SETTINGS}", "{}")).get(who, {}).get(name) == value else f"{name} isn't {value} in the file",
                ledger.setting(0, tab.account, name, files.get(f"my-vault/{world.SETTINGS}", "")))
    settings = (tab.document(f"settings:{tab.shown}").get("settings") or {})
    place = f"home/{'.claude-acme' if tab.account else '.claude'}/settings.json"

    def is_off(key: str, now: Files) -> bool:
        return f"mcp__{key}" in json.dumps(json.loads(now.get(place, "{}")).get("permissions", {}).get("deny", []))

    for key, state in ({"my-notes": "on", "weather": "on", **(settings.get("servers") or {})} if settings else {}).items():  # it names those that are off, or were
        other = "on" if "off" in json.dumps(state) else "off"
        yield f"turn {other} {key}", lambda text, key=key, to=other: Write(
            "/api/context-setting", {"thread": tab.shown, "kind": "server", "key": key, "state": to}, lambda answer: "change" in answer,
            lambda was, now: None if is_off(key, now) == (to == "off") else f"{key} isn't {to} in {place}", ledger.switch(0, tab.account, [key]))
    for one in settings.get("changed") or []:
        if isinstance(one, dict) and isinstance(one.get("id"), str):
            key = one["item"]
            yield f"undo-setting {key}", lambda text, id=one["id"], key=key, to=one["before"]: Write(
                "/api/context-setting/undo", {"thread": tab.shown, "change": id}, lambda answer: "ok" in answer,
                lambda was, now: None if is_off(key, now) == (to == "off") else f"{key} isn't {to} again in {place}", ledger.switch(0, tab.account, [key]))


def _group_writes(tab: Tab) -> Iterator[tuple[str, Callable[[str], Write]]]:
    """Opens each group that is folded, and folds one that is open. A group can
    go as its button is pressed, so there is always one."""
    shown = {one["id"]: one["is_open"] for one in tab.document("active").get("grouped", [])}
    for id, is_open in (shown or {world.BREAD: False}).items():
        def holds(was: Files, now: Files, id: str = id, to: bool = not is_open) -> str | None:
            kept = json.loads(now.get(f"my-vault/{world.SETTINGS}", "{}")).get(tab.account or "personal", {}).get("open_groups", [])
            return None if (id in kept) == to else f"the open groups are {kept}"

        yield f"fold-group {id}", lambda text, id=id, to=not is_open, holds=holds: Write("/api/fold-group", {"group": id, "open": to}, lambda answer: answer.get("ok") is True, holds, ledger.fold(0, tab.account, id))


# --- one try ------------------------------------------------------------------------------------

PROGRESS_AFTER = (12.0, 305.0)
"""When the server has looked at subagents at work again, and at some that stand still."""
HEARS = 1.5
"""Seconds that a new server gets to hear T3 Code's groups."""
GROUPS_AFTER = (61.0, 601.0)
"""When the server has heard T3 Code's lists of what is near Home again, and every other, also one that it wasn't given."""
VOLATILE = {"generated_at"}
"""When a document was built: a new server builds it now."""


def differs(own: Any, new: Any, at: tuple[str, ...] = ()) -> tuple[str, str] | None:
    """Where the first difference is, without the numbers of a list, and what
    it is."""
    if isinstance(own, dict) and isinstance(new, dict):
        for name in sorted({*own, *new} - VOLATILE):
            if name not in own or name not in new:
                return "/".join((*at, name)[:3]), f"only {'a new' if name in new else 'the running'} server names it"
            if found := differs(own[name], new[name], (*at, name)):
                return found
        return None
    if isinstance(own, list) and isinstance(new, list):
        for one, other in zip(own, new, strict=False):
            if found := differs(one, other, at):
                return found
        if len(own) != len(new):
            return "/".join(at[:3]), f"the running server says {len(own)} and a new one {len(new)}: {json.dumps((own + new)[min(len(own), len(new))], ensure_ascii=False)[:160]}"
        return None
    if own != new:
        return "/".join(at[:3]), f"the running server says {json.dumps(own, ensure_ascii=False)[:160]} and a new one {json.dumps(new, ensure_ascii=False)[:160]}"
    return None


def apart_from(threads: set[str], document: Any) -> Any:
    """The document without what it says of these threads. The rail's numbers
    count them too, and only the first thread of a list has its ridge, which
    is another one without them."""
    if isinstance(document, dict):
        return {name: apart_from(threads, one) for name, one in document.items() if name not in {*threads, "ridge"} and not (name == "threads" and isinstance(one, int | str))}
    if isinstance(document, list):
        return [apart_from(threads, one) for one in document if not (isinstance(one, dict) and any(isinstance(value, str) and value in threads for value in one.values()))]
    return document


def splits_first(read: Iterable[str]) -> list[str]:
    """What a tab read, as it is asked for again: how a thread came to be is
    told in the numbers of its split, once there is one."""
    return sorted(read, key=lambda what: not what.startswith("split "))


def words_in(heard: dict[str, Any]) -> dict[str, Any]:
    """T3 Code's word on each thread, whenever it was heard."""
    return {thread: {**said, "at": 0} for thread, said in heard["words"].items()}


class Asks(Ground):
    """The ground, and the tabs that ask its server."""

    def anew(self) -> None:
        super().anew()
        self.tabs: list[Tab] = []

    def ask(self, origin: str, key: str, path: str, body: Body | None = None, follows: bool = False) -> Answer:
        """The server's answer."""
        return self.lets_time_go_on(lambda: self._ask(origin, key, path, body, follows))

    def _ask(self, origin: str, key: str, path: str, body: Body | None, follows: bool) -> Answer:
        connection = http.client.HTTPConnection("127.0.0.1", int(origin.rsplit(":", 1)[1]), timeout=ANSWERS)
        headers = {"X-Erudition-Key": key, "Origin": origin, "Content-Type": "application/json", **({"X-Erudition-Follows": "1"} if follows else {})}
        try:
            connection.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), headers)
            answer = connection.getresponse()
            said, is_json = answer.read(), "json" in (answer.getheader("Content-Type") or "")
        except OSError:
            return GONE
        finally:
            connection.close()
        return Answer(answer.status, json.loads(said) if is_json else len(said), answer.getheader("X-Erudition-Tag") or "")


@dataclass
class Try:
    """A world that steps are taken in, and what broke in it."""

    stage: Asks
    found: list[Finding] = field(default_factory=list)
    steps: list[Step] = field(default_factory=list)
    taken: set[str] = field(default_factory=set)
    """What the account lost: "part" of its access, or all of it ("whole")."""
    bound: dict[str, str] = field(default_factory=lambda: dict(world.THREADS))
    words: dict[str, Any] | None = None
    """T3 Code's words as the tabs were told of them last."""
    ledger: ledger.Ledger = field(default_factory=ledger.Ledger)

    def __post_init__(self) -> None:
        self.stage.anew()
        self.ledger.heeds_syncs(self.stage.vault, str(self.stage.vault.parent.resolve()), world.ACCOUNT, lambda: given(self.stage.vault, world.APPROVED).get(world.ACCOUNT, {}))
        self.ledger.others(self.disk())

    # --- asking -----------------------------------------------------------------------------

    def _named(self, tab: Tab) -> str:
        """The groups that T3 Code named last, as far as the server has heard,
        for the threads that the tab's account took over from the owner. It is
        told of its own threads with these, and the made-up T3 Code takes such
        a thread out of the owner's group in the moment of the takeover."""
        own = {thread for thread, account in self.bound.items() if account and account == tab.account and not world.THREADS[thread]}
        return json.dumps([name for thread, name in self.stage.heard()["named"].items() if thread in own]) if own and self.stage.pid else ""

    def ask(self, tab: Tab, path: str, body: Body | None = None, follows: bool = False, write: Write | None = None, named: str = "") -> Answer:
        """What the running server answers the tab: never what its account may
        not see, and never that it broke. `named`: `_named` as the question
        began that this load belongs to."""
        named += self._named(tab)
        said = self.stage.ask(self.stage.origin, tab.key, path, body, follows)
        name = path.removeprefix("/api/").partition("?")[0]
        if said is GONE and self.stage.pid:
            self._say("R4", f"{name}, as no answer comes", "every question is answered", f"{ANSWERS} seconds later there was no answer")
        if said.status == 500:
            is_held = bool(write and self._is_held(write)) or any(one in str(said.document) for one in holds.OWN)
            self._say("errors", f"{name}, while its file is held" if is_held else name, "every question is answered", f"500: {said.document}")
        if said.is_made and self.bound[tab.thread] != tab.account:
            self._say("R3", f"{name}, after its login ended", "a login ends once its thread goes to another account", "it is answered")
        if tab.account and said.document is not None:
            marks = hidden(*([world.LENT] if self.taken else []), *([world.OWN] if "whole" in self.taken else []))
            asked = json.dumps(body or {})
            for leaked in sorted(set(re.findall(marks, json.dumps(said.document)))):
                if leaked not in asked and leaked not in named:
                    self._say("R3", name, f"the work account isn't told “{leaked}”", "it is in the answer")
        return said

    def _say(self, rule: str, place: str, expected: str, seen: str) -> None:
        self.found.append(Finding(rule, f"server: {place}", expected, seen))

    def follow(self, tab: Tab) -> bool:
        """The question whether anything changed, and the loads after it, as
        the page asks once a second. Whether there was news."""
        have, named = {topic: tab.held[topic].tag if topic in tab.held else "" for topic in tab.topics()}, self._named(tab)
        said = self.ask(tab, "/api/changes", {"page": tab.page, "thread": tab.thread, "have": have})
        if not said.is_made:
            if said is not GONE:
                tab.is_out = tab.is_out or bool(tab.account and "whole" in self.taken) or self.bound.get(tab.thread) != tab.account
                tab.held = dict.fromkeys(tab.topics(), Answer(said.status, said.document))
            return False
        news = [topic for topic, tag in said.document["tags"].items() if tag != have[topic] or topic not in tab.held]
        for topic in news:
            kind, _, about = topic.partition(":")
            tab.held[topic] = self.ask(tab, *TOPIC[kind](about), follows=True, named=named)
        tab.held = {topic: tab.held[topic] for topic in tab.topics() if topic in tab.held}
        return bool(news)

    def disk(self) -> Files:
        return disk(self.stage)

    # --- steps ------------------------------------------------------------------------------

    def take(self, step: Step) -> bool | None:
        """Take a step, follow it as the tabs do, and compare. None when it
        wasn't possible."""
        tab = self.stage.tabs[step["tab"]] if step.get("tab", 99) < len(self.stage.tabs) else None
        if "tab" in step and tab is None or getattr(self, f"_{step['do']}")(step, tab) is None:
            return None
        self.steps.append(step)
        for tab in self.stage.tabs:
            self.follow(tab)
        news = self._goes_on(step.get("then", THEN))
        self._harms(self.disk())
        self.ledger.rights.clear()
        if step.get("then", THEN) >= QUIET and not self.stage.later and not self.found and self.stage.pid:
            self.stage.settle(0)
            self._compare(news)
            for places, afters in ((("thread/subagents",), PROGRESS_AFTER), (("active/grouped", "project/grouped"), GROUPS_AFTER)):
                for later in afters:
                    if any(one.place.removeprefix("server: ").startswith(places) for one in self.found):
                        self.found.clear()
                        self._compare(self._goes_on(later))
        return True

    def _goes_on(self, seconds: float) -> bool:
        """Time goes on, and the tabs ask as it does. Whether the last question had news."""
        news = False
        while seconds > 0:
            goes = 5.0 if seconds > 20 else min(1.0, seconds)
            self.stage.settle(goes)
            seconds -= goes
            news = any([self.follow(tab) for tab in self.stage.tabs])
        return news

    def _compare(self, news: bool) -> None:
        """Everything the tabs hold with what a new server says of it."""
        if news and any([self.follow(tab) for tab in self.stage.tabs]) and (tab := next((tab for tab in self.stage.tabs if self.follow(tab)), None)):
            return self._say("R4", "changes", "a document that nothing changed keeps its tag", f"at each question another one, for {tab.account or 'the owner'}")
        lives = [tab for tab in self.stage.tabs if not tab.is_out]
        heard = None
        for _ in range(3):
            was = words_in(self.stage.heard()) if lives else {}
            for tab in lives:
                for what in splits_first(tab.read):
                    kind, _, about = what.partition(" ")
                    tab.read[what] = self._ready(lambda key, path, body, tab=tab: self.ask(tab, path, body), "", kind, about)
            if any(what.startswith(("split ", "load-tree ")) for tab in lives for what in tab.read):
                self._goes_on(QUIET)  # what was asked can have split a thread anew, which the documents tell of
            heard = self._heard() if lives else None
            if heard is None or words_in(heard) == was:
                break  # a word that ran out since stands in what was read before
        if heard is None:
            return self._say("R4", "T3 Code's words", "they stand still once T3 Code says nothing new", "they were other ones at six looks") if lives else None
        groups = world.Groups.read(self.stage.vault.parent / "bin")
        for thread, said in heard["words"].items():  # a quiet thread's word can be older than the list, and a new server would hear both now
            said.update(groups.said(thread))
        if world.tells_groups(self.stage.vault.parent / "bin"):  # a new server asks for the list only when a session wrote lately, by the real clock, and the walk's own is months behind
            heard["groups"] = {thread: groups.said(thread) for thread in groups.of}
        new = self.stage.fork({"version": self.stage.version, "heard": heard, "logins": [[tab.account or "personal", tab.thread] for tab in lives]})
        until = time.monotonic() + HEARS
        try:
            for tab, key in zip(lives, new["keys"], strict=True):
                for topic, held in tab.held.items():
                    kind, _, about = topic.partition(":")
                    self._same(kind, about, *self._with_groups(held, until, lambda key=key, kind=kind, about=about: self.stage.ask(new["origin"], key, *TOPIC[kind](about))), is_told=bool(held.tag))
                for what in splits_first(tab.read):
                    kind, _, about = what.partition(" ")
                    self._same(kind, about, *self._with_groups(tab.read[what], until, lambda key=key, kind=kind, about=about: self._ready(
                        lambda key, path, body: self.stage.ask(new["origin"], key, path, body), key, kind, about)))
        finally:
            with suppress(ProcessLookupError):
                os.killpg(new["pid"], signal.SIGKILL)

    def _heard(self) -> dict[str, Any] | None:
        """T3 Code's words, once the tabs know them all: they come when they
        come, in real time. None when they never stand still."""
        for _ in range(6):
            heard = self.stage.heard()
            if words_in(heard) != self.words:
                self.words = words_in(heard)
                self._goes_on(1.5)  # two questions at one moment get one look at everything
            for tab in self.stage.tabs:
                self.follow(tab)
            self.stage.rests()
            now = self.stage.heard()
            if words_in(now) == self.words:
                return now
        return None

    def _with_groups(self, own: Answer, until: float, ask: Callable[[], Answer]) -> tuple[Answer, Answer]:
        """What the running server said and what a new one says, which hears T3
        Code's groups while it answers, `until` then. While T3 Code gives no answer, only the
        running one can know them, and neither is held to them."""
        while True:
            new = ask()
            if not own.is_made or not new.is_made or "grouped" not in own.document:
                return own, new
            if not world.tells_groups(self.stage.vault.parent / "bin"):
                return replace(own, document={**own.document, "grouped": []}), replace(new, document={**new.document, "grouped": []})
            if own.document["grouped"] == new.document["grouped"] or time.monotonic() > until:
                return own, new
            time.sleep(0.01)

    @staticmethod
    def _ready(ask: Callable[[str, str, Body | None], Answer], key: str, kind: str, about: str) -> Answer:
        """An answer that is counted in the background, once it is ready."""
        until = time.monotonic() + 5
        while True:
            said = ask(key, *READS[kind](about))
            inner = said.document.get("inputs", said.document) if said.is_made else None
            if not isinstance(inner, dict) or inner.get("state") != "reading" or time.monotonic() > until:
                return said
            time.sleep(0.005)

    def _same(self, kind: str, about: str, own: Answer, new: Answer, is_told: bool = True) -> None:
        """`is_told`: whether a page that holds this can hear that it changed."""
        thread = about.split(" ")[0]
        of = [thread] if thread in world.THREADS else world.THREADS if kind in ("home", "active", "project") else ()
        """Home, the working threads and a project tell of every thread."""
        gone = {one for one in of if around.transcript(self.stage, one) is None}
        found = differs(own.document, new.document)
        if gone and (found or own.status != new.status) and (thread in gone or own.status == new.status and not differs(apart_from(gone, own.document), apart_from(gone, new.document))):
            return self._say("R4", f"{kind}, after its transcript was deleted", "what a new server says", "the running server says what stood in it")
        if not is_told and own.status == new.status == 200 and found:
            is_barred = any(self.bound[one] and self.bound[one] not in given(self.stage.vault, world.APPROVED) for one in of)
            return self._say("R4", f"{kind}, as a thread's account isn't in the approved access" if is_barred else f"{kind}, as its server never says that it changed", "what a new server says", found[1])
        if own.status != new.status:
            return self._say("R4", kind, f"the answer a new server gives, {new.status}", f"{own.status}: {json.dumps(own.document, ensure_ascii=False)[:160]}")
        if found:
            self._say("R4", "/".join(filter(None, (kind, found[0]))), "what a new server says", found[1])
        return None

    # --- what a tab does ----------------------------------------------------------------------

    def _open(self, step: Step, _: Tab | None) -> bool | None:
        account, thread = step["account"], step["thread"]
        if not self.stage.pid or len(self.stage.tabs) >= MOST_TABS or self.bound[thread] != account or account and "whole" in self.taken:
            return None
        link = (self.stage.order("login-link", {"account": account or "personal", "thread": thread}) or {})["link"]
        said = self.stage.ask(self.stage.origin, "", "/api/login", {"token": link.partition("#login=")[2]})
        tab = Tab(account, thread, said.document["key"], f"walk-{len(self.stage.tabs)}", world.BAKERY)
        self.stage.tabs.append(tab)
        self.ask(tab, "/api/home")
        return True

    def _show(self, step: Step, tab: Tab | None) -> bool | None:
        assert tab
        if step["path"] in (tab.project, tab.viewed or tab.thread) or tab.account and step["path"] in world.THREADS:
            return None
        if step["path"] in world.THREADS:
            tab.viewed = step["path"]
        else:
            tab.project = step["path"]
        return True

    def _read(self, step: Step, tab: Tab | None) -> bool | None:
        assert tab
        if not self.stage.pid:
            return None
        kind, _, about = step["what"].partition(" ")
        tab.read.pop(step["what"], None)
        tab.read[step["what"]] = self.ask(tab, *READS[kind](about))
        for old in list(tab.read)[:-MOST_READ]:
            del tab.read[old]
        return True

    def _write(self, step: Step, tab: Tab | None) -> bool | None:
        assert tab
        found = dict(writes(tab, step.get("n", 0), self.today(), self.disk()))
        if not self.stage.pid or step["what"] not in found:
            return None
        tab.last = found[step["what"]](step.get("text", ""))
        self._send(tab, tab.last)
        return True

    def _again(self, step: Step, tab: Tab | None) -> bool | None:
        """The answer was lost, and the page sends the same once more. A
        compaction it never sends again by itself."""
        assert tab
        if not self.stage.pid or tab.last is None or tab.last.path == "/api/compact":
            return None
        self._send(tab, tab.last, is_again=True)
        return True

    def today(self) -> str:
        return around.now(self.stage).astimezone().date().isoformat()

    def _is_held(self, write: Write) -> bool:
        """Whether another program holds a file that this writes."""
        own = {Path(path).relative_to(self.stage.vault.parent).as_posix() for path in holds.OWN}
        return any(right.files.fullmatch(rel) for right in write.may for rel in own)

    def _send(self, tab: Tab, write: Write, is_again: bool = False) -> None:
        self.stage.rests()
        self._harms(was := self.disk())
        if not is_again:
            tab.before = len(self.steps), was
        self.ledger.rights = list(write.may)
        said = self.ask(tab, write.path, write.body, write=write)
        self._harms(now := self.disk())
        self.ledger.rights.clear()
        name = write.path.removeprefix("/api/")
        if said.is_made and write.is_done(said.document):
            if is_again and notes(was) == notes(now):  # the first one did it: nothing else happened since then?
                is_next, was = tab.before[0] == len(self.steps) - 1, tab.before[1]
            else:
                is_next = True
            if self._is_held(write) or not is_next:
                return
            if problem := write.holds(was, now):
                self._say("R2", name, "what the answer says is done is so on the disk", problem)
        elif changed := [rel for rel in {**notes(was), **notes(now)} if was.get(rel) != now.get(rel)]:
            self._say("R2", name, f"nothing is written when the answer is {json.dumps(said.document, ensure_ascii=False)[:120]}", f"{changed[0]} changed")

    def _harms(self, now: Files) -> None:
        """What changed since the last look, and nobody asked for."""
        for harm in self.ledger.harms(now, self.stage.pushed):
            self._say("R2", harm.place, "nothing else on the disk changes", harm.seen)

    # --- what happens around it --------------------------------------------------------------

    def _wait(self, step: Step, _: Tab | None) -> bool:
        return True

    def _night(self, step: Step, _: Tab | None) -> bool:
        """The tabs ask in the last seconds of the day, and midnight comes second by second."""
        self.stage.jump(around.to_midnight(self.stage) - 4)
        self._goes_on(6)
        return True

    def _server(self, step: Step, _: Tab | None) -> bool | None:
        what = step["what"]
        if (what == "starts") == bool(self.stage.pid):
            return None
        if what != "starts":
            self.stage.kill()
        if what != "is killed":
            self.stage.start(f"99.{len(self.steps)}" if what == "comes back in a new version" else None)
        return True

    def _outside(self, step: Step, _: Tab | None) -> bool | None:
        began = time.time() - 0.01
        self.stage.about = step.get("about", "")
        self._harms(self.disk())
        try:
            wrote = around.OUTSIDE[step["what"]](self.stage, step["n"])
        except PermissionError:  # another program can't write what is held either
            wrote = None
        if wrote is None:
            return None
        around.date(self.stage, began)
        self.ledger.others(self.disk())
        self.taken = LOSES.get(step["what"], lambda taken: taken)(self.taken)
        return True

    def _bind(self, step: Step, _: Tab | None) -> bool | None:
        thread, account = step["thread"], step["account"]
        if self.bound[thread] == account:
            return None
        self.bound[thread] = account
        self._harms(self.disk())
        around.bind(self.stage, thread, account)
        self.ledger.others(self.disk())
        return True


LOSES: dict[str, Callable[[set[str]], set[str]]] = {
    "the account's access is taken away": lambda taken: {*taken, "whole"}, "the approved access is broken": lambda taken: {*taken, "whole"},
    "a part of its access is taken away": lambda taken: {"part"}, "its access is given back": lambda taken: set(),
}


def play(stage: Asks, steps: Iterable[Step], wanted: Name | None = None, is_known: Callable[[Name], Any] | None = None, tell: Callable[[int], None] = lambda _: None) -> tuple[Finding | None, Try]:
    """Take these steps in a new world, and `tell` how many were taken. The
    first finding, or the first one named `wanted`; what `is_known` is passed over."""
    one = Try(stage)
    for number, step in enumerate(steps, 1):
        one.take(step)
        tell(number)
        if found := first(one, wanted, is_known):
            return found, one
    return None, one


def first(one: Try, wanted: Name | None = None, is_known: Callable[[Name], Any] | None = None) -> Finding | None:
    """The finding of the last step, named after it. The others are dropped."""
    found, one.found = [each.after(name_of(one.steps[-1])) for each in one.found], []
    return next((each for each in found if (is_it(each.name, wanted) if wanted else not (is_known and is_known(each.name)))), None)


def name_of(step: Step) -> str:
    """A step without what differs from try to try."""
    match step["do"]:
        case "outside":
            return step["what"]
        case "server":
            return f"the server {step['what']}"
        case "read" | "write":
            return f"{step['do']} {step['what'].partition(' ')[0]}"
        case other:
            return other


# --- the walk -----------------------------------------------------------------------------------


@dataclass
class Walker:
    """Walks one after another until it is told to stop."""

    make_stage: Callable[[], Asks]
    seed: str
    is_known: Callable[[Name], Any]
    say: Callable[[dict[str, Any]], None]
    is_over: Callable[[], bool]
    is_late: Callable[[], bool]
    walks: int = 0
    """After how many it stops; 0: when it is over."""
    map: Map = field(default_factory=Map.load)
    done: Counter[tuple[str, str]] = field(default_factory=Counter)
    told: set[Name] = field(default_factory=set)
    same: dict[Name, Name] = field(default_factory=dict)
    due: deque[tuple[int, str]] = field(default_factory=deque)
    """What a tab does next, on its way to a button that it seldom has."""
    later: deque[Step] = field(default_factory=deque)
    """What can only happen now, beside the server."""
    number: int = 0

    def run(self) -> None:
        stage = self.make_stage()
        while not self.is_over() and (not self.walks or self.number < self.walks):
            self.number += 1
            try:
                self._walk(stage)
            except Exception as error:  # noqa: BLE001 — a walk that breaks is told of, and the next one begins
                self.say({"lost": "".join(traceback.format_exception(error))[-3000:]})
                stage.close()
                stage = self.make_stage()
        stage.close()

    def _walk(self, stage: Asks) -> None:
        lot = random.Random(f"{self.seed}/{self.number}")
        one, seen = Try(stage), set()
        self.due.clear()
        self.later.clear()
        for at in range(STEPS):
            if self.is_over():
                return
            step = self.next(one, lot, at)
            if step is None:
                continue
            began = time.monotonic()
            self.say({"begins": step})
            if not one.take(step):
                continue
            account = stage.tabs[step["tab"]].account if "tab" in step else ""
            for who in [account] if "tab" in step else {tab.account for tab in stage.tabs}:
                self.done[name_of(step), who] += 1
            after = {"a subagent begins": ("a subagent goes on", "a subagent ends"), "a thread asks": ("a thread is answered",)}.get(step.get("what", ""), ())
            self.later.extend({**step, "what": what} for what in after if lot.random() < 0.8)
            found = [each.after(name_of(step)) for each in one.found]
            one.found.clear()
            self.say({"step": step, "walk": self.number, "took": time.monotonic() - began, "found": [each.name for each in found]})
            for each in found:
                name = self.same.get(each.name, each.name)
                if (each.rule, each.place) in seen or name in self.told or self.is_known(name):
                    self.say({"again": name})
                    seen.add((each.rule, each.place))
                    continue
                return self._new(stage, each, list(one.steps))
        self.say({"walked": self.number, "done": [[*name, count] for name, count in self.done.items()], "missed": [], "how": []})

    def next(self, one: Try, lot: random.Random, at: int) -> Step | None:
        """What comes next: of what is possible, one of what was done least."""
        stage, tabs = one.stage, one.stage.tabs
        if not tabs or at == 1 and lot.random() < 0.7 or len(tabs) < MOST_TABS and lot.random() < 0.04:
            account = lot.choice(("", world.ACCOUNT))
            return {"do": "open", "account": account, "thread": lot.choice([thread for thread, who in one.bound.items() if who == account] or ["thread-garden"])}
        tab = lot.randrange(len(tabs))
        if self.due and stage.pid:
            tab, what = self.due.popleft()
            if step := self._asked(one, tab, what, lot, at):
                return step
            self.due.clear()
        if self.later and lot.random() < 0.6:
            return self.later.popleft()
        kind = lot.choices(("outside", "read", "write", "again", "show", "server", "wait", "night", "bind"), (36, 20, 20, 2, 5, 5, 6, 1, 5))[0]
        last = one.steps[-1] if one.steps else {}
        if last.get("what") in LATER and lot.random() < 0.3:
            kind = "wait"
        step: Step | None = None
        match kind:
            case "outside":
                names = [one["what"] for one in self.map.without_a_page if one["do"] == "outside"]
                step = {"do": "outside", "what": self._least(lot, names, "", "{}"), "n": lot.randrange(10**4),
                        **({"about": lot.choice((tabs[tab].shown, tabs[tab].project))} if lot.random() < 0.6 else {})}
            case "read":
                them = reads(tabs[tab])
                if tabs[tab].account:
                    del them["access"]
                them = {kind: abouts for kind, abouts in them.items() if abouts}
                step = {"do": "read", "tab": tab, "what": lot.choice(them[self._least(lot, list(them), tabs[tab].account, "read {}")])}
            case "write":
                what = self._least(lot, sorted({what.partition(" ")[0] for what, _ in writes(tabs[tab], 0, one.today())} | FIRST.keys()), tabs[tab].account, "write {}")
                step = self._asked(one, tab, f"write {what}", lot, at)
                if step is None:
                    first, *then = *FIRST[what], f"write {what}"
                    self.due.extend((tab, each) for each in then)
                    step = self._asked(one, tab, first, lot, at)
            case "again":
                step = {"do": "again", "tab": tab}
            case "show":
                step = {"do": "show", "tab": tab, "path": lot.choice((*NOTES, *(world.THREADS if not tabs[tab].account else ())))}
            case "server":
                step = {"do": "server", "what": lot.choice(("starts again", "comes back in a new version", "is killed"))}
            case "wait":
                step = {"do": "wait", "then": lot.choice((16.0, 31.0, 130.0))}
            case "night":
                step = {"do": "night"}
            case "bind":
                step = {"do": "bind", "thread": tabs[tab].shown if lot.random() < 0.6 else lot.choice(list(one.bound))}
                step["account"] = "" if one.bound[step["thread"]] else world.ACCOUNT
        if not stage.pid and lot.random() < 0.6:
            step = {"do": "server", "what": "starts"}
        if step and "then" not in step and lot.random() < 0.25:
            step["then"] = lot.choice((0, 1.0, 7.0))
        return step

    def _asked(self, one: Try, tab: int, what: str, lot: random.Random, at: int) -> Step | None:
        """A read or a write of that kind, None when the tab has no button for it."""
        do, _, kind = what.partition(" ")
        shown = one.stage.tabs[tab]
        them = reads(shown).get(kind, []) if do == "read" else [what for what, _ in writes(shown, 0, one.today()) if what.partition(" ")[0] == kind]
        if not them:
            return None
        return {"do": do, "tab": tab, "what": lot.choice(them), **({"text": (world.LONG_TEXT if lot.random() < 0.3 else "{}").format(f"typedx{at}n{self.number}x"), "n": at} if do == "write" else {})}

    def _least(self, lot: random.Random, them: list[str], account: str, name: str) -> str:
        lot.shuffle(them)
        return lot.choice(sorted(them, key=lambda one: self.done[name.format(one), account])[:6])

    def _new(self, stage: Asks, one: Finding, steps: list[Step]) -> None:
        def tell(number: int) -> None:
            self.say({"tries": number})

        def plays(them: list[Step], name: Name) -> tuple[list[Step], Finding] | None:
            found, played = play(stage, them, name, tell=tell)
            return (played.steps, found) if found else None

        opened = [step for step in steps if step["do"] == "open"]
        begins = ([*opened, *(step for step in steps[-last:] if step["do"] != "open")] for last in (1, 2, 4))
        short = shorten(plays, one.name, steps, begins, simpler, self.is_late)
        self.told.add(one.name)
        if short is None:
            self.say({"once": one.__dict__, "steps": steps})
            return
        path, found = short
        if found.name != one.name and (found.name in self.told or self.is_known(found.name)):
            self.say({"again": found.name})
            return
        self.told.add(found.name)
        held = sum(play(stage, path, found.name, tell=tell)[0] is not None for _ in range(3))
        self.say({"new": found.__dict__, "steps": path, "held": held, "walk": self.number, "of": len(steps)})


def simpler(step: Step) -> Iterator[Step]:
    if "then" in step:
        yield {key: value for key, value in step.items() if key != "then"}
    if "about" in step:
        yield {key: value for key, value in step.items() if key != "about"}
    if step["do"] == "outside" and step["n"] > 5:
        yield from ({**step, "n": n} for n in range(3))
    if step["do"] == "write" and step["what"].split(" ")[0] in ("approve", "discard", "tick", "untick", "move", "set", "turn", "seen", "sync", "refresh", "fold-group") and "text" in step:
        yield {key: value for key, value in step.items() if key not in ("text", "n")}
