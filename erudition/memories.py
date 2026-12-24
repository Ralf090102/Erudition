"""What agents remember, listed, corrected and deleted with an undo.

Memories live in two kinds of place: the vault's memory folder, and the
`memory` folder Claude Code keeps per project inside each account's config
folder. `Memories` answers for one viewer: the personal account (`view=None`)
has everything; another account reads the vault memories it was granted and
changes only those in its own config folder. Anything else is `NoMemory`, the
same answer as for an id that never existed.

A delete keeps `<undo>.md` (the bytes) and `<undo>.json` (where they were,
and the index lines that pointed at them) in `.erudition/memory-trash/` for
30 days. Its steps run in this order: the copy, its record, the index, the
file. An undo runs: the file, the index, the record, the copy. So after a
crash at any step the bytes are in the folder, the trash or both, and the
same call again finishes the work.

Ids and trash records are untrusted: both are compared with what is on disk
now and never joined into a path unless they name a memory of a place the
viewer has.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import sys
import threading
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path, PureWindowsPath
from typing import Any, TypeVar
from urllib.parse import unquote

from erudition import logline, search_index
from erudition.access import PERSONAL, AccountView, normalise
from erudition.changes import Sources
from erudition.config import EruditionConfig
from erudition.dailynote import WORKDIR, _retrying, ensure_workdir, read_json, write_bytes_atomic
from erudition.git_utils import commit_write, git_output
from erudition.lint import parse_frontmatter
from erudition.memory_sync import END, INDEX, RECORD, START, claude_project_slug, digest
from erudition.vaultscan import Scan, Stamp

T = TypeVar("T")

TRASH = "memory-trash"
KEEP = dt.timedelta(days=30)
_VAULT = "vault"
_ENTRY = re.compile(r"([0-9a-f]{32})\.(?:md|json)")
_LINK = re.compile(r"\]\(\s*(?:<((?:(?!\]\()[^>])*)>|([^)\s]*))|\[\[([^\]|#]*)")
_BLOCK_SCALARS = {"", ">", ">-", ">+", "|", "|-", "|+"}
_INDEX_TRIES = 5
_TRANSCRIPTS_READ = 5
_TRANSCRIPT_HEAD = 256 * 1024
# platform: only Windows refuses to open a file while another process replaces it, and only briefly.
_LISTING_WAIT = 1.0 if sys.platform == "win32" else 0.0


class NoMemory(Exception):
    """The viewer has no such memory or trash entry, whatever the reason."""

    def __init__(self) -> None:
        super().__init__("There is no such memory.")


@dataclass(frozen=True)
class Place:
    """One memory folder. `key` names it in ids and trash records; `rel` is
    its vault-relative path, None for a project's folder."""

    key: str
    account: str
    folder: Path
    rel: str | None = None

    @cached_property
    def cwd(self) -> str:
        """Where a project folder's sessions ran; "" for the vault's folder,
        or when no transcript says."""
        return "" if self.rel is not None else _session_cwd(self.folder.parent)

    @cached_property
    def where(self) -> str:
        if self.rel is not None:
            return _VAULT
        return re.split(r"[/\\]", self.cwd.rstrip("/\\"))[-1] or _without_home(self.folder.parent.name)


@dataclass(frozen=True)
class Held:
    """A memory as it lies in its place, without what only a transcript tells."""

    id: str
    place: Place
    name: str
    title: str
    text: str
    version: str
    modified: str


@dataclass(frozen=True)
class _IndexLine:
    """A line taken out of an index: where it stood and the line before it."""

    at: int
    after: str | None
    line: str


@dataclass(frozen=True)
class _Deleted:
    """A trash entry that names a memory the viewer may see."""

    undo: str
    id: str
    place: Place
    name: str
    version: str
    deleted: dt.datetime
    index: tuple[_IndexLine, ...]
    data: bytes

    def as_record(self) -> bytes:
        return json.dumps({
            "schema": 1, "id": self.id, "place": self.place.key, "name": self.name, "version": self.version,
            "deleted": self.deleted.isoformat(timespec="seconds"), "index": [vars(line) for line in self.index],
        }, indent=1).encode()


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Memories:
    """The memories one viewer has. `config_dirs` maps each account to its
    Claude config folder on this machine."""

    def __init__(self, config: EruditionConfig, config_dirs: dict[str, Path], view: AccountView | None = None,
                 *, now: Callable[[], dt.datetime] = _utc_now, project_of: Callable[[str], dict[str, str] | None] | None = None,
                 scan: Scan | None = None, sources: Sources | None = None):
        """`project_of` names the project a session in a folder works on, as
        the viewer may see it; without it no memory carries a project.
        `scan`: the vault's notes when the caller has them read, for a
        listing; what changes a memory reads its file. `sources` has a scan
        of its own, and is told what `known` reads beside it."""
        self.sources = sources or Sources()
        self.config, self.vault, self.view, self.now, self.scan = config, config.vault_path, view, now, scan or self.sources.scan
        self.config_dirs = config_dirs
        self.project_of = project_of
        self._projects: dict[str, dict[str, str] | None] = {}
        self._stamps: dict[Path, Stamp | None] = {}
        self.trash_dir = self.vault / WORKDIR / TRASH
        self.left_out = False
        """Whether a memory is in no list because its file couldn't be read."""

    def places(self) -> list[Place]:
        """Every memory folder that holds markdown the viewer may see."""
        return [place for place in self._folders() if self._files(place)]

    def listing(self) -> list[dict[str, Any]]:
        """Every memory the viewer may see, in title order."""
        self.purge()
        found = [self._described(place, path, data) for place in self._folders() for path, data in self._items(place)]
        return sorted(found, key=lambda m: (m["title"].casefold(), m["where"].casefold(), m["id"]))

    def known(self) -> list[dict[str, Any]]:
        """Every memory the viewer may see with its `id`, `title`, `text` and
        `modified`, in no order: what can be said without a transcript."""
        return [{"id": one.id, "title": one.title, "text": one.text, "modified": one.modified} for one in self.held()]

    def held(self) -> Iterator[Held]:
        """As `known`, each with its place, its file's name and its version."""
        for place in self._folders():
            for path, data in self._items(place):
                text = _text(data)
                yield Held(_memory_id(place.key, path.name), place, path.name, _described_text(path.name, text)["title"], text,
                           digest(data), _modified(path))

    def copies(self) -> Iterator[tuple[Place, str]]:
        """The place and the name of each file that Erudition mirrored from
        the vault's memories."""
        for place in self._folders():
            for name in self._mirrored(place):
                yield place, name

    def change(self, id: str, version: str, text: str) -> dict[str, Any]:
        """Replace a memory's whole text, keeping the newline it uses."""
        try:
            place, path = self._find(id)
            if not self._writable(place):
                return _answer("refused")
            with self._locked(place):
                data = _read(path)
                if data is None or digest(data) != version:
                    return _answer("changed")
                new = _accepted(data, text)
                if new is None:
                    return _answer("refused")
                if new != data and not self._swap(path, new, data):
                    return _answer("changed")
        except (TimeoutError, PermissionError):
            return _answer("busy")
        return _answer("done", self._published(place, "change memory", path.name))

    def delete(self, id: str, version: str) -> dict[str, Any]:
        """Move a memory to the trash and its lines out of the index. For one
        this version of which is in the trash already, the same answer again."""
        try:
            place, path = self._find(id)
        except NoMemory:
            return self._deleted_before(id, version)
        except PermissionError:
            return _answer("busy")
        if not self._writable(place):
            return _answer("refused")
        try:
            with self._locked(place):
                data = _read(path)
                if data is None or digest(data) != version or not self._remove(place, path, data):
                    return _answer("changed")
        except (TimeoutError, PermissionError):
            return _answer("busy")
        return _answer("done", self._published(place, "delete memory", path.name, INDEX), _undo_id(id, version))

    def undo(self, undo_id: str) -> dict[str, Any]:
        """Put a deleted memory and its index lines back, unless another file
        has its name now."""
        try:
            entry = self._in_trash(undo_id)
            if not self._writable(entry.place):
                return _answer("refused")
            path = entry.place.folder / entry.name
            with self._locked(entry.place):
                entry = self._in_trash(undo_id)
                if os.path.lexists(path):
                    if _read(path) != entry.data:
                        return _answer("changed")
                elif not self._swap(path, entry.data, None):
                    return _answer("changed")
                self._put_lines_back(entry.place, entry.index)
                self._drop(entry.undo)
        except (TimeoutError, PermissionError):
            return _answer("busy")
        return _answer("done", self._published(entry.place, "restore memory", entry.name, INDEX))

    def trash(self) -> list[dict[str, str]]:
        """What was deleted in the last 30 days, newest first."""
        entries = sorted(self._entries(), key=lambda e: e.deleted, reverse=True)
        return [{"undo": e.undo, "title": _described_text(e.name, _text(e.data))["title"], "where": e.place.where,
                 "deleted": e.deleted.isoformat(timespec="seconds")} for e in entries]

    def purge(self) -> None:
        """Drop trash entries older than 30 days, by every account. Skipped
        while another process works in the trash."""
        if not any(self._expired(undo) for undo in self._trash_ids()):
            return
        with contextlib.suppress(OSError), self._trash_lock():
            for undo in self._trash_ids():
                if self._expired(undo):
                    self._drop(undo)

    def _folders(self) -> Iterator[Place]:
        """The memory folders the viewer may have anything in, holding
        markdown or not: one whose last memory was deleted takes it back."""
        rel = normalise(self.config.memory_folder)
        if rel and (self.scan is None or rel not in self.scan.folders):
            self._name(self.vault / rel)
        if rel and (self.vault / rel).resolve().is_relative_to(self.vault.resolve()):
            yield Place(_VAULT, PERSONAL, self.vault / rel, rel)
        seen: set[Path] = set()
        for account, config_dir in self._own_config_dirs():
            self.sources.place(config_dir)
            root = config_dir.resolve() / "projects"
            if root in seen:
                continue
            seen.add(root)
            self.sources.names(root)
            for project in _entries_of(root):
                folder = project / "memory"
                self._name(folder)
                if project.is_dir() and _is_itself(folder) and (folder.is_dir() or not folder.exists()):
                    yield Place(f"{account}/{project.name}", account, folder)

    def _name(self, folder: Path) -> None:
        self._stamps |= self.sources.stamps(folder)

    def _own_config_dirs(self) -> list[tuple[str, Path]]:
        """An account gets its own folder only, and not one that is another
        account's as well."""
        if self.view is None:
            return list(self.config_dirs.items())
        own = self.config_dirs.get(self.view.account)
        others = [folder for account, folder in self.config_dirs.items() if account != self.view.account]
        return [] if own is None or any(_same_folder(own, other) for other in others) else [(self.view.account, own)]

    def _may_see(self, place: Place, name: str) -> bool:
        return self.view is None or place.rel is None or self.view.may(f"{place.rel}/{name}", "read")

    def _writable(self, place: Place) -> bool:
        return self.view is None or place.rel is None

    def _files(self, place: Place) -> list[Path]:
        return [path for path in self._scanned(place) or _entries_of(place.folder)
                if _is_memory_name(path.name) and not path.is_symlink() and path.is_file()
                and self._may_see(place, path.name)]

    def _scanned(self, place: Place) -> list[Path]:
        """The files of the vault's memory folder that the scan has; none
        for any other folder and for one the scan has under another name."""
        if self.scan is None or place.rel is None:
            return []
        return sorted(place.folder / name for rel in self.scan.files for folder, _, name in [rel.rpartition("/")] if folder == place.rel)

    def _data(self, place: Place, path: Path) -> bytes | None:
        kept = self.scan.data.get(f"{place.rel}/{path.name}") if self.scan and place.rel is not None else None
        return self._made(path, lambda: _read(path, _LISTING_WAIT)) if kept is None else kept

    def _made(self, path: Path, read: Callable[[], T]) -> T:
        """What `read` gives of a file, as it did when the file last had the
        stamp it has."""
        stamp = self._stamps.get(path)
        return self.sources.made(("memory", path), {path: stamp}, read) if stamp else read()

    def _items(self, place: Place) -> Iterator[tuple[Path, bytes]]:
        """The place's memories with their bytes, without the copies
        Erudition mirrored there from the vault."""
        mirrored = self._mirrored(place)
        for path in self._files(place):
            try:
                data = self._data(place, path)
            except OSError:
                self.left_out = True
                continue
            if data is not None and mirrored.get(path.name) != digest(data):
                yield path, data

    def _mirrored(self, place: Place) -> dict[str, str]:
        return self._made(place.folder / RECORD, lambda: _mirrored(place))

    def _find(self, id: str) -> tuple[Place, Path]:
        """Raises PermissionError for one that another program holds for too
        long: it is there."""
        for place in self._folders():
            for path in self._files(place):
                if _memory_id(place.key, path.name) == id:
                    data = _read(path)
                    if data is not None and self._mirrored(place).get(path.name) != digest(data):
                        return place, path
        raise NoMemory

    def _described(self, place: Place, path: Path, data: bytes) -> dict[str, Any]:
        text = _text(data)
        return {
            "id": _memory_id(place.key, path.name), "account": place.account, "where": place.where,
            "project": self._project(place), **_described_text(path.name, text), "text": text,
            "modified": _modified(path), "writable": self._writable(place), "version": digest(data),
        }

    def _project(self, place: Place) -> dict[str, str] | None:
        if not place.cwd or self.project_of is None:
            return None
        if place.cwd not in self._projects:
            self._projects[place.cwd] = self.project_of(place.cwd)
        return self._projects[place.cwd]

    @contextlib.contextmanager
    def _locked(self, place: Place) -> Iterator[None]:
        """The place's writers (for a project's folder that is the mirror,
        `memory_sync.mirror`'s lock) and the trash, held together."""
        target = digest(str(place.folder.resolve()).encode())[:16]
        own = logline.vault_lock(self.vault) if place.rel is not None else logline.file_lock(
            self.vault / WORKDIR / f"mirror-{target}.lock")
        with own, self._trash_lock():
            yield

    def _trash_lock(self) -> contextlib.AbstractContextManager[None]:
        return logline.file_lock(self.vault / WORKDIR / f"{TRASH}.lock")

    def _swap(self, target: Path, data: bytes, expected: bytes | None) -> bool:
        """Replace `target` with `data` in one rename if it still holds
        `expected` (None: if nothing is there) at that moment. Agents take no
        lock, so the check runs after the new bytes are on disk."""
        target.parent.mkdir(parents=True, exist_ok=True)
        workdir = ensure_workdir(self.vault / WORKDIR)
        same_volume = os.stat(workdir).st_dev == os.stat(target.parent).st_dev
        temp = (workdir if same_volume else target.parent) / f".memory-{os.getpid()}-{threading.get_ident()}.erudition.tmp"

        def replace_if_unchanged() -> bool:
            if _read(target) != expected:
                return False
            os.replace(temp, target)
            return True

        try:
            with temp.open("wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            return _retrying(replace_if_unchanged, temp)
        finally:
            temp.unlink(missing_ok=True)

    def _remove(self, place: Place, path: Path, data: bytes) -> bool:
        """Trash `data`, then take `path` out of the index and the folder.
        False, with everything as it was, when an agent wrote the file
        meanwhile."""
        id, version = _memory_id(place.key, path.name), digest(data)
        undo = _undo_id(id, version)
        before = next(self._entries(undo), None)
        entry = _Deleted(undo, id, place, path.name, version, self.now(), before.index if before else (), data)
        write_bytes_atomic(self.vault, self.trash_dir / f"{undo}.md", data)
        gone = self._take_lines_out(entry)
        if not _retrying(lambda: _unlink_if_it_holds(path, data), path):
            self._put_lines_back(place, gone)
            if before is None:
                self._drop(undo)
            return False
        return True

    def _take_lines_out(self, entry: _Deleted) -> tuple[_IndexLine, ...]:
        """Write the entry's record with the index lines that link to it,
        then the index without them. Lines recorded by a delete that was cut
        short stay recorded."""
        index = entry.place.folder / INDEX
        for _ in range(_INDEX_TRIES):
            raw = _read(index)
            lines = _lines(raw)
            block = _block(entry.place, lines)
            gone = tuple(_IndexLine(i, lines[i - 1] if i else None, line) for i, line in enumerate(lines)
                         if i not in block and _links_to(line, entry.name))
            earlier = tuple(line for line in entry.index if line.line not in {g.line for g in gone})
            record = replace(entry, index=tuple(sorted(earlier + gone, key=lambda g: g.at)))
            write_bytes_atomic(self.vault, self.trash_dir / f"{entry.undo}.json", record.as_record())
            out = {g.at for g in gone}
            if not gone or self._swap(index, _joined(line for i, line in enumerate(lines) if i not in out), raw):
                return gone
        raise TimeoutError(f"{INDEX} kept changing")

    def _put_lines_back(self, place: Place, gone: tuple[_IndexLine, ...]) -> None:
        """Put index lines back where they stood, or after the line they
        followed, or at the end. A line that is there already stays single."""
        index = place.folder / INDEX
        if index.is_symlink() or index.is_dir():
            return
        for _ in range(_INDEX_TRIES):
            raw = _read(index)
            lines = _lines(raw)
            new = _joined(_with_lines_back(place, lines, gone))
            if new == (raw or b"") or self._swap(index, new, raw):
                return
        raise TimeoutError(f"{INDEX} kept changing")

    def _published(self, place: Place, action: str, *names: str) -> list[str]:
        """Bring the search index and (with auto_commit) git up to date with
        files just written or removed in the vault. Returns the warnings."""
        if place.rel is None:
            return []
        warnings = [_reindexed(self.vault)]
        if self.config.auto_commit:
            for rel in (f"{place.rel}/{name}" for name in names):
                if git_output(self.vault, "status", "--porcelain", "--", rel) != "":
                    warnings.append(commit_write(self.vault, rel, action))
        return [warning for warning in warnings if warning]

    def _trash_ids(self) -> set[str]:
        return {found[1] for path in _entries_of(self.trash_dir) if (found := _ENTRY.fullmatch(path.name))}

    def _trash_files(self, undo: str) -> tuple[Path, Path]:
        """(record, copy): a drop removes them in this order."""
        return self.trash_dir / f"{undo}.json", self.trash_dir / f"{undo}.md"

    def _drop(self, undo: str) -> None:
        for path in self._trash_files(undo):
            _retrying(lambda path=path: path.unlink(missing_ok=True), path)

    def _expired(self, undo: str) -> bool:
        """By the record's time; a copy or record without a readable one by
        the age of its files."""
        try:
            deleted = _when(_record(self._trash_files(undo)[0]))
        except OSError:
            return False
        if deleted is None:
            ages = []
            for path in self._trash_files(undo):
                with contextlib.suppress(OSError):
                    ages.append(path.lstat().st_mtime)
            if not ages:
                return False
            deleted = dt.datetime.fromtimestamp(max(ages), dt.timezone.utc)
        return self.now() - deleted > KEEP

    def _entries(self, only: str = "") -> Iterator[_Deleted]:
        """The trash entries the viewer may see. One whose record doesn't
        hold together, or names anything but a memory of a place the viewer
        has, isn't there; nor one that can't be read now, unless it is the
        `only` one asked for: that raises."""
        undos = sorted(undo for undo in self._trash_ids() if only in ("", undo))
        places = {place.key: place for place in self._folders()} if undos else {}
        for undo in undos:
            try:
                entry = self._entry(undo, places, 5.0 if only else _LISTING_WAIT)
            except OSError:
                if only:
                    raise
                continue
            if entry is not None and self._may_see(entry.place, entry.name) and self.now() - entry.deleted <= KEEP:
                yield entry

    def _entry(self, undo: str, places: dict[str, Place], within: float) -> _Deleted | None:
        record_path, copy = self._trash_files(undo)
        record = _record(record_path, within)
        key, name, deleted, index = record.get("place"), record.get("name"), _when(record), _index_lines(record)
        if record.get("schema") != 1 or not isinstance(key, str) or not isinstance(name, str):
            return None
        place = places.get(key)
        if place is None or not _is_memory_name(name) or deleted is None or index is None:
            return None
        data = _read(copy, within)
        if data is None:
            return None
        id, version = _memory_id(key, name), digest(data)
        if (record.get("id"), record.get("version"), undo) != (id, version, _undo_id(id, version)):
            return None
        return _Deleted(undo, id, place, name, version, deleted, index, data)

    def _in_trash(self, undo_id: str) -> _Deleted:
        for entry in self._entries(undo_id):
            return entry
        raise NoMemory

    def _deleted_before(self, id: str, version: str) -> dict[str, Any]:
        try:
            entry = self._in_trash(_undo_id(id, version))
        except PermissionError:
            return _answer("busy")
        if not self._writable(entry.place):
            raise NoMemory
        return _answer("done", self._published(entry.place, "delete memory", entry.name, INDEX), entry.undo)


def _answer(state: str, warnings: list[str] | None = None, undo: str | None = None) -> dict[str, Any]:
    return {"state": state, **({"undo": undo} if undo else {}), "warnings": warnings or []}


def _memory_id(place_key: str, name: str) -> str:
    return hashlib.sha256(f"{place_key}\0{name}".encode(errors="surrogatepass")).hexdigest()[:32]


def _undo_id(id: str, version: str) -> str:
    return hashlib.sha256(f"{id}\0{version}".encode(errors="surrogatepass")).hexdigest()[:32]


def _is_memory_name(name: str) -> bool:
    """A plain file name on every system, ending in .md, not the index."""
    return (PureWindowsPath(name).name == name and "\0" not in name and not name.startswith(".")
            and name.lower().endswith(".md") and name.casefold() != INDEX.casefold())


def _is_itself(folder: Path) -> bool:
    """Whether no link leads to `folder`, whose project folder was listed
    from a resolved path."""
    return os.path.normcase(os.path.realpath(folder)) == os.path.normcase(folder)


def _same_folder(one: Path, other: Path) -> bool:
    try:
        return os.path.samefile(one, other)
    except OSError:
        return False


def _entries_of(folder: Path) -> list[Path]:
    try:
        return sorted(folder.iterdir())
    except OSError:
        return []


def _read(path: Path, within: float = 5.0) -> bytes | None:
    """The file's bytes; None when no plain file is there."""
    try:
        if path.is_symlink() or not path.is_file():
            return None
        return _retrying(path.read_bytes, path, within)
    except FileNotFoundError:
        return None


def _unlink_if_it_holds(path: Path, data: bytes) -> bool:
    """Delete `path` if it holds `data` at this moment, so a retry never
    deletes what was written since the last try. True once nothing is there."""
    found = _read(path)
    if found == data:
        path.unlink(missing_ok=True)
        return True
    return found is None and not os.path.lexists(path)


def _modified(path: Path) -> str:
    try:
        modified = path.stat().st_mtime
    except OSError:
        modified = 0.0
    return dt.datetime.fromtimestamp(modified, dt.timezone.utc).isoformat(timespec="seconds")


def _mirrored(place: Place) -> dict[str, str]:
    """{name: digest} of what Erudition mirrored into a project's folder."""
    record = read_json(place.folder / RECORD) if place.rel is None else {}
    files = record.get("files")
    return files if record.get("schema") == 1 and isinstance(files, dict) else {}


def _text(data: bytes) -> str:
    return data.decode("utf-8", errors="replace").replace("\r\n", "\n")


def _frontmatter(text: str) -> dict[str, Any] | None:
    """The text's frontmatter, None without a complete one."""
    data, body = parse_frontmatter(text.removeprefix("\ufeff"))
    return data if body else None


def _described_text(name: str, text: str) -> dict[str, str]:
    """{title, description, type}: from the frontmatter, the title else from
    the H1, else the file's name."""
    data = _frontmatter(text) or {}
    meta = data.get("metadata")
    heading = re.search(r"^# (.+)$", text, re.MULTILINE)
    kind = data.get("type") or (meta.get("type") if isinstance(meta, dict) else None)
    return {
        "title": _field(text, data, "name") or (heading[1].strip() if heading else "") or Path(name).stem,
        "description": _field(text, data, "description"),
        "type": kind if isinstance(kind, str) else "",
    }


def _field(text: str, data: dict[str, Any], key: str) -> str:
    """A frontmatter value as one line, a YAML block folded; "" when it is
    missing, empty or no text."""
    value = data.get(key, [])
    if isinstance(value, str) and value not in _BLOCK_SCALARS:
        return value
    block = re.search(rf"^{key}:[ \t]*+[>|]?[-+]?[ \t]*\n((?:[ \t]+.*\n|[ \t]*\n)*)", text, re.MULTILINE)
    return " ".join(block[1].split()) if block and key in data else ""


def _accepted(data: bytes, text: str) -> bytes | None:
    """The bytes to write for a new `text`, in the newline `data` uses. None
    refuses it: it is empty or not UTF-8, the old file isn't UTF-8, its
    frontmatter doesn't close, or a name or description the old one had is
    no longer readable."""
    try:
        old, new = data.decode(), text.replace("\r\n", "\n")
        new.encode()
    except UnicodeError:
        return None
    had, has = _frontmatter(_text(data)), _frontmatter(new)
    opens = [t.removeprefix("\ufeff").split("\n", 1)[0].strip() == "---" for t in (old, new)]
    if not new.strip() or (has is None and (had is not None or opens[1] and not opens[0])):
        return None
    if had is not None and has is not None and any(
            _field(_text(data), had, key) and not _field(new, has, key) for key in ("name", "description")):
        return None
    if new == _text(data):
        return data
    return new.replace("\n", "\r\n" if "\r\n" in old else "\n").encode()


def _session_cwd(project: Path) -> str:
    """The folder a project's sessions ran in, from its newest transcripts;
    "" when none says. A session that started in this very folder wins over
    one that only moved here."""
    found = ""
    for path in _newest(project.glob("*.jsonl"))[:_TRANSCRIPTS_READ]:
        cwd = _first_cwd(path)
        if claude_project_slug(Path(cwd)) == project.name:
            return cwd
        found = found or cwd
    return found


def _without_home(slug: str) -> str:
    """Claude Code's name for a project without this machine's home folder in
    front (`-Users-me-code-shop` is `code-shop`); whole for one elsewhere."""
    home = claude_project_slug(Path.home()) + "-"
    return slug[len(home):].lstrip("-") or slug if slug.lower().startswith(home.lower()) else slug


def _newest(paths: Iterator[Path]) -> list[Path]:
    aged = []
    for path in paths:
        with contextlib.suppress(OSError):
            if path.is_file() and not path.is_symlink():
                aged.append((path.stat().st_mtime, path))
    return [path for _, path in sorted(aged, reverse=True)]


def _first_cwd(transcript: Path) -> str:
    try:
        with transcript.open("rb") as f:
            head = f.read(_TRANSCRIPT_HEAD)
    except OSError:
        return ""
    for line in head.splitlines():
        with contextlib.suppress(ValueError, RecursionError):
            record = json.loads(line)
            if isinstance(record, dict) and isinstance(record.get("cwd"), str) and record["cwd"]:
                return record["cwd"]
    return ""


def _lines(raw: bytes | None) -> list[str]:
    return re.findall(r"[^\n]*\n|[^\n]+", (raw or b"").decode("utf-8", errors="surrogateescape"))


def _joined(lines) -> bytes:
    return "".join(lines).encode("utf-8", errors="surrogateescape")


def _block(place: Place, lines: list[str]) -> range:
    """The lines between Erudition's markers in a project's index, markers
    included; to the end when the block doesn't close."""
    start = next((i for i, line in enumerate(lines) if START in line), None)
    if place.rel is not None or start is None:
        return range(0)
    return range(start, next((i + 1 for i in range(start, len(lines)) if END in lines[i]), len(lines)))


def _links_to(line: str, name: str) -> bool:
    """Whether an index line links to the file `name` beside the index, as
    `[x](name)` or `[[name]]`."""
    wanted = unicodedata.normalize("NFC", name)
    line = unicodedata.normalize("NFC", line)
    if f"]({wanted})" in line:
        return True
    for angled, plain, wiki in _LINK.findall(line):
        if wiki and wiki.strip() in (wanted, wanted[: -len(".md")]):
            return True
        if unquote((angled or plain).split("#")[0]).removeprefix("./") == wanted:
            return True
    return False


def _with_lines_back(place: Place, lines: list[str], gone: tuple[_IndexLine, ...]) -> list[str]:
    out = list(lines)
    block = _block(place, lines)
    present = Counter(line.rstrip("\r\n") for i, line in enumerate(lines) if i not in block)
    newline = "\r\n" if any(line.endswith("\r\n") for line in [*lines, *(g.line for g in gone)]) else "\n"
    for one in gone:
        bare = one.line.rstrip("\r\n")
        if present[bare] > 0:
            present[bare] -= 1
            continue
        at = _position(place, out, one)
        if at and not out[at - 1].endswith("\n"):
            out[at - 1] += newline
        out.insert(at, one.line if at == len(out) or one.line.endswith("\n") else one.line + newline)
    return out


def _position(place: Place, lines: list[str], one: _IndexLine) -> int:
    bare = [line.rstrip("\r\n") for line in lines]
    after = None if one.after is None else one.after.rstrip("\r\n")
    if one.at <= len(lines) and (bare[one.at - 1] if one.at else None) == after:
        at = one.at
    else:
        at = bare.index(after) + 1 if after in bare else len(lines)
    block = _block(place, lines)
    return len(lines) if at in block and at != block.start else at


def _record(path: Path, within: float = _LISTING_WAIT) -> dict[str, Any]:
    """The JSON object in `path`; empty for anything else that lies there."""
    try:
        found = json.loads(_read(path, within) or b"")
    except (ValueError, RecursionError):
        return {}
    return found if isinstance(found, dict) else {}


def _when(record: dict[str, Any]) -> dt.datetime | None:
    """When the record says its memory was deleted, None without a zone."""
    try:
        deleted = dt.datetime.fromisoformat(record["deleted"])
    except (KeyError, TypeError, ValueError):
        return None
    return deleted if deleted.utcoffset() is not None else None


def _index_lines(record: dict[str, Any]) -> tuple[_IndexLine, ...] | None:
    """The record's index lines, None unless each is one line that links to
    the record's own file: an undo writes them into an index agents read."""
    name, listed, found = record.get("name"), record.get("index"), []
    if not isinstance(listed, list) or not isinstance(name, str):
        return None
    for raw in listed:
        if not isinstance(raw, dict):
            return None
        at, after, line = raw.get("at"), raw.get("after"), raw.get("line")
        if not isinstance(at, int) or at < 0 or not isinstance(line, str) or not isinstance(after, str | None):
            return None
        try:
            single = len(_lines(_joined([line]))) == 1
        except UnicodeEncodeError:
            return None
        if not single or not _links_to(line, name):
            return None
        found.append(_IndexLine(at, after, line))
    return tuple(sorted(found, key=lambda g: g.at))


def _reindexed(vault: Path) -> str | None:
    """Have the search index read what changed and forget what is gone."""
    try:
        with contextlib.closing(search_index.open_index(vault)) as conn:
            search_index.sync_index(conn, vault)
    except search_index.SearchIndexUnavailable:
        return None
    except (sqlite3.Error, OSError) as exc:
        return f"search index update skipped: {exc}"
    return None
