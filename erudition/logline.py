"""Append one event line to a Daily note's `## Log`.

The Daily note's Log is the vault's only event store. Each line reads

    - [[project]] what → outcome (source) ^id

with `→ outcome` and `^id` only when given. Automated writers pass an id (a
session id or commit sha) so the same event is never logged twice, even
after two machines merge their Daily notes.

`append_log_line` does the read-modify-write under the vault's writer lock
(`vault_lock`, shared by every Erudition note writer), so two writers on one
machine never lose a line. It returns
what happened; the MCP tool in erudition.server adds the search-index update
and the optional commit.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from erudition import access, dailynote
from erudition.interface import Interface
from erudition.manifest import machine_name, same_path_key

if TYPE_CHECKING:
    from erudition.vaultscan import Scan

LOCK_NAME = "log.lock"
_STALE_LOCK_SECONDS = 30.0
_TAKEOVER_STALE_SECONDS = 5.0
_UNWRITTEN_SECONDS = 2.0
_LOCK_TIMEOUT_SECONDS = 10.0
_REMOVE_RETRY_SECONDS = 2.0

_ID_RE = re.compile(r"^[A-Za-z0-9-]+$")
_PLACEHOLDER_RE = re.compile(r"\{\{\s*(date|title)(?::([^}]*))?\s*\}\}")


@dataclass(frozen=True)
class LogResult:
    """`status`: "written", "updated", "duplicate" or "refused"."""

    status: str
    message: str
    path: str = ""
    content: str = ""


@dataclass(frozen=True)
class Draft:
    """One Log line before it is written: what the digest's sources produce.
    `date` is YYYY-MM-DD, empty for today."""

    project: str
    what: str
    outcome: str = ""
    source: str = "manual"
    id: str = ""
    date: str = ""
    account: str = ""

    def line(self) -> str:
        return format_line(self.project, self.what, self.outcome, self.source, self.id, self.account)


@dataclass(frozen=True)
class LogEntry:
    """One line of a Daily's `## Log`, as written. `project` is its leading
    `[[link]]` target, None when the line doesn't start with one."""

    date: dt.date
    project: str | None
    line: str
    path: str


@dataclass(frozen=True)
class ParsedLine:
    """The parts of one line `format_line` wrote. `project` is the link as
    written, alias included."""

    project: str
    body: str
    source: str
    account: str
    id: str

    @property
    def what(self) -> str:
        return self.body.partition(" → ")[0]

    @property
    def outcome(self) -> str:
        return self.body.partition(" → ")[2]


_LINE_RE = re.compile(
    r"^- \[\[(?P<project>[^\]]+)\]\] (?P<body>.*?) \((?P<source>[^()\s,]+(?:, [^()\s,]+)?)\)(?: \^(?P<id>[A-Za-z0-9-]+))?\s*$"
)


def parse_line(line: str) -> ParsedLine | None:
    """The reverse of `format_line`; None for a line of another shape."""
    m = _LINE_RE.match(line)
    if not m:
        return None
    source, account = split_source(m["source"])
    return ParsedLine(m["project"], m["body"], source, account or "", m["id"] or "")


def commit_count(line: str | None) -> int | None:
    m = re.match(r"^- \[\[[^\]]+\]\] (\d+) commits?\b", line or "")
    return int(m.group(1)) if m else None


def _is_automated(line: str) -> bool:
    parsed = parse_line(line.strip())
    return parsed is not None and parsed.source.startswith("auto:")


def put_right(text: str, interface: Interface) -> str:
    """A Daily's `text` as its writers left it, where git's union merge of two
    machines' notes mixed its sections up. A Log line under the pending heading
    goes to the end of the Log, with the indented lines below it. What the Log
    has already goes away: a line with the same id or, without one, the same
    words, so a draft that was approved too; of two commit lines the higher
    count stays. A second pending heading right behind the first section goes.
    Any other line stays where it is. The readers and the writers of a Daily
    both go by this."""
    lines = text.split("\n")
    if dailynote.find_heading(lines, dailynote.PENDING) is None:
        return text
    fenced = dailynote.fenced(lines)
    if not (heads := dailynote.pending_headings(lines, fenced)):
        return text
    start, end = dailynote.section(lines, "Log") or (0, 0)
    moved: list[str] = []
    logged = {parsed.id or lines[i].strip(): (lines, i) for i in range(start, end) if (parsed := parse_line(lines[i].strip()))}
    gone = {i for head in heads[1:] for i in dailynote.with_blank_lines_above(lines, head)}
    stop = dailynote.section_end(lines, heads[-1])
    for i in range(heads[0] + 1, stop):
        parsed = parse_line(lines[i])
        block = range(i, next((n for n in range(i + 1, stop) if n in heads or not re.match(r"\s+\S", lines[n])), stop))
        if parsed is None or not fenced.isdisjoint(block) or any(_is_automated(lines[n]) for n in block[1:]):
            continue
        is_commits, key = parsed.source == "auto:git", parsed.id or lines[i].strip()
        if key in logged:
            if len(block) > 1:
                continue
            place, at = logged[key]
            if is_commits and (commit_count(lines[i]) or 0) > (commit_count(place[at]) or 0):
                place[at] = lines[i]
        elif interface.log.allows(parsed.source) and (is_commits and parsed.id or not parsed.source.startswith("auto:")):
            logged[key] = (moved, len(moved))
            moved += [lines[n] for n in block]
        else:
            continue
        gone.update(block)
    if not gone:
        return text
    text = "\n".join(line for i, line in enumerate(lines) if i not in gone)
    return dailynote.insert_log_line(text, "\n".join(moved)) if moved else text


_SUBJECT_RE = re.compile(r"^- \[\[([^\]|#]+)")


def read_log_lines(
    vault: Path,
    interface: Interface,
    projects: set[str] | None,
    days: int | None,
    order: Literal["newest", "oldest"] = "newest",
    today: dt.date | None = None,
    scan: Scan | None = None,
) -> list[LogEntry]:
    """`## Log` lines (never pending ones) of the Daily notes from the last
    `days` days, today included and counted like `list_pending` (None: every
    Daily), limited to lines about `projects` (None: all). Unreadable Dailies
    are skipped. `scan`: the vault's notes when the caller has them read."""
    found: list[LogEntry] = []
    wanted = None if projects is None else {name.casefold() for name in projects}
    for day, rel in _dailies(Path(vault), interface, days, today or dt.date.today(), scan):
        try:
            text = scan.text(rel) if scan else dailynote.read(Path(vault) / rel)[0]
        except (OSError, UnicodeDecodeError):
            continue
        lines = put_right(text, interface).split("\n")
        bounds = dailynote.section(lines, "Log")
        if bounds is None:
            continue
        for raw in lines[bounds[0] + 1:bounds[1]]:
            line = raw.strip()
            if not line.startswith("- "):
                continue
            match = _SUBJECT_RE.match(line)
            project = match.group(1).strip() if match else None
            if wanted is not None and (project or "").casefold() not in wanted:
                continue
            found.append(LogEntry(day, project, line, rel))
    if order == "newest":
        found.reverse()
    return found


def _dailies(vault: Path, interface: Interface, days: int | None, today: dt.date,
             scan: Scan | None = None) -> list[tuple[dt.date, str]]:
    """(date, vault-relative path) of existing Dailies, oldest first."""
    if days is not None:
        wanted = [(day, interface.daily_path(day)) for day in (today - dt.timedelta(days=back) for back in range(days, -1, -1))]
        return [(day, rel) for day, rel in wanted if (scan.has(rel) if scan else (vault / rel).is_file())]
    out = []
    for rel in scan.notes if scan else [path.relative_to(vault).as_posix() for path in access.notes_under(vault)]:
        day = interface.daily_date(rel)
        if day is not None:
            out.append((day, rel))
    return sorted(out)


def neutralise(text: str) -> str:
    """Text that can't break a Log line's shape: no wikilink brackets, no
    arrow, no `^id`, one line, and no half of a character."""
    text = _one_line(_whole(text)).replace("[[", "[").replace("]]", "]").replace("→", "->")
    return re.sub(r"(^|\s)\^(?=\S)", r"\1", text)


def split_source(tag: str) -> tuple[str, str | None]:
    """A Log line's `(source[, account])` tag as (source, account or None)."""
    source, comma, account = tag.partition(",")
    return source.strip(), (account.strip() or None) if comma else None


def format_line(
    project: str, what: str, outcome: str = "", source: str = "manual", id: str = "", account: str = "",
) -> str:
    """One Log line. A non-personal `account` goes after the source:
    `(manual, tundra)`."""
    line = f"- [[{project}]] {what}"
    if outcome:
        line += f" → {outcome}"
    line += f" ({source}, {account})" if account else f" ({source})"
    if id:
        line += f" ^{id}"
    return line


def append_log_line(
    vault: Path,
    interface: Interface,
    project: str,
    what: str,
    outcome: str = "",
    source: str = "manual",
    id: str = "",
    date: str = "",
    account: str = "",
) -> LogResult:
    """Append one Log line to the date's Daily. `account` is the
    non-personal account writing it, from the account resolver; the caller's
    `source` may never name one."""
    return _log(vault, interface, Draft(_whole(project), _whole(what), _whole(outcome), source, id, date, account), replace=False)


def existing_line(vault: Path, interface: Interface, date: str, id: str) -> str | None:
    """The line carrying `^id` in the Daily for `date` (YYYY-MM-DD), if any.
    Read only: the digest's dry run and its real run both ask it. Raises
    OSError or UnicodeDecodeError for a Daily that can't be read."""
    try:
        text, _ = dailynote.read(Path(vault) / interface.daily_path(dt.date.fromisoformat(date)))
    except FileNotFoundError:
        return None
    pattern = re.compile(rf"^\s*- .*\^{re.escape(id)}\s*$")
    return next((line.strip() for line in put_right(text, interface).split("\n") if pattern.match(line)), None)


def upsert_log_line(vault: Path, interface: Interface, draft: "Draft") -> LogResult:
    """Like append_log_line, but a line already carrying the draft's `^id` is
    replaced instead of skipped: for automated lines that grow during a day.
    Status "written", "updated" or "duplicate" (identical line present).
    The append for a new id runs under the same hold of the lock, so no
    writer slips in between the search and the append."""
    if not draft.id:
        return LogResult("refused", "Refused: upsert needs an id. Nothing written.")
    return _log(vault, interface, draft, replace=True)


def _log(vault: Path, interface: Interface, draft: Draft, replace: bool) -> LogResult:
    """Write the draft's line to its date's Daily, creating the note from the
    template. With `replace`, a line of an existing Daily that ends in the
    draft's `^id` is rewritten; otherwise an id already in the note is a
    duplicate."""
    source, id = draft.source.strip(), draft.id.strip()
    prepared = _prepare(vault, interface, draft, source, id)
    if isinstance(prepared, LogResult):
        return prepared
    day, rel, target, line = prepared

    with vault_lock(vault):
        existed = target.is_file()
        if existed:
            text, newline = dailynote.read(target)
            text = put_right(text, interface)
        else:
            raw = _from_template(Path(vault), interface, day, target.stem)
            newline = "\r\n" if "\r\n" in raw else "\n"
            text = raw.replace("\r\n", "\n")

        if replace and existed:
            lines = text.split("\n")
            # platform: git's union merge (Daily/** merge=union) keeps both machines' copies of a line they each updated.
            copies = [i for i, existing in enumerate(lines) if re.match(rf"^\s*- .*\^{re.escape(id)}\s*$", existing)]
            if copies:
                first, extra = copies[0], copies[1:]
                if lines[first].strip() == line and not extra:
                    return LogResult("duplicate", f"Unchanged: ^{id} in {rel}.", rel)
                lines[first] = line
                updated = "\n".join(existing for i, existing in enumerate(lines) if i not in extra)
                dailynote.write_atomic(vault, target, updated.replace("\n", newline), newline="")
                return LogResult("updated", f"Updated in {rel}: {line}", rel, updated)

        if id and re.search(rf"\^{re.escape(id)}(?=\s|$)", text, re.MULTILINE):
            return LogResult("duplicate", f"Already logged: ^{id} is in {rel}. Nothing written.", rel)

        updated = dailynote.insert_log_line(text, line).replace("\n", newline)
        dailynote.write_atomic(vault, target, updated, newline="")

    message = f"Logged to {rel}{'' if existed else ' (created)'}: {line}"
    if not _resolves(Path(vault), _one_line(draft.project)):
        message += f"\n⚠️ [[{_one_line(draft.project)}]] links to no note in the vault."
    return LogResult("written", message, rel, updated)


def _prepare(
    vault: Path, interface: Interface, draft: Draft, source: str, id: str
) -> LogResult | tuple[dt.date, str, Path, str]:
    """The draft's (day, Daily path, file, Log line), each field on one line,
    or the refusal when `_check` or its date refuses it."""
    project, what, outcome = _one_line(draft.project), _one_line(draft.what), _one_line(draft.outcome)
    refusal = _check(interface, project, what, source, id)
    if refusal:
        return LogResult("refused", f"Refused: {refusal}. Nothing written.")
    try:
        day = dt.date.fromisoformat(draft.date) if draft.date else dt.date.today()
    except ValueError:
        return LogResult("refused", f"Refused: date {draft.date!r} is not YYYY-MM-DD. Nothing written.")
    rel = interface.daily_path(day)
    return day, rel, Path(vault) / rel, format_line(project, what, outcome, source, id, draft.account)


def _check(interface: Interface, project: str, what: str, source: str, id: str) -> str | None:
    if not project:
        return "project is empty"
    if not what:
        return "what is empty"
    if "," in source:
        return f"source {source!r} may not name an account"
    if not interface.log.allows(source):
        allowed = ", ".join(interface.log.sources)
        return f"source {source!r} is not one of the vault's log sources ({allowed})"
    if source.startswith("auto:") and not id:
        return f"an automated line ({source}) needs an id"
    if id and not _ID_RE.match(id):
        return f"id {id!r} may hold only letters, digits and hyphens"
    return None


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _whole(text: str) -> str:
    """With the sign for an unknown character in place of half of one, which
    JSON can carry and UTF-8 can't."""
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _from_template(vault: Path, interface: Interface, day: dt.date, title: str) -> str:
    """The text a Daily begins with. Raises OSError for a template that is
    there and can't be read: a Daily begun without it never gets its
    sections."""
    template = vault / interface.folders.daily_template
    try:
        text = None if template.is_dir() else dailynote.read_text(template)
    except (FileNotFoundError, NotADirectoryError):
        text = None
    if text is None:
        text = "---\ntype: daily\ndate: {{date:YYYY-MM-DD}}\n---\n\n# {{date:YYYY-MM-DD}}\n\n## Log\n"

    def fill(match: re.Match[str]) -> str:
        if match.group(1) == "title":
            return title
        fmt = (match.group(2) or "YYYY-MM-DD").strip()
        return (
            fmt.replace("YYYY", f"{day.year:04d}")
            .replace("MM", f"{day.month:02d}")
            .replace("DD", f"{day.day:02d}")
        )

    return _PLACEHOLDER_RE.sub(fill, text)


def _resolves(vault: Path, link: str) -> bool:
    """Whether an Obsidian link target names a note: a vault path, or a
    basename anywhere in the vault."""
    target = link.split("|", 1)[0].split("#", 1)[0].strip()
    if not target:
        return False
    name = target if target.endswith(".md") else f"{target}.md"
    if "/" in target and (vault / name).is_file():
        return True
    wanted = same_path_key(Path(name).name)
    return any(same_path_key(one) == wanted for at, _, names in access.walk(vault)
               if ".obsidian" not in at.parts and ".erudition" not in at.parts for one in names)


_held = threading.local()


def _pid_alive(pid: int) -> bool:
    """Whether a process with this pid is running on this machine. A pid the
    OS has reused for another process counts as alive."""
    if sys.platform == "win32":
        # platform: os.kill(pid, 0) on Windows terminates the process, and its exit code is there before it let go of its files, so ask whether it has ended.
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        synchronize, ended, access_denied = 0x100000, 0, 5
        handle = kernel32.OpenProcess(synchronize, False, pid)
        if not handle:
            return ctypes.get_last_error() == access_denied
        try:
            return kernel32.WaitForSingleObject(handle, 0) != ended
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _holder_died(content: str) -> bool:
    """Whether a lock's `<pid> <host>` (the digest's run lock adds a third
    token) names a process on this machine that is no longer running. A lock
    without a host (written by 0.5.3, or a digest lock before 0.10.1) or not
    yet written can't tell, so it waits for the stale age."""
    pid, host = (content.split() + ["", ""])[:2]
    return pid.isdigit() and host == machine_name() and not _pid_alive(int(pid))


def _abandoned(path: Path, stale_seconds: float | None = None) -> bool:
    """Whether a lock is past `stale_seconds` (the writer lock's stale age
    when None) or its holder died."""
    try:
        if time.time() - path.stat().st_mtime > (_STALE_LOCK_SECONDS if stale_seconds is None else stale_seconds):
            return True
        content = path.read_text(encoding="utf-8")
        return _holder_died(content) if content else _never_written(path)
    except OSError:
        return False


def _never_written(path: Path) -> bool:
    """Whether the holder of an empty lock died before it wrote its name. It
    keeps the file open from creating it until the name is in, so a file that
    nobody has open and that is still empty afterwards has no holder. Raises
    OSError for one that somebody has open, or whose disk can't tell: that
    lock waits for the stale age."""
    before = path.stat()
    if time.time() - before.st_mtime <= _UNWRITTEN_SECONDS or not before.st_ino:
        return False
    if sys.platform == "win32":
        # platform: Windows refuses to rename a file, even to its own name, while another process has it open.
        os.rename(path, path)
        return not path.read_bytes() and path.stat().st_ino == before.st_ino
    fd = os.open(path, os.O_RDONLY)
    try:
        _mark_open(fd)
        return not os.read(fd, 1) and path.stat().st_ino == before.st_ino
    finally:
        os.close(fd)


def _mark_open(fd: int) -> None:
    """Until `fd` is closed, also by a kill, nobody else can do the same.
    Raises OSError when somebody has. Windows tells of an open file without it."""
    if sys.platform != "win32":
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _take_over(path: Path, stale_seconds: float | None = None) -> None:
    """Remove an abandoned lock (stale, or its holder died), never a live one.
    Takeovers run one at a time under `<lock>.takeover` and re-check inside
    it, so a lock another writer created after the caller's check is never
    moved or removed: while an abandoned lock exists nobody else can create
    one, and only the guard holder deletes it. A guard older than
    `_TAKEOVER_STALE_SECONDS` belongs to a takeover that died, and is cleared
    for the next attempt."""
    guard = path.with_name(f"{path.name}.takeover")
    try:
        fd = os.open(guard, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except (FileExistsError, PermissionError):
        try:
            if time.time() - guard.stat().st_mtime > _TAKEOVER_STALE_SECONDS:
                guard.unlink(missing_ok=True)
        except OSError:
            pass
        time.sleep(0.01)
        return
    os.close(fd)
    try:
        if _abandoned(path, stale_seconds):
            path.unlink()
    except OSError:
        pass
    finally:
        guard.unlink(missing_ok=True)


def vault_lock(vault: Path, wait: float | None = None):
    """The one lock every Erudition writer to a vault note holds from its
    read through its write: `.erudition/log.lock`."""
    return file_lock(Path(vault) / ".erudition" / LOCK_NAME, wait)


def _refresh_while_held(path: Path, released: threading.Event) -> None:
    """Touch a held lock every third of the stale age, so a holder that runs
    long (many Dailies, renames retried while a reader has a file open) is
    never taken for a crashed one. A crashed holder stops touching it."""
    while not released.wait(_STALE_LOCK_SECONDS / 3):
        try:
            os.utime(path)
        except PermissionError:
            continue
        except OSError:
            return


def _remove_lock(path: Path) -> None:
    deadline = time.monotonic() + _REMOVE_RETRY_SECONDS
    while True:
        try:
            path.unlink()
            return
        except PermissionError:
            # platform: Windows refuses to delete a file a waiter has open to read its holder.
            if time.monotonic() > deadline:
                return
            time.sleep(0.005)
        except OSError:
            return


@contextmanager
def file_lock(path: Path, wait: float | None = None) -> Iterator[None]:
    """An exclusive lock file holding `<pid> <host>`: created with O_EXCL,
    retried until free or for `wait` seconds (`_LOCK_TIMEOUT_SECONDS` when
    None), taken over when stale or when its holder died. Re-entrant within
    one thread, so a writer that already holds it can call another writer
    (upsert → append)."""
    held = vars(_held).setdefault("paths", set())
    key = str(path)
    if key in held:
        yield
        return
    dailynote.ensure_workdir(path.parent)
    wait = _LOCK_TIMEOUT_SECONDS if wait is None else wait
    mine = f"{os.getpid()} {machine_name()}".encode()
    deadline = time.monotonic() + wait
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            if time.monotonic() > deadline:
                raise TimeoutError(f"Log lock {path} held for over {wait:.0f}s") from None
            if _abandoned(path):
                _take_over(path)
                if not path.exists():
                    continue
            time.sleep(0.01)
        except PermissionError:
            # platform: Windows refuses O_EXCL create while the previous holder's delete is pending.
            if time.monotonic() > deadline:
                raise
            time.sleep(0.01)
    held.add(key)
    released = threading.Event()
    heartbeat = threading.Thread(target=_refresh_while_held, args=(path, released), daemon=True)
    try:
        try:
            with suppress(OSError):
                _mark_open(fd)
            os.write(fd, mine)
        finally:
            os.close(fd)
        heartbeat.start()
        yield
    finally:
        released.set()
        if heartbeat.is_alive():
            heartbeat.join(timeout=1)
        held.discard(key)
        _remove_lock(path)
