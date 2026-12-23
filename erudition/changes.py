"""The documents a running page server keeps, so that the page can ask "has
anything changed?" once a second (v21 D6, D7).

`Documents.ask` gives a viewer's document of a topic: the kept one while all
it was built from is as it was, else one built now. Its builder gets a
`Sources` and names on it each thing it is about to read. The next asker looks
at the same names again (`Look`), and one that gives something else makes the
document old. So does a moment the builder named, and local midnight.

A document's `tag` is a hash of what its viewer would get. It changes only
when that does, and says nothing of what the viewer can't see.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import itertools
import json
import os
import threading
import time
from collections.abc import Callable, Hashable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar, cast

from erudition import access
from erudition.manifest import DEFAULT_MANIFEST_PATH
from erudition.vaultscan import Derived, Kept, Scan, Stamp, stamp_of

T = TypeVar("T")

DOCUMENTS_KEPT = 64
UNASKED = 600.0
LOOK_AGAIN = dt.timedelta(seconds=15)
TAG_DIGITS = 32


class Look:
    """The world as it was found from one moment on: the vault's `scan`, and
    each other thing as it was when it was first asked for."""

    def __init__(self, number: int, began: float, scan: Scan):
        self.number, self.began, self.scan = number, began, scan
        self._found: dict[Hashable, object] = {}

    def at(self, name: Hashable, see: Callable[[], T]) -> T:
        """What `see` gives for `name`, the same for everyone with this look."""
        if name not in self._found:
            self._found.setdefault(name, see())
        return cast(T, self._found[name])

    def without(self, name: Hashable, number: int) -> Look:
        """The same look, but for `name`: that is looked at again."""
        other = Look(number, self.began, self.scan)
        other._found = {one: found for one, found in list(self._found.items()) if one != name}
        return other


class Sources:
    """What one document is built from. The builder names each thing before
    it reads it, so that a change meanwhile makes the document old. `scan`
    holds the vault, whose files need no naming. `parts` keeps what was made
    for this document's earlier builds with the same access. `now` is the
    moment of the build. `Sources()` is for a build that nobody keeps: it
    names nothing and has no `scan`."""

    def __init__(self, look: Look | None = None, parts: Derived | None = None, now: dt.datetime | None = None):
        self._look, self.parts, self.now = look, parts or Derived(), now or _now()
        self.scan: Scan | None = look.scan if look else None
        self.named: dict[Hashable, tuple[Callable[[], object], object]] = {}
        self.until: dt.datetime | None = None
        self.to_load = True
        """False for a document that says only that there is nothing."""
        self.beside: dict[str, Any] = {}
        """What the server keeps with the document and doesn't send."""

    @property
    def lock(self) -> access.AccessTable | access.LockProblem | None:
        """The vault's approved lock; None without a `scan`."""
        if self.scan is None:
            return None
        setup = self.scan.setup
        return self.value("lock", lambda: setup.lock)

    def value(self, name: Hashable, see: Callable[[], T]) -> T:
        """What `see` gives now. It is asked again at each look, so it is
        quick, and it keeps nothing of this build that can get old."""
        if self._look is None:
            return see()
        found = self._look.at(name, see)
        self.named[name] = see, found
        return found

    def file(self, path: Path) -> Stamp | None:
        """The document is built from this file, or from its not being there."""
        return self.value(("file", str(path)), lambda: stamp(path)) if self._look else None

    def folder(self, path: Path) -> tuple[tuple[str, Stamp | None], ...]:
        """The document is built from every file right in this folder."""
        return self.value(("folder", str(path)), lambda: _entries(path)) if self._look else ()

    def names(self, path: Path) -> tuple[str, ...]:
        """The document is built from what this folder holds, by name."""
        return self.value(("names", str(path)), lambda: _names(path)) if self._look else ()

    def changes_at(self, moment: dt.datetime) -> None:
        """The document says something else from `moment` on, by the clock.
        One that has passed at the build says nothing."""
        if moment > self.now:
            self.until = min(self.until, moment) if self.until else moment

    def part_failed(self) -> None:
        """A part couldn't be built, for a reason no name may show."""
        self.changes_at(self.now + LOOK_AGAIN)

    def found(self) -> tuple[object, ...]:
        """All that was named so far, as it was found: what is made of it
        and of the vault alone can be kept in `parts` on this."""
        return self.scan.version if self.scan else None, *(found for _, found in self.named.values())


@dataclass(frozen=True)
class Document:
    """`content` as it was built, which nobody changes, and `body`, its JSON.
    `tag` is "" when there is nothing to load."""

    content: dict[str, Any]
    tag: str
    body: str
    beside: dict[str, Any]

    def sent(self) -> bytes:
        """The answer with the moment of now: what is kept is true now. A
        transcript can hold half a character, which no UTF-8 can."""
        if "generated_at" not in self.content:
            return self.body.encode(errors="replace")
        return f'{{"generated_at": "{_now().isoformat(timespec="seconds")}", {self.body[1:]}'.encode(errors="replace")


Builder = Callable[[Sources], dict[str, Any]]


@dataclass(frozen=True)
class _Built:
    """A document, and when it is no longer what a build would give."""

    document: Document
    table: access.AccessTable | None
    look: int
    vault: int
    named: dict[Hashable, tuple[Callable[[], object], object]]
    at: dt.datetime
    until: dt.datetime

    def holds(self, table: access.AccessTable | None, look: Look, now: dt.datetime) -> bool:
        """Whether the document is what a build would give the viewer whose
        access `table` is, as `look` found the world or later."""
        if self.table != table or _day(self.at) != _day(now) or not self.at <= now < self.until:
            return False
        if self.look > look.number:
            return True
        try:
            return self.vault == look.scan.version and all(look.at(name, see) == found for name, (see, found) in self.named.items())
        except Exception:  # noqa: BLE001
            return False


@dataclass
class _Slot:
    """One viewer's document of one topic."""

    asked: float
    built: _Built | None = None
    table: access.AccessTable | None = None
    parts: Derived = field(default_factory=Derived)
    lock: threading.Lock = field(default_factory=threading.Lock)


class Documents:
    """The last document of each viewer and topic, `DOCUMENTS_KEPT` at most,
    and none that nobody asked for in `UNASKED` seconds. `vault` counts what
    was read, `built` the documents built."""

    def __init__(self, vault: Path, manifest_path: str = DEFAULT_MANIFEST_PATH):
        self.vault = Kept(vault, manifest_path)
        self.built = 0
        self._slots: dict[tuple[str, str], _Slot] = {}
        self._numbers = itertools.count(1)
        self._look: Look | None = None
        self._lock, self._looking = threading.Lock(), threading.Lock()

    def look(self, max_age: float = 0) -> Look:
        """The world from now on, or as a look that began in the last
        `max_age` seconds found it. Askers of the same moment share one."""
        since = time.monotonic() - max_age
        with self._looking:
            if self._look is None or self._look.began < since:
                began = time.monotonic()
                self._look = Look(next(self._numbers), began, self.vault.scan())
            return self._look

    def look_again(self, name: Hashable) -> Look:
        """The world as it was last looked at, but for `name`, which this
        server has just changed itself."""
        look = self.look(float("inf"))
        with self._looking:
            self._look = (self._look or look).without(name, next(self._numbers))
            return self._look

    def ask(self, viewer: str, topic: str, table: access.AccessTable | None, build: Builder, look: Look | None = None) -> Document:
        """The `viewer`'s document of `topic`, at least as new as `look` (now,
        without one). `table`: the viewer's access as this request found it,
        None for the personal account. Those who ask while it is built wait
        for that build. What `build` raises is raised, and nothing is kept."""
        look = look or self.look()
        slot = self._slot(viewer, topic)
        with slot.lock:
            now = _now()
            if slot.built is None or not slot.built.holds(table, look, now):
                slot.built = None
                if slot.table != table:
                    slot.table, slot.parts = table, Derived()
                slot.built = self._build(build, table, look, slot.parts, now)
            return slot.built.document

    def _slot(self, viewer: str, topic: str) -> _Slot:
        now = time.monotonic()
        with self._lock:
            slot = self._slots.pop((viewer, topic), None) or _Slot(now)
            slot.asked = now
            self._slots[viewer, topic] = slot
            for name, old in list(self._slots.items()):
                if now - old.asked > UNASKED or len(self._slots) > DOCUMENTS_KEPT:
                    del self._slots[name]
            return slot

    def _build(self, build: Builder, table: access.AccessTable | None, look: Look, parts: Derived, now: dt.datetime) -> _Built:
        with self._lock:
            self.built += 1
        sources = Sources(look, parts, now)
        content = build(sources)
        parts.drop_unasked()
        body = json.dumps({name: value for name, value in content.items() if name != "generated_at"}, ensure_ascii=False)
        document = Document(content, tag_of(body) if sources.to_load else "", body, sources.beside)
        return _Built(document, table, look.number, look.scan.version, sources.named, now, sources.until or _NEVER)


def tag_of(body: str) -> str:
    return hashlib.sha256(body.encode(errors="replace")).hexdigest()[:TAG_DIGITS]


_NEVER = dt.datetime.max.replace(tzinfo=dt.timezone.utc)


def _now() -> dt.datetime:
    return dt.datetime.now().astimezone()


def _day(moment: dt.datetime) -> tuple[dt.date, dt.timedelta | None]:
    return moment.date(), moment.utcoffset()


def stamp(path: Path) -> Stamp | None:
    """The file's stamp now; None when it isn't there."""
    looked = time.time_ns()
    try:
        return stamp_of(path.stat(), looked)
    except (OSError, ValueError):
        return None


def _names(path: Path) -> tuple[str, ...]:
    try:
        return tuple(sorted(os.listdir(path)))
    except (OSError, ValueError):
        return ()


def _entries(path: Path) -> tuple[tuple[str, Stamp | None], ...]:
    return tuple((name, stamp(path / name)) for name in _names(path))
