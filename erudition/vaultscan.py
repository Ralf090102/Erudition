"""The vault as a running page server keeps it: read once, and after that only
the files that changed.

`Kept.scan` is `lint.scan_vault`'s answer for now. It walks the vault and
compares each file's stamp; a note whose stamp is the same isn't opened, and a
vault nothing changed in is the same `Scan` again. Whoever gets one reads the
notes from it and changes none: every asker shares them.

A walk goes into no dot folder and through no link. What a reader wants from
there it asks the `Scan` for by name (`text`, `has`, `folders_in`), and the
next walk looks at that name too. `Disk` and `Asked` are how: things as they
were found, by path, to compare with a later look.

Hooks and commands read for themselves (`lint.scan_vault`): they end before a
second reading would come.
"""

from __future__ import annotations

import errno
import functools
import io
import itertools
import os
import sys
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from stat import S_IFMT, S_ISREG
from typing import Any, Literal, NamedTuple, TypeVar, cast

from erudition import access, dailynote, lint
from erudition.interface import Interface
from erudition.manifest import DEFAULT_MANIFEST_PATH, Manifest, folded
from erudition.vault import Vault

T = TypeVar("T")

_SECOND = 1_000_000_000
_FINE_TICK = _SECOND // 20
_COARSE_TICK = 2 * _SECOND + _FINE_TICK
_LOOKS = itertools.count(1)
# platform: only Windows refuses to open a file while another program replaces it, and only briefly.
_REPLACED_WITHIN = 1.0 if sys.platform == "win32" else 0.0
# platform: Windows' list of a folder comes with each file's time and size, and asking the file for them takes many times as long, most of all in Python 3.11, which opens it.
_LISTS_TELL = sys.platform == "win32"
_ASK_EACH_EVERY = 15.0


class Stamp(NamedTuple):
    """What tells one state of a file from another without opening it.
    `place`: where it really lies, "" in a list of files for one that is no
    link. `looked` is 0, or a number no other stamp has: for a file written
    so shortly before the look that a write after it could leave the same
    time and size, and for one that couldn't be looked at."""

    mtime: int
    size: int
    changed: int
    kind: int
    place: str
    looked: int


def _tick(mtime: int) -> int:
    # platform: a file's time moves in ticks: up to 2 s on FAT and some network shares, whose times are whole seconds, and up to about 16 ms elsewhere. Windows dates files by a clock up to 16 ms behind `time.time_ns()` (Python 3.13 and newer).
    return _FINE_TICK if mtime % _SECOND else _COARSE_TICK


def may_hide_a_write(mtime: int, since: int) -> bool:
    """Whether a file written after `since` could have the time `mtime`."""
    return mtime > since - _tick(mtime)


def stamp_of(stat: os.stat_result, before: int, after: int, place: str = "") -> Stamp:
    """`before`, `after`: `time.time_ns()` on either side of the look."""
    is_near = may_hide_a_write(stat.st_mtime_ns, before) and stat.st_mtime_ns < after + _tick(stat.st_mtime_ns)
    return Stamp(stat.st_mtime_ns, stat.st_size, stat.st_ctime_ns, S_IFMT(stat.st_mode), place, next(_LOOKS) if is_near else 0)


def _unknown() -> Stamp:
    return Stamp(0, 0, 0, 0, "", next(_LOOKS))


def isnt_there(exc: BaseException) -> bool:
    """Whether a look or a read failed since there is no such file: any other
    failure can be over at the next one."""
    return isinstance(exc, ValueError | FileNotFoundError | NotADirectoryError) or (
        isinstance(exc, OSError) and exc.errno in (errno.ELOOP, errno.EINVAL, errno.ENAMETOOLONG))


Ask = Callable[[os.DirEntry[str], bool], os.stat_result]
"""A file's time and size by its entry in a list; with True, whatever the
entry says, as the file itself has them. Raises OSError as `os.stat` does."""


class _Files:
    """How the files of some folders are looked at, from one look to the next:
    by the lists of the folders where those tell a file's time and size, else
    each for itself.

    A list can be behind: for a file that a program still has open, and for
    one that was changed under a second hard link. So every `_ASK_EACH_EVERY`
    seconds each file is asked, and one whose entry was behind then is asked
    at each look until the next such time."""

    def __init__(self) -> None:
        self._each_asked = float("-inf")
        self._behind: set[str] = set()

    def look(self) -> Ask:
        if not _LISTS_TELL:
            return lambda entry, itself: os.stat(entry.path)
        now = time.monotonic()
        if now - self._each_asked < _ASK_EACH_EVERY:
            known = self._behind
            return lambda entry, itself: os.stat(entry.path) if itself or entry.path in known else entry.stat()
        self._each_asked, self._behind = now, set()
        return functools.partial(_asked_beside_its_entry, self._behind)


def _asked_beside_its_entry(behind: set[str], entry: os.DirEntry[str], itself: bool) -> os.stat_result:
    found = os.stat(entry.path)
    if not itself:
        told = entry.stat()
        if (told.st_mtime_ns, told.st_size, told.st_ctime_ns) != (found.st_mtime_ns, found.st_size, found.st_ctime_ns):
            behind.add(entry.path)
    return found


_FOLDERS: dict[str, _Files] = {}
"""How each folder that `Disk` listed with stamps is looked at."""


class Listing(NamedTuple):
    """A folder where it really lies, and what is right in it, by name: each
    one's stamp, or whether it is a folder. One that isn't there holds
    nothing. `failed` is a number no other listing has, for one that couldn't
    be listed, else 0."""

    place: str
    entries: tuple[tuple[str, Any], ...]
    failed: int = 0


What = Literal["file", "folder", "names", "file place", "folder place", "opens"]


class Disk:
    """What lies at a path, from one moment on: each thing is looked at once,
    and everyone who has this look finds the same."""

    def __init__(self) -> None:
        self._found: dict[tuple[What, str], Any] = {}

    def at(self, what: What, path: str) -> Any:
        """`file`: its stamp, None when there is none. `folder`: the stamps
        of the files right in it. `names`: what is right in it. `file place`
        and `folder place`: where the path really leads. `opens`: nothing, a
        file whose changes something else tells of."""
        name = what, path
        if name not in self._found:
            self._found.setdefault(name, _LOOK[what](self, path))
        return self._found[name]

    def _file(self, path: str) -> Stamp | None:
        return _stamp(lambda: os.stat(path), self.at("file place", path), time.time_ns())

    def _folder(self, path: str) -> Listing:
        ask, before = _FOLDERS.setdefault(path, _Files()).look(), time.time_ns()

        def say(entry: os.DirEntry[str]) -> Stamp | None:
            is_link = _is_link(entry)
            # platform: Windows brings a file's entry up to date when it is closed, and nobody closes a folder.
            itself = is_link or _is_folder(entry)
            return _stamp(lambda: ask(entry, itself), os.path.realpath(entry.path) if is_link else "", before)

        return self._list(path, say)

    def _names(self, path: str) -> Listing:
        return self._list(path, _is_folder)

    def _list(self, path: str, say: Callable[[os.DirEntry[str]], object]) -> Listing:
        try:
            entries = tuple((entry.name, say(entry)) for entry in _entries(path))
        except (OSError, ValueError) as exc:
            return Listing("", (), 0 if isnt_there(exc) else next(_LOOKS))
        return Listing(self.at("folder place", path), entries)

    def _file_place(self, path: str) -> str:
        """Not asked of the disk as a whole path: a look asks for hundreds,
        and most share their folder."""
        folder, name = os.path.split(path)
        if not folder or name in ("", ".", "..") or _leads_on(path):
            return self._folder_place(path)
        return os.path.join(self.at("folder place", folder), name)

    def _folder_place(self, path: str) -> str:
        try:
            return os.path.realpath(path)
        except (OSError, ValueError):
            return path


_LOOK: dict[What, Callable[[Disk, str], Any]] = {
    "file": Disk._file, "folder": Disk._folder, "names": Disk._names, "file place": Disk._file_place,
    "folder place": Disk._folder_place, "opens": lambda disk, path: None}


def _stamp(ask: Callable[[], os.stat_result], place: str, before: int) -> Stamp | None:
    try:
        found = ask()
    except (OSError, ValueError) as exc:
        return None if isnt_there(exc) else _unknown()
    return stamp_of(found, before, time.time_ns(), place)


def _entries(path: str) -> list[os.DirEntry[str]]:
    with os.scandir(path) as found:
        return sorted(found, key=lambda entry: entry.name)


def _is_folder(entry: os.DirEntry[str]) -> bool:
    try:
        return entry.is_dir()
    except OSError:
        return False


class Asked:
    """What was asked of the disk by name, each thing as it was found the
    first time. Named before it is read, a change meanwhile shows later.
    `disk`: the look everyone here shares; without one each thing is looked
    at when it is asked for."""

    def __init__(self, disk: Disk | None = None):
        self._disk = disk
        self.found: dict[tuple[What, str], Any] = {}

    def at(self, what: What, path: str) -> Any:
        name = what, path
        if name not in self.found:
            self.found.setdefault(name, (self._disk or Disk()).at(what, path))
        return self.found[name]

    def lost(self, what: What, path: str) -> None:
        """Reading it failed though it is there: no later look finds it so."""
        self.found[what, path] = _unknown()

    def is_as(self, disk: Disk) -> bool:
        """Whether a later look finds all of it as it was."""
        return all(disk.at(*name) == found for name, found in list(self.found.items()))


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


class _Declared(Vault):
    """A vault that names its files before it reads them: they lie where the
    config and the manifest say, which can be a dot folder."""

    def __init__(self, path: Path, manifest_path: str, asked: Asked):
        super().__init__(path, manifest_path)
        self._asked = asked

    @cached_property
    def manifest(self) -> Manifest:
        self._asked.at("file", str(self.path / self._manifest_path))
        return super().manifest

    @cached_property
    def interface(self) -> Interface | None:
        if self.manifest.notes_interface:
            self._asked.at("file", str(self.path / self.manifest.notes_interface))
        return super().interface


class Setup:
    """The files of the vault that aren't notes, as the page's documents use
    them: the manifest and the note interface (`declared`) and the approved
    `lock`, each read on first use. One `Setup` serves while they stay as
    they were."""

    def __init__(self, vault: Path, manifest_path: str):
        self.asked = Asked()
        self.declared: Vault = _Declared(vault, manifest_path, self.asked)
        self._lock: access.AccessTable | access.LockProblem | None = None

    @property
    def lock(self) -> access.AccessTable | access.LockProblem:
        """One that couldn't be read for the moment is read again."""
        if self._lock is None or (isinstance(self._lock, access.LockProblem) and self._lock.transient):
            self.asked.at("file", str(self.declared.path / access.LOCK_PATH))
            self._lock = access.load_lock(self.declared.path)
        return self._lock


class Folder(NamedTuple):
    """The names a walk found in a folder: `folders` with the dot folders and
    linked ones it didn't go into, and all others."""

    folders: tuple[str, ...]
    files: tuple[str, ...]


@dataclass
class Scan(lint.VaultScan):
    """`data`: each note's bytes. `folders`: what each folder that the walk
    went into holds. `links`: where each link it met leads. `nowhere`: the
    files that couldn't be looked at, links that lead nowhere among them.
    `setup` stays the same while its files do. `version` is another number
    for every state of the vault. `made` is what `each` made for the versions
    of the notes, over all the scans. `derived` is what was made of this
    state for everyone; what depends on who asks is in `derived_for`."""

    vault: Path
    data: dict[str, bytes]
    folders: dict[str, Folder]
    links: dict[str, str]
    nowhere: tuple[str, ...]
    setup: Setup
    version: int
    made: dict[str, dict[str, tuple[lint.Note, Any]]]
    derived: Derived = field(default_factory=Derived)
    asked: Asked = field(default_factory=Asked)

    def derived_for(self, view: access.AccountView) -> Derived:
        """What was made of this state for one account with this access."""
        return self.derived.once(("for", view.account), view.table, Derived)

    def each(self, name: str, make: Callable[[lint.Note], T]) -> dict[str, T]:
        """What `make` gives for each note, made once for a version of it."""
        def all_made() -> dict[str, T]:
            before = self.made.get(name, {})
            now = {rel: kept if (kept := before.get(rel)) and kept[0] is note else (note, make(note))
                   for rel, note in self.notes.items()}
            self.made[name] = now
            return {rel: made for rel, (_, made) in now.items()}

        return self.derived.once(("each", name), None, all_made)

    def has(self, rel: str) -> bool:
        """Whether the disk has a file there: also where no walk goes, and
        under another spelling where the file system takes that."""
        if rel in self.files:
            return True
        if self._isnt_there(rel):
            return False
        found = self.asked.at("file", str(self.vault / rel))
        return found is not None and S_ISREG(found.kind)

    def _isnt_there(self, rel: str) -> bool:
        """Whether the walk alone says so: it listed the folder, or one above
        it, and saw nothing the file system could take for this name."""
        folder, _, name = rel.rpartition("/")
        # platform: Windows drops the dots and spaces a name ends with, and knows a long name by a short one with a `~`.
        if not name or name.rstrip(". ") != name or "~" in name:
            return False
        if folder in self.folders:
            return folded(name) not in self._names_in(folder)
        return bool(folder) and self._isnt_there(folder)

    def _names_in(self, folder: str) -> set[str]:
        return self.derived.once(("names in", folder), None, lambda: {
            folded(name) for names in self.folders[folder] for name in names})

    def text(self, rel: str) -> str:
        """The note as `dailynote.read` gives it: OSError when it isn't there
        or couldn't be read, UnicodeDecodeError when it isn't UTF-8."""
        return self.raw(rel).decode("utf-8").replace("\r\n", "\n")

    def note(self, rel: str) -> lint.Note:
        """The note, as in `notes`. Raises OSError as `text` does."""
        return self.notes.get(rel) or self.derived.once(("note", rel), None, lambda: _parsed(rel, self.raw(rel)))

    def raw(self, rel: str) -> bytes:
        """The note's bytes. Raises OSError as `text` does."""
        data = self.data.get(rel)
        return self.derived.once(("bytes", rel), None, lambda: self._read(rel)) if data is None else data

    def _read(self, rel: str) -> bytes:
        if rel in self.files and rel.endswith(".md"):
            raise PermissionError(errno.EACCES, "it couldn't be read", rel)
        if not self.has(rel):
            raise FileNotFoundError(errno.ENOENT, "it isn't there", rel)
        path = str(self.vault / rel)
        self.asked.at("file", path)
        try:
            return _bytes(Path(path), _REPLACED_WITHIN)
        except OSError:
            self.asked.lost("file", path)
            raise

    def folders_in(self, rel: str) -> tuple[str, ...]:
        """The names of the folders right in this one, dot folders and linked
        ones included; none for a folder that isn't there. Raises OSError for
        one that can't be listed."""
        if rel in self.folders:
            return self.folders[rel].folders
        found: Listing = self.asked.at("names", str(self.vault / rel))
        if found.failed:
            raise PermissionError(errno.EACCES, "it couldn't be listed", rel)
        return tuple(name for name, is_folder in found.entries if is_folder)


def _bytes(path: Path, within: float) -> bytes:
    """What the file holds; one that is in use is waited for `within` seconds."""
    return cast(bytes, dailynote._retrying(path.read_bytes, path, within)) if within > 0 else path.read_bytes()


def _parsed(rel: str, data: bytes) -> lint.Note:
    return lint.parse_note(rel, io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", errors="replace").read(), len(data))


class _Walk:
    """The vault's folders as `lint._walk` goes through them, with what it
    leaves out by name. `stamps` and `mtimes` have each file, folder by
    folder, each in name order. `ask`: how this look learns of each."""

    def __init__(self, vault: Path, ask: Ask):
        self._ask = ask
        self.folders: dict[str, Folder] = {}
        self.links = {"": os.path.realpath(vault)}
        self.mtimes: dict[str, float] = {}
        self.stamps: dict[str, Stamp] = {}
        self.nowhere: list[str] = []
        waiting = [("", str(vault))]
        while waiting:
            waiting += reversed(list(self._through(*waiting.pop())))

    def _through(self, folder: str, path: str) -> Iterable[tuple[str, str]]:
        """Look at the folder's files; the folders in it to go on with."""
        before = time.time_ns()
        try:
            entries = _entries(path)
        except OSError:
            return
        folders, files = [], []
        for entry in entries:
            rel = f"{folder}/{entry.name}" if folder else entry.name
            if is_link := _is_link(entry):
                self.links[rel] = os.path.realpath(entry.path)
            if _is_folder(entry):
                folders.append(entry.name)
                if not entry.name.startswith(".") and not (is_link and (entry.is_symlink() or lint.is_junction(entry.path))):
                    yield rel, entry.path
            else:
                files.append(entry.name)
                self._file(rel, entry, is_link, before)
        self.folders[folder] = Folder(tuple(folders), tuple(files))

    def _file(self, rel: str, entry: os.DirEntry[str], is_link: bool, before: int) -> None:
        try:
            found = self._ask(entry, is_link)
        except OSError:
            self.nowhere.append(rel)
            return
        self.mtimes[rel] = found.st_mtime
        self.stamps[rel] = stamp_of(found, before, time.time_ns(), self.links.get(rel, ""))


def _is_link(entry: os.DirEntry[str]) -> bool:
    """Whether it can lead elsewhere, or be kept elsewhere: only the first
    is a link a walk stops at."""
    if sys.platform == "win32":
        # platform: a junction is no symlink on Windows, and a cloud drive marks its files and folders with a tag too.
        return entry.is_symlink() or bool(entry.stat(follow_symlinks=False).st_reparse_tag)
    return entry.is_symlink()


def _leads_on(path: str) -> bool:
    """`_is_link` for a path no folder was listed for."""
    if sys.platform == "win32":
        try:
            return bool(os.lstat(path).st_reparse_tag)
        except (OSError, ValueError):
            return False
    return os.path.islink(path)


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
        self._wait_until = 0.0
        self._in_use: set[str] = set()
        self._files = _Files()
        self._scan: Scan | None = None

    def scan(self, max_age: float = 0) -> Scan:
        """The vault as it is now, or as a walk that began in the last
        `max_age` seconds found it. Those who ask while one walks wait for
        it, and share the next one."""
        since = time.monotonic() - max_age
        with self._lock:
            # platform: Windows' clock stands still for 15.6 ms at a time (Python 3.11 and 3.12), so a walk that began at `since` can be older.
            if self._scan is None or self._walked <= since:
                self._walked = time.monotonic()
                self._scan = self._walk(self._scan)
            return self._scan

    def _walk(self, before: Scan | None) -> Scan:
        self.walks += 1
        disk, walk = Disk(), _Walk(self.vault, self._files.look())
        self._wait_until = time.monotonic() + _REPLACED_WITHIN
        self._in_use &= walk.stamps.keys()
        others = {rel: stamp for rel, stamp in walk.stamps.items() if not rel.endswith(".md")}
        read = {rel: found for rel, stamp in walk.stamps.items() if rel.endswith(".md") and (found := self._note(rel, stamp))}
        same_notes = [(rel, one.data) for rel, one in read.items()] == [(rel, one.data) for rel, one in self._read.items()]
        same_others = others == self._others
        self._read, self._others = read, others
        same_setup = before is not None and before.setup.asked.is_as(disk)
        if before and same_notes and same_others and same_setup and before.asked.is_as(disk) \
                and list(walk.mtimes.items()) == list(before.files.items()) and walk.folders == before.folders \
                and walk.links == before.links and tuple(walk.nowhere) == before.nowhere:
            return before
        return Scan(
            files=walk.mtimes, notes={rel: one.note for rel, one in read.items()},
            resolver=before.resolver if before and walk.mtimes.keys() == before.files.keys() else lint.Resolver(walk.mtimes),
            vault=self.vault, data={rel: one.data for rel, one in read.items()},
            folders=walk.folders, links=walk.links, nowhere=tuple(walk.nowhere),
            setup=before.setup if before and same_setup else Setup(self.vault, self.manifest_path),
            version=before.version + 1 if before else 1, made=before.made if before else {})

    def _note(self, rel: str, stamp: Stamp) -> _Read | None:
        """The note of now, opened only when its stamp changed; None when it
        can't be read, and the next walk tries again. A walk waits for those
        in use together, and for none that was so at the last one."""
        kept = self._read.get(rel)
        if kept and kept.stamp == stamp:
            return kept
        self.files_read += 1
        try:
            data = _bytes(self.vault / rel, 0 if rel in self._in_use else self._wait_until - time.monotonic())
        except OSError:
            self._in_use.add(rel)
            return None
        self._in_use.discard(rel)
        if kept and kept.data == data:
            return kept._replace(stamp=stamp)
        return _Read(stamp, data, _parsed(rel, data))
