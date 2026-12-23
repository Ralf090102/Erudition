"""The vault as a running page server keeps it: read once, and after that only
the files that changed.

`Kept.scan` is `lint.scan_vault`'s answer for now. It walks the vault and
compares each file's stamp; a note whose stamp is the same isn't opened, and a
vault nothing changed in is the same `Scan` again. Whoever gets one reads the
notes from it and changes none: every asker shares them.

Hooks and commands read for themselves (`lint.scan_vault`): they end before a
second reading would come.
"""

from __future__ import annotations

import io
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NamedTuple, TypeVar, cast

from erudition import access, lint
from erudition.manifest import DEFAULT_MANIFEST_PATH
from erudition.vault import Vault

T = TypeVar("T")

_SECOND = 1_000_000_000
_FINE_TICK, _COARSE_TICK = _SECOND // 20, 2 * _SECOND


class Stamp(NamedTuple):
    """What tells one state of a file from another without opening it.
    `looked` is 0, but for a file written so shortly before the look that a
    write after it could leave the same time and size: then it is the moment
    of the look, so that no later look gives the same stamp."""

    mtime: int
    size: int
    changed: int
    looked: int


def stamp_of(stat: os.stat_result, looked: int) -> Stamp:
    """`looked`: `time.time_ns()` from before the file was looked at."""
    # platform: a file's time moves in ticks: up to 2 s on FAT and some network shares, whose times are whole seconds, and up to about 16 ms elsewhere.
    tick = _FINE_TICK if stat.st_mtime_ns % _SECOND else _COARSE_TICK
    may_hide_a_write = abs(looked - stat.st_mtime_ns) < tick
    return Stamp(stat.st_mtime_ns, stat.st_size, stat.st_ctime_ns, looked if may_hide_a_write else 0)


class Derived:
    """What was made from one state of the vault, kept as long as that is."""

    def __init__(self) -> None:
        self._made: dict[object, tuple[object, Any]] = {}
        self._asked: set[object] = set()

    def once(self, name: object, on: object, make: Callable[[], T]) -> T:
        """What `make` gives, made again only when `on`, whatever else it is
        made from, is no longer equal."""
        self._asked.add(name)
        found = self._made.get(name)
        if found is None or found[0] != on:
            found = self._made[name] = on, make()
        return cast(T, found[1])

    def drop_unasked(self) -> None:
        """Keep what was asked for since the last time, and nothing else."""
        self._made = {name: made for name, made in self._made.items() if name in self._asked}
        self._asked = set()


@dataclass
class Setup:
    """The files of the vault that aren't notes, as the page's documents use
    them: the manifest and the note interface (`declared`) and the approved
    `lock`, each read on first use."""

    declared: Vault
    derived: Derived = field(default_factory=Derived)
    _lock: access.AccessTable | access.LockProblem | None = None

    @property
    def lock(self) -> access.AccessTable | access.LockProblem:
        """One that couldn't be read for the moment is read again."""
        if self._lock is None or (isinstance(self._lock, access.LockProblem) and self._lock.transient):
            self._lock = access.load_lock(self.declared.path)
        return self._lock


@dataclass
class Scan(lint.VaultScan):
    """`data`: each note's bytes. `setup` stays the same while only notes
    change. `version` is another number for every state of the vault. `made`
    is what `each` made for the versions of the notes, over all the scans."""

    data: dict[str, bytes]
    setup: Setup
    version: int
    made: dict[str, dict[str, tuple[lint.Note, Any]]]
    derived: Derived = field(default_factory=Derived)

    def each(self, name: str, make: Callable[[lint.Note], T]) -> dict[str, T]:
        """What `make` gives for each note, made once for a version of it."""
        def all_made() -> dict[str, T]:
            before = self.made.get(name, {})
            now = {rel: kept if (kept := before.get(rel)) and kept[0] is note else (note, make(note))
                   for rel, note in self.notes.items()}
            self.made[name] = now
            return {rel: made for rel, (_, made) in now.items()}

        return self.derived.once(("each", name), None, all_made)

    def text(self, rel: str) -> str:
        """The note as `dailynote.read` gives it: OSError when it isn't there
        or couldn't be read, UnicodeDecodeError when it isn't UTF-8."""
        data = self.data.get(rel)
        if data is None:
            raise FileNotFoundError(f"{rel} isn't there or can't be read")
        return data.decode("utf-8").replace("\r\n", "\n")


class _Read(NamedTuple):
    stamp: Stamp
    data: bytes
    note: lint.Note


class Kept:
    """One vault's `Scan`, shared by every thread of the server. `walks` and
    `files_read` count what it cost."""

    def __init__(self, vault: Path, manifest_path: str = DEFAULT_MANIFEST_PATH):
        self.vault, self.manifest_path = Path(vault), manifest_path
        self.walks = self.files_read = 0
        self._lock = threading.Lock()
        self._walked = float("-inf")
        self._read: dict[str, _Read] = {}
        self._others: dict[str, Stamp] = {}
        self._scan: Scan | None = None

    def scan(self, max_age: float = 0) -> Scan:
        """The vault as it is now, or as a walk that began in the last
        `max_age` seconds found it. Those who ask while one walks wait for
        it, and share the next one."""
        since = time.monotonic() - max_age
        with self._lock:
            if self._scan is None or self._walked < since:
                self._walked = time.monotonic()
                self._scan = self._walk(self._scan)
            return self._scan

    def _walk(self, before: Scan | None) -> Scan:
        self.walks += 1
        looked = time.time_ns()
        files: dict[str, float] = {}
        others: dict[str, Stamp] = {}
        read: dict[str, _Read] = {}
        for rel, full, stat in lint._walk(self.vault):
            files[rel], stamp = stat.st_mtime, stamp_of(stat, looked)
            if not rel.endswith(".md"):
                others[rel] = stamp
            elif found := self._note(rel, full, stamp):
                read[rel] = found
        same_notes = [(rel, one.data) for rel, one in read.items()] == [(rel, one.data) for rel, one in self._read.items()]
        same_setup = others == self._others
        self._read, self._others = read, others
        if before and same_notes and same_setup and list(files.items()) == list(before.files.items()):
            return before
        return Scan(
            files=files, notes={rel: one.note for rel, one in read.items()},
            resolver=before.resolver if before and files.keys() == before.files.keys() else lint.Resolver(files),
            data={rel: one.data for rel, one in read.items()},
            setup=before.setup if before and same_setup else Setup(Vault(self.vault, self.manifest_path)),
            version=before.version + 1 if before else 1, made=before.made if before else {})

    def _note(self, rel: str, full: str, stamp: Stamp) -> _Read | None:
        """The note of now, opened only when its stamp changed; None when it
        can't be read, and the next walk tries again."""
        kept = self._read.get(rel)
        if kept and kept.stamp == stamp:
            return kept
        self.files_read += 1
        try:
            data = Path(full).read_bytes()
        except OSError:
            return None
        if kept and kept.data == data:
            return kept._replace(stamp=stamp)
        text = io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", errors="replace").read()
        return _Read(stamp, data, lint.parse_note(rel, text, len(data)))
