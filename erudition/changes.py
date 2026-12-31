"""The documents a running page server keeps, so that the page can ask "has
anything changed?" once a second (v21 D6, D7).

`Documents.ask` gives a viewer's document of a topic: the kept one while all
it was built from is as it was, else one built now. Its builder gets a
`Sources` and names on it each thing it is about to read. The next asker looks
at the same names again (`Look`), and one that gives something else makes the
document old. So does a moment the builder named, and local midnight.

What is on the disk is looked at once for everyone, by its path. All else a
builder asks for (`Sources.value`) is kept for one viewer: it can depend on
who asks. A file that is there and couldn't be read is seen here, whatever
the reader made of it: that document serves until the next look, no longer.

A document's `tag` is a hash of what its viewer would get. It changes only
when that does, and says nothing of what the viewer can't see.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import itertools
import json
import threading
import time
from collections.abc import Callable, Hashable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from stat import S_ISREG
from typing import Any, TypeVar, cast

from erudition import access
from erudition.manifest import DEFAULT_MANIFEST_PATH
from erudition.vaultscan import Asked, Derived, Disk, Kept, Listing, Scan, Stamp, isnt_there

T = TypeVar("T")

DOCUMENTS_KEPT = 64
UNASKED = 600.0
LOOK_AGAIN = dt.timedelta(seconds=15)
READ_AGAIN = 1.0
"""Seconds until a question on a kept look has a document built again that
couldn't be read or built, though nothing it is made of changed."""
TAG_DIGITS = 32


class NotBuilt(Exception):
    """A document couldn't be built; `why` is what its builder raised."""

    def __init__(self, why: Exception):
        super().__init__(f"{type(why).__name__}: {why}")
        self.why = why


class _Values:
    """What one viewer's builders asked for in a look, each as it was first
    found."""

    def __init__(self, table: access.AccessTable | None = None, found: dict[Hashable, object] | None = None):
        self.table, self._found = table, found or {}

    def at(self, name: Hashable, see: Callable[[], T]) -> T:
        if name not in self._found:
            self._found.setdefault(name, see())
        return cast(T, self._found[name])

    def without(self, name: Hashable) -> _Values:
        return _Values(self.table, {one: found for one, found in list(self._found.items()) if one != name})


class Look:
    """The world as it was found from one moment on: the vault's `scan`, the
    `disk`, and beside them each viewer's own values. One that is `kept` was
    begun before its asker came, so it says only whether something changed: what
    is built takes a look of its own. One that is `spent` had a document built
    on it, which takes a while."""

    def __init__(self, number: int, began: float, scan: Scan, disk: Disk | None = None):
        self.number, self.began, self.scan, self.disk = number, began, scan, disk or Disk()
        self.kept = self.spent = False
        self._values: dict[str, _Values] = {}

    def for_later(self) -> Look:
        """This look, for one who comes after it began."""
        other = Look(self.number, self.began, self.scan, self.disk)
        other.kept, other._values = True, self._values
        return other

    def values_of(self, viewer: str, table: access.AccessTable | None) -> _Values:
        """The viewer's values with this access: with another, none is taken over."""
        kept = self._values.get(viewer)
        if kept is None or kept.table != table:
            kept = self._values[viewer] = _Values(table)
        return kept

    def without(self, name: Hashable, number: int) -> Look:
        """The same look, but for the value `name`: that is asked for again.
        It may be old by now, so it counts as `spent`."""
        other = Look(number, self.began, self.scan, self.disk)
        other.spent = True
        other._values = {viewer: values.without(name) for viewer, values in list(self._values.items())}
        return other


class Sources:
    """What one document is built from. The builder names each thing before
    it reads it, so that a change meanwhile makes the document old. `scan`
    holds the vault, whose files need no naming. `parts` keeps what was made
    for this document's earlier builds with the same access. `now` is the
    moment of the build. `Sources()` is for a build that nobody keeps: it
    names nothing and has no `scan`."""

    def __init__(self, look: Look | None = None, values: _Values | None = None, parts: Derived | None = None,
                 now: dt.datetime | None = None):
        self.parts, self.now = parts or Derived(), now or _now()
        self.scan: Scan | None = look.scan if look else None
        self.asked = Asked(look.disk) if look else None
        self._values = values or _Values()
        self.named: dict[Hashable, tuple[Callable[[], object], object]] = {}
        self._read: set[str] = set()
        self._settled = True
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
        """What `see` gives now, for this viewer. It is asked again at each
        look, so it is quick, and it keeps nothing of this build that can get
        old. What lies on the disk is named by its path instead."""
        if self.asked is None:
            return see()
        found = self._values.at(name, see)
        self.named[name] = see, found
        return found

    def file(self, path: Path) -> Stamp | None:
        """The document is built from this file, or from its not being there."""
        found = self.stamp(path)
        self._will_read({path: found})
        return found

    def folder(self, path: Path) -> dict[Path, Stamp | None]:
        """The document is built from every file right in this folder."""
        found = self.stamps(path)
        self._will_read(found)
        return found

    def stamp(self, path: Path) -> Stamp | None:
        """As `file`, for one the build doesn't read, or reads through
        `made` alone."""
        found: Stamp | None = self.asked.at("file", str(path)) if self.asked else None
        return found

    def stamps(self, path: Path) -> dict[Path, Stamp | None]:
        """As `folder`, for one whose files the build doesn't read, or reads
        through `made` alone."""
        listing: Listing | None = self.asked.at("folder", str(path)) if self.asked else None
        return {path / name: stamp for name, stamp in listing.entries} if listing else {}

    def made(self, name: Hashable, files: Mapping[Path, Stamp | None], make: Callable[[], T], on: object = None) -> T:
        """What `make` reads from `files`, whose stamps the caller has from
        here. It is kept in `parts` until one has another stamp or `on`,
        whatever else it is made from, is no longer equal."""
        def anew() -> T:
            self._will_read(files)
            return make()

        return self.parts.once(name, (on, files), anew)

    def reads(self, path: Path) -> None:
        """The build reads this file if it is there, and something else that
        was named tells when it changes."""
        if self.asked is not None:
            self._will_read({path: stamp(path)})

    def _will_read(self, files: Mapping[Path, Stamp | None]) -> None:
        for path in (str(path) for path, found in files.items() if found and S_ISREG(found.kind)):
            if path not in self._read:
                self._read.add(path)
                self._settled = _opens(path) and self._settled

    def names(self, path: Path) -> tuple[tuple[str, bool], ...]:
        """The document is built from what this folder holds: each name, and
        whether it is a folder."""
        if self.asked is None:
            return ()
        listing: Listing = self.asked.at("names", str(path))
        return listing.entries

    def place(self, path: Path) -> str:
        """The document is built from where this path really leads."""
        return str(self.asked.at("file place", str(path))) if self.asked else ""

    def changes_at(self, moment: dt.datetime) -> None:
        """The document says something else from `moment` on, by the clock.
        One that has passed at the build says nothing."""
        if moment > self.now:
            self.until = min(self.until, moment) if self.until else moment

    def part_failed(self, why: BaseException) -> None:
        """A part couldn't be built. One that couldn't be read is tried again
        at the next look, any other in a moment."""
        if _is_a_failed_read(why):
            self._settled = False
        self.changes_at(self.now + LOOK_AGAIN)

    def found(self) -> tuple[object, ...]:
        """All that was named so far, as it was found: what is made of it
        and of the vault alone can be kept in `parts` on this."""
        return (self.scan.version if self.scan else None, *(self.asked.found.values() if self.asked else ()),
                *(found for _, found in self.named.values()))

    def was_read(self) -> bool:
        """Whether all that the build read could be opened, before it was
        read and now. Many a reader answers alike for a file it can't open
        and for one that isn't there."""
        return self._settled and all(map(_opens, self._read))


def _opens(path: str) -> bool:
    try:
        with Path(path).open("rb"):
            return True
    except (OSError, ValueError):
        return False


def _is_a_failed_read(why: BaseException | None) -> bool:
    seen: list[BaseException] = []
    while why is not None and why not in seen:
        if isinstance(why, OSError) and not isnt_there(why):
            return True
        seen.append(why)
        why = why.__cause__ or why.__context__
    return False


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
    """A document, and when it is no longer what a build would give.
    `settled`: all it is built from could be read."""

    document: Document
    table: access.AccessTable | None
    look: int
    ended: float
    vault: int
    asked: Asked
    named: dict[Hashable, tuple[Callable[[], object], object]]
    settled: bool
    at: dt.datetime
    until: dt.datetime

    def holds(self, table: access.AccessTable | None, look: Look, values: _Values, now: dt.datetime) -> bool:
        """Whether the document is what a build would give the viewer whose
        access `table` is, as `look` found the world or later."""
        if self.table != table or _day(self.at) != _day(now) or not self.at <= now < self.until:
            return False
        if self.look >= look.number:
            return self.look > look.number or self._is_as(look, values)
        return (self.settled or _was_just_tried(self.ended, look)) and self._is_as(look, values)

    def _is_as(self, look: Look, values: _Values) -> bool:
        try:
            return self.vault == look.scan.version and self.asked.is_as(look.disk) and all(
                values.at(name, see) == found for name, (see, found) in self.named.items())
        except Exception:  # noqa: BLE001
            return False


def _was_just_tried(ended: float, look: Look) -> bool:
    return look.kept and time.monotonic() - ended < READ_AGAIN


@dataclass(frozen=True)
class _Failed:
    """A build that failed at `ended`, for a viewer with this access."""

    why: Exception
    table: access.AccessTable | None
    look: int
    ended: float


@dataclass
class _Slot:
    """One viewer's document of one topic. It `is_sure` when its files lay
    where they were judged to while it was read: it was built right after a
    look, or a look that began later found the same. `tag`: the last one."""

    asked: float
    built: _Built | None = None
    is_sure: bool = False
    tag: str | None = None
    failed: _Failed | None = None
    table: access.AccessTable | None = None
    parts: Derived = field(default_factory=Derived)
    lock: threading.Lock = field(default_factory=threading.Lock)


class Documents:
    """The last document of each viewer and topic, `DOCUMENTS_KEPT` at most,
    and none that nobody asked for in `UNASKED` seconds. `vault` counts what
    was read, `built` the documents built. One came out other than before at
    `changed_at`."""

    def __init__(self, vault: Path, manifest_path: str = DEFAULT_MANIFEST_PATH):
        self.vault = Kept(vault, manifest_path)
        self.built, self.changed_at = 0, float("-inf")
        self._slots: dict[tuple[str, str], _Slot] = {}
        self._numbers = itertools.count(1)
        self._look: Look | None = None
        self._lock, self._looking = threading.Lock(), threading.Lock()

    def look(self, max_age: float = 0) -> Look:
        """The world from now on, or as a look that began in the last
        `max_age` seconds found it. Askers of the same moment share one."""
        came = time.monotonic()
        since = came - max_age
        with self._looking:
            # platform: Windows' clock stands still for 15.6 ms at a time (Python 3.11 and 3.12), so a look that began at `since` can be older.
            if self._look is None or self._look.began <= since:
                began = time.monotonic()
                self._look = Look(next(self._numbers), began, self.vault.scan())
            elif self._look.began <= came:
                return self._look.for_later()
            return self._look

    def look_again(self, name: Hashable) -> Look:
        """The world as it was last looked at, but for the value `name`,
        which this server has just changed itself."""
        look = self.look(float("inf"))
        with self._looking:
            self._look = (self._look or look).without(name, next(self._numbers))
            return self._look

    def ask(self, viewer: str, topic: str, table: access.AccessTable | None, build: Builder, look: Look | None = None) -> Document:
        """The `viewer`'s document of `topic`, at least as new as `look` (now,
        without one). `table`: the viewer's access as this request found it,
        None for the personal account. Those who ask while it is built wait
        for that build. One that fails raises `NotBuilt` for each of them,
        and is tried again at the next look (`READ_AGAIN`). A look that was kept says
        only whether anything changed: whose a file is, is judged by a look, so
        what is read is read right after one."""
        came = time.monotonic()
        look = look or self.look()
        slot = self._slot(viewer, topic)
        values = look.values_of(viewer, table)
        with slot.lock:
            now = _now()
            if slot.built and slot.built.holds(table, look, values, now):
                slot.is_sure = slot.is_sure or look.began > slot.built.ended
                return slot.built.document
            failed = slot.failed
            if failed and failed.table == table and (came < failed.ended or look.number <= failed.look or _was_just_tried(failed.ended, look)):
                raise NotBuilt(failed.why)
            if look.kept:
                look = self.look()
                values = look.values_of(viewer, table)
            slot.built, slot.failed, slot.is_sure = None, None, not look.spent
            look.spent = True
            if slot.table != table:
                slot.table, slot.parts = table, Derived()
            try:
                slot.built = self._build(build, table, look, values, slot.parts, now)
            except Exception as exc:  # noqa: BLE001
                slot.parts = Derived()
                slot.failed = _Failed(exc.with_traceback(None), table, look.number, time.monotonic())
                raise NotBuilt(exc) from None
            if not slot.built.settled:
                slot.parts = Derived()
            if slot.built.document.tag != slot.tag:
                slot.tag, self.changed_at = slot.built.document.tag, time.monotonic()
            return slot.built.document

    def ask_after(self, viewer: str, topic: str, table: access.AccessTable | None, build: Builder, max_age: float) -> Document:
        """As `ask`, for a load that follows from the answer to a question:
        what the question found in the last `max_age` seconds is new enough,
        if all of it could be read and `is_sure`."""
        look, slot = self.look(max_age), self._slot(viewer, topic)
        with slot.lock:
            will_do = slot.built is not None and slot.built.settled and slot.is_sure
        return self.ask(viewer, topic, table, build, look if will_do or not look.kept else None)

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

    def _build(self, build: Builder, table: access.AccessTable | None, look: Look, values: _Values, parts: Derived,
               now: dt.datetime) -> _Built:
        with self._lock:
            self.built += 1
        sources = Sources(look, values, parts, now)
        assert sources.asked is not None
        content = build(sources)
        parts.drop_unasked()
        body = json.dumps({name: value for name, value in content.items() if name != "generated_at"}, ensure_ascii=False)
        document = Document(content, tag_of(body) if sources.to_load else "", body, sources.beside)
        return _Built(document, table, look.number, time.monotonic(), look.scan.version, sources.asked, sources.named, sources.was_read(), now,
                      sources.until or _NEVER)


def tag_of(body: str) -> str:
    return hashlib.sha256(body.encode(errors="replace")).hexdigest()[:TAG_DIGITS]


_NEVER = dt.datetime.max.replace(tzinfo=dt.timezone.utc)


def _now() -> dt.datetime:
    return dt.datetime.now().astimezone()


def _day(moment: dt.datetime) -> tuple[dt.date, dt.timedelta | None]:
    return moment.date(), moment.utcoffset()


def stamp(path: Path) -> Stamp | None:
    """The file's stamp now; None when it isn't there."""
    found: Stamp | None = Disk().at("file", str(path))
    return found
