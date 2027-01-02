"""Reading and writing a vault note so no reader ever sees half of it.

Every Erudition note writer (the Log and pending writers, the MCP write tools)
writes through `write_atomic`: the new text goes to a temp file beside the
note, is flushed to disk, and replaces the note in one rename. A reader that
doesn't take the writer lock (`read_note`, Obsidian, git) sees the old note
or the new one, never the empty or half-written file an in-place rewrite
shows between its truncate and its write (v4/03's model test saw one).

`read` returns a note's text with `\\n` newlines plus the newline it used,
so a writer can hand the same newline back to `write_atomic`.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import secrets
import stat
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

from erudition.manifest import text_in

WORKDIR = ".erudition"
# platform: Windows can't replace a file a reader has open without FILE_SHARE_DELETE, as Python's open() does.
_REPLACE_RETRY_SECONDS = 5.0
_LEFT_SECONDS = 3600.0
PENDING = "Log (pending)"
_HEADING_RE = re.compile(r"^#{1,2}\s")
FENCE_RE = re.compile(r"^\s*(```|~~~)")


class VaultGone(OSError):
    """The vault isn't at its place: it was moved or renamed, or its disk isn't connected."""

    def __init__(self, vault: Path) -> None:
        super().__init__(f"The vault isn't at its place: {vault}")
        self.strerror = "The vault isn't at its place"


class Place:
    """Where the vault was when a program that stays began."""

    def __init__(self, vault: Path, manifest_path: str) -> None:
        self.vault = vault
        self._folder, self._workdir = _number_of(vault), _number_of(vault / WORKDIR)
        within = os.path.normpath(vault)
        signs = (vault / manifest_path, vault / ".git")
        self._signs = [sign for sign in signs if Path(os.path.normpath(sign)).is_relative_to(within) and os.path.exists(sign)]

    def is_left(self) -> bool:
        """Whether the vault isn't there any more. A folder that stands there
        now may be another one: some program knew the old path and made it, or
        the vault's disk isn't connected and its place is empty. That one has
        neither the manifest nor git, so for a vault that had none of them any
        folder will do. The vault's own folder may lose both. It is known by
        its number and that of its `.erudition/`, since some file systems give
        a number to the next folder that is made."""
        now = _number_of(self.vault)
        if now is None or not self._signs:
            return now is None
        if any(os.path.exists(sign) for sign in self._signs):
            return False
        workdir = _number_of(self.vault / WORKDIR)
        return now != self._folder or workdir is None or self._workdir not in (None, workdir)


def _number_of(folder: Path) -> tuple[int, int] | None:
    """The disk's and the folder's own; None where no folder is."""
    try:
        found = os.stat(folder)
    except OSError:
        return None
    return (found.st_dev, found.st_ino) if stat.S_ISDIR(found.st_mode) else None


@contextlib.contextmanager
def _while_it_is_there(vault: Path) -> Iterator[None]:
    """What fails since `vault` went raises VaultGone."""
    try:
        yield
    except OSError as exc:
        if isinstance(exc, VaultGone) or os.path.isdir(vault):
            raise
        raise VaultGone(vault) from exc


def make_sure_of(vault: Path) -> None:
    """Raises VaultGone when the vault isn't at its place, for whoever says
    that something is deleted or nothing is there: a file that went with its
    vault looks the same."""
    if not os.path.isdir(vault):
        raise VaultGone(vault)


def make_in(vault: Path, folder: Path) -> None:
    """`folder` and those above it, one by one up to `vault`, which is never
    made: at the old place of a vault that was moved, a note would lie in a
    folder that nobody looks into. Raises VaultGone instead."""
    if os.path.isdir(folder):
        return
    if folder == vault:
        raise VaultGone(vault)
    make_in(vault, folder.parent)
    with _while_it_is_there(vault):
        folder.mkdir(exist_ok=True)


def ensure_workdir(folder: Path) -> Path:
    """Create `folder`, with those above it. A `.erudition` folder, or one
    below it, is made in its vault only, with a `.gitignore` of `*`; without
    the vault it raises VaultGone. Returns `folder`.

    `.erudition/` holds everything Erudition derives per machine (search
    index, lint and render caches, locks, digest state and log). Nothing in
    it may be committed: it differs per machine and would conflict the
    moment two machines share the vault. The `.gitignore` makes that hold
    even in a vault whose own `.gitignore` doesn't list it and whose git sync
    runs `git add -A`."""
    if folder.name != WORKDIR:
        above = next((parent for parent in folder.parents if parent.name == WORKDIR), None)
        if above is None:
            folder.mkdir(parents=True, exist_ok=True)
        else:
            make_in(ensure_workdir(above).parent, folder)
        return folder
    make_in(folder.parent, folder)
    ignore = folder / ".gitignore"
    if not _ignores_all(ignore):
        temp = _temp_in(folder)
        with contextlib.suppress(OSError):
            try:
                with _opened_anew(temp, 0o666) as f:
                    f.write(_IGNORE)
                os.replace(temp, ignore)
            finally:
                temp.unlink(missing_ok=True)
    return folder


_IGNORE = b"# Derived, per machine: never commit.\n*\n"
_IGNORES_ALL = {b"*", b"/*", b"**", b"/**", b"**/*"}


def _ignores_all(ignore: Path) -> bool:
    """Releases before 0.31 wrote it in place, and a kill left a part of it.
    One that is held isn't known, and stays. One of the whole length isn't
    read, since each write asks."""
    try:
        return ignore.stat().st_size == len(_IGNORE) or not _IGNORES_ALL.isdisjoint(line.rstrip() for line in ignore.read_bytes().splitlines())
    except OSError as exc:
        return not isinstance(exc, FileNotFoundError)


def _temp_in(folder: Path) -> Path:
    return folder / f".write-{secrets.token_hex(16)}.erudition.tmp"


def _retrying(action, source: Path, within: float | None = None):
    """`action()`, retried for up to `within` seconds (else
    `_REPLACE_RETRY_SECONDS`) while it raises PermissionError (a rename in
    flight, a reader holding the file open) and `source` exists."""
    deadline = time.monotonic() + (_REPLACE_RETRY_SECONDS if within is None else within)
    while True:
        try:
            return action()
        except PermissionError:
            if time.monotonic() > deadline or not source.exists():
                raise
            time.sleep(0.005)


def read(target: Path) -> tuple[str, str]:
    """(text with `\\n` newlines, the newline the file uses), retried for a
    moment while another writer's rename is in flight."""
    raw = _retrying(lambda: target.read_bytes().decode("utf-8"), target)
    return raw.replace("\r\n", "\n"), "\r\n" if "\r\n" in raw else "\n"


class Overtaken(OSError):
    """Another program changed the file since it was read; it is as that left it."""


def write_atomic(vault: Path, target: Path, text: str, newline: str | None = None, was: bytes | None = None, private: bool = False) -> None:
    """Replace `target` (a file in `vault`) with `text` in one rename.
    `newline` is passed to open(): "" or "\\n" writes `text` as it is, None
    translates `\\n` to the platform's line ending (what Path.write_text does).

    The temp file lives in the vault's `.erudition/`, which git ignores: one
    beside the note would be listed by a concurrent `git add -A` (the Stop
    hook, obsidian-git) and gone by the time git opened it, failing the add.
    A symlinked note has its link target replaced, so the link survives. A
    note on another volume than `.erudition/` (behind a junction or mount)
    gets its temp file beside it, since a rename can't cross volumes.

    `private`: only this OS user may read what is written, from its first byte
    on and in the temp file too, whoever could read `target` before. On
    Windows, where files have no mode, it is as private as its folder.
    """
    write_bytes_atomic(vault, target, text.replace("\n", os.linesep if newline is None else newline or "\n").encode(), was, private)


def write_bytes_atomic(vault: Path, target: Path, data: bytes, was: bytes | None = None, private: bool = False) -> None:
    """`write_atomic` for bytes; `target` may lie outside the vault. With
    `was`, what the caller read there (`bytes_in`), it is replaced only while
    it still holds that: raises `Overtaken` when a program that takes no lock
    of ours saved it since."""
    target = Path(os.path.realpath(target))
    if not replace_while(vault, target, data, lambda: was is None or bytes_in(target) == was, private):
        raise Overtaken(f"{target} was changed by another program meanwhile")


def replace_while(vault: Path, target: Path, data: bytes, may_go: Callable[[], bool], private: bool = False) -> bool:
    """Replace `target` with `data` in one rename, if `may_go()` says so of
    what is there at that moment; whether it did. It is asked once the new
    bytes are on disk, and again at every try, so waiting for a file in use
    never overwrites what its writer left there. A file that is replaced
    keeps its mode, unless it is to be `private`. Raises VaultGone, with nothing written, when the vault
    isn't at its place, also when it goes meanwhile."""
    with _while_it_is_there(Path(vault)):
        return _replace_while(Path(vault), target, data, may_go, private)


def _replace_while(vault: Path, target: Path, data: bytes, may_go: Callable[[], bool], private: bool) -> bool:
    workdir = ensure_workdir(vault / WORKDIR)
    root = next((root for root in (vault, Path(os.path.realpath(vault))) if target.is_relative_to(root)), None)
    if root is None:
        target.parent.mkdir(parents=True, exist_ok=True)
    else:
        make_in(root, target.parent)
    temp_dir = workdir if os.stat(workdir).st_dev == os.stat(target.parent).st_dev else target.parent
    temp = _temp_in(temp_dir)
    mode = 0o600 if private else _mode_of(target)
    fresh = _opened_anew(temp, 0o666 if mode is None else mode)

    def replaced() -> bool:
        if not may_go():
            return False
        os.replace(temp, target)
        return True

    try:
        with fresh as f:
            if sys.platform != "win32" and mode is not None:
                os.fchmod(f.fileno(), mode)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            written = os.fstat(f.fileno()).st_mtime
        is_replaced = _retrying(replaced, temp)
    finally:
        temp.unlink(missing_ok=True)
    _drop_leftovers(temp_dir, written)
    return is_replaced


def bytes_in(target: Path, within: float | None = None) -> bytes:
    """Nothing for a file that isn't there."""
    try:
        return _retrying(target.read_bytes, target, within)
    except FileNotFoundError:
        return b""


def delete(target: Path, within: float | None = None) -> None:
    """Nothing happens to a file that isn't there."""
    _retrying(lambda: target.unlink(missing_ok=True), target, within)


def _mode_of(target: Path) -> int | None:
    """For the file that replaces `target`: the same, and its owner may read
    it. None for a file that isn't there, and on Windows, where files have none."""
    if sys.platform != "win32":
        with contextlib.suppress(FileNotFoundError):
            return stat.S_IMODE(target.stat().st_mode) & 0o777 | stat.S_IRUSR
    return None


def _opened_anew(path: Path, mode: int) -> io.BufferedWriter:
    """`path`, made by this call and by nobody before: its folder may be
    another account's, who could have laid a link there."""
    return open(path, "xb", opener=lambda name, flags: os.open(name, flags | getattr(os, "O_NOFOLLOW", 0), mode))


_OF_A_WRITE = re.compile(r"\.(write|memory|mirror)-.*\.erudition\.tmp")
"""The last two are those of releases before 0.25."""
_OF_THE_WORKDIR = re.compile(rf"{_OF_A_WRITE.pattern}|\.ui(-[a-z]+)?-\d+\.tmp|hotspots\.json\.tmp")
_OF_THE_SESSIONS = re.compile(r"(split|window)-[0-9a-f]{24}\.\d+-\d+\.tmp")
"""What is kept of a session, in `sessions/` of the workdir."""


def _drop_leftovers(folder: Path, now: float) -> None:
    """Remove the temp files that killed writes left in `folder` (`is_left`).
    In `.erudition/` also those of Erudition's files that aren't written by
    `write_atomic`, or weren't always."""
    places = {folder: _OF_THE_WORKDIR, folder / "sessions": _OF_THE_SESSIONS} if folder.name == WORKDIR else {folder: _OF_A_WRITE}
    for place, names in places.items():
        with contextlib.suppress(OSError), os.scandir(place) as found:
            for name in [entry.name for entry in found if names.fullmatch(entry.name)]:
                with contextlib.suppress(OSError):
                    if is_left(place / name, now):
                        (place / name).unlink()


def is_left(temp: Path, now: float) -> bool:
    """Whether a temp file is from more than an hour before `now`, which is by
    the clock of the same disk: a write renames its own within seconds."""
    return now - temp.stat().st_mtime > _LEFT_SECONDS


def read_json(path: Path) -> dict:
    """The JSON object in `path`; empty when the file is missing, unreadable,
    nested too deep to read or holds anything else."""
    try:
        data = json.loads(text_in(path.read_bytes()))
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


class Held(PermissionError):
    """The file is there but can't be read, as when another program holds it:
    what is in it isn't known."""


def json_to_change(path: Path, within: float | None = None) -> dict:
    """The JSON object in `path` for a caller that writes something by it, as
    that file with a change: empty when there is no file or it holds anything
    else. It waits for a file that another program holds, for up to `within`
    seconds if given, and raises `Held` in the end, since what it takes for
    empty would be lost."""
    try:
        data = json.loads(text_in(bytes_in(path, within)))
    except PermissionError as exc:
        raise Held(exc.errno, "it can't be read; another program may be using it", str(path)) from exc
    except (ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def read_text(target: Path, within: float | None = None) -> str:
    """`target.read_text(encoding="utf-8")` for a reader that holds no lock:
    retried for up to `within` seconds while a writer's rename is in flight."""
    return _retrying(lambda: target.read_text(encoding="utf-8"), target, within)


def insert_log_line(text: str, line: str) -> str:
    """`text` with `line` at the end of its `## Log` section; the section is
    added after `## Goals` (else at the end) when missing, and a lone `-`
    placeholder in it is replaced."""
    lines = text.split("\n")
    start = find_heading(lines, "Log")
    if start is None:
        start = _add_log_section(lines)
    body = _body(lines, start, section_end(lines, start))
    if len(body) == 2 and lines[body[1]].strip() == "-":
        lines[body[1]] = line
    else:
        lines.insert(body[-1] + 1, line)
    return "\n".join(lines)


def find_heading(lines: list[str], name: str) -> int | None:
    return next((i for i, text in enumerate(lines) if text.strip() == f"## {name}"), None)


def fenced(lines: list[str]) -> set[int]:
    """The indexes of the lines in fenced code, fences included."""
    found: set[int] = set()
    inside = None
    for i, text in enumerate(lines):
        mark = FENCE_RE.match(text)
        if mark and inside in (None, mark[1]):
            inside = None if inside else mark[1]
            found.add(i)
        elif inside:
            found.add(i)
    return found


def section_end(lines: list[str], start: int) -> int:
    """The index of the first heading after `start`, or len. An indented one
    is a comment in some code, but for the two that `find_heading` finds."""
    ends = ("## Log", f"## {PENDING}")
    return next((i for i in range(start + 1, len(lines)) if _HEADING_RE.match(lines[i]) or lines[i].strip() in ends), len(lines))


def with_blank_lines_above(lines: list[str], at: int) -> range:
    """The index `at`, and those of the blank lines right above it."""
    first = at
    while first > 0 and not lines[first - 1].strip():
        first -= 1
    return range(first, at + 1)


def _body(lines: list[str], start: int, end: int) -> list[int]:
    """The indexes of a section's lines that hold text, its heading first."""
    return [i for i in range(start, end) if lines[i].strip()]


def _add_log_section(lines: list[str]) -> int:
    """Add an empty `## Log` to `lines` and return its index: before the
    heading that follows `## Goals` with a blank line between, else at the end."""
    goals = find_heading(lines, "Goals")
    at = len(lines) if goals is None else section_end(lines, goals)
    if at < len(lines):
        lines[at:at] = ["## Log", ""]
        return at
    while lines and not lines[-1].strip():
        lines.pop()
    lines += ["", "## Log", ""]
    return len(lines) - 2


def section(lines: list[str], name: str) -> tuple[int, int] | None:
    """(heading index, index of the next heading or len) for `## name`."""
    start = find_heading(lines, name)
    return None if start is None else (start, section_end(lines, start))


def pending_headings(lines: list[str], fenced: set[int]) -> list[int]:
    """The index of the pending heading, and of each that a merge left right
    behind its section. One further down, or in fenced code, is only text."""
    found: list[int] = []
    at = find_heading(lines, PENDING)
    while at is not None and at not in fenced:
        found.append(at)
        end = section_end(lines, at)
        at = end if end < len(lines) and lines[end].strip() == f"## {PENDING}" else None
    return found


def insert_pending(lines: list[str], line: str) -> list[str]:
    pending = section(lines, PENDING)
    if pending:
        lines.insert(_body(lines, *pending)[-1] + 1, line)
        return lines
    start = find_heading(lines, "Log")
    if start is None:
        start = _add_log_section(lines)
        lines.insert(start + 1, "-")
    after = _body(lines, start, section_end(lines, start))[-1] + 1
    block = ["", f"## {PENDING}", line]
    if after < len(lines) and _HEADING_RE.match(lines[after]):
        block.append("")
    lines[after:after] = block
    return lines
