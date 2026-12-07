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

import os
import re
import threading
import time
from pathlib import Path

from erudition.workdir import NAME as WORKDIR
from erudition.workdir import ensure as ensure_workdir

# platform: Windows can't replace a file a reader has open without FILE_SHARE_DELETE, as Python's open() does.
_REPLACE_RETRY_SECONDS = 5.0
PENDING = "Log (pending)"
_HEADING_RE = re.compile(r"^#{1,2}\s")


def read(target: Path) -> tuple[str, str]:
    """(text with `\\n` newlines, the newline the file uses), retried for a
    moment while another writer's rename is in flight."""
    deadline = time.monotonic() + _REPLACE_RETRY_SECONDS
    while True:
        try:
            with target.open(encoding="utf-8", newline="") as f:
                raw = f.read()
            break
        except PermissionError:
            if time.monotonic() > deadline or not target.exists():
                raise
            time.sleep(0.005)
    newline = "\r\n" if "\r\n" in raw else "\n"
    return raw.replace("\r\n", "\n"), newline


def write_atomic(vault: Path, target: Path, text: str, newline: str | None = None) -> None:
    """Replace `target` (a file in `vault`) with `text` in one rename.
    `newline` is passed to open(): "" or "\\n" writes `text` as it is, None
    translates `\\n` to the platform's line ending (what Path.write_text does).

    The temp file lives in the vault's `.erudition/`, which git ignores: one
    beside the note would be listed by a concurrent `git add -A` (the Stop
    hook, obsidian-git) and gone by the time git opened it, failing the add.
    A symlinked note has its link target replaced, so the link survives. A
    note on another volume than `.erudition/` (behind a junction or mount)
    gets its temp file beside it, since a rename can't cross volumes.
    """
    target = Path(os.path.realpath(target))
    target.parent.mkdir(parents=True, exist_ok=True)
    workdir = ensure_workdir(Path(vault) / WORKDIR)
    temp_dir = workdir if os.stat(workdir).st_dev == os.stat(target.parent).st_dev else target.parent
    temp = temp_dir / f".write-{os.getpid()}-{threading.get_ident()}.erudition.tmp"
    try:
        with temp.open("w", encoding="utf-8", newline=newline) as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        _replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)


def _replace(temp: Path, target: Path) -> None:
    deadline = time.monotonic() + _REPLACE_RETRY_SECONDS
    while True:
        try:
            os.replace(temp, target)
            return
        except PermissionError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.005)


def read_text(target: Path) -> str:
    """`target.read_text(encoding="utf-8")` for a reader that holds no lock:
    retried for a moment while a writer's rename is in flight."""
    deadline = time.monotonic() + _REPLACE_RETRY_SECONDS
    while True:
        try:
            return target.read_text(encoding="utf-8")
        except PermissionError:
            if time.monotonic() > deadline or not target.exists():
                raise
            time.sleep(0.005)


def insert_log_line(text: str, line: str) -> str:
    """`text` with `line` at the end of its `## Log` section; the section is
    added after `## Goals` (else at the end) when missing, and a lone `-`
    placeholder in it is replaced."""
    lines = text.split("\n")
    start = find_heading(lines, "Log")
    if start is None:
        lines, start = _add_log_section(lines)

    end = start + 1
    while end < len(lines) and not _HEADING_RE.match(lines[end]):
        end += 1

    body = [i for i in range(start + 1, end) if lines[i].strip()]
    if len(body) == 1 and lines[body[0]].strip() == "-":
        lines[body[0]] = line
    else:
        at = (body[-1] + 1) if body else start + 1
        lines.insert(at, line)
    return "\n".join(lines)


def find_heading(lines: list[str], name: str) -> int | None:
    for i, text in enumerate(lines):
        if text.strip() == f"## {name}":
            return i
    return None


def _add_log_section(lines: list[str]) -> tuple[list[str], int]:
    """(lines with an empty `## Log` added, its index): before the heading
    that follows `## Goals` with a blank line between, else at the end."""
    goals = find_heading(lines, "Goals")
    if goals is None:
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ["", "## Log", ""]
        return lines, len(lines) - 2
    at = goals + 1
    while at < len(lines) and not _HEADING_RE.match(lines[at]):
        at += 1
    if at == len(lines):
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ["", "## Log", ""]
        return lines, len(lines) - 2
    lines[at:at] = ["## Log", ""]
    return lines, at


def section(lines: list[str], name: str) -> tuple[int, int] | None:
    """(heading index, index of the next heading or len) for `## name`."""
    start = find_heading(lines, name)
    if start is None:
        return None
    end = start + 1
    while end < len(lines) and not _HEADING_RE.match(lines[end]):
        end += 1
    return start, end


def insert_pending(lines: list[str], line: str) -> list[str]:
    pending = section(lines, PENDING)
    if pending:
        body = [i for i in range(pending[0] + 1, pending[1]) if lines[i].strip()]
        at = (body[-1] + 1) if body else pending[0] + 1
        lines.insert(at, line)
        return lines
    log = section(lines, "Log")
    if log is None:
        lines = insert_log_line("\n".join(lines), "-").split("\n")
        log = section(lines, "Log")
    if log is None:
        raise RuntimeError("insert_log_line did not create a ## Log section")
    start, end = log
    last = max([i for i in range(start, end) if lines[i].strip()] or [start])
    block = ["", f"## {PENDING}", line]
    if last + 1 < len(lines) and _HEADING_RE.match(lines[last + 1]):
        block.append("")
    lines[last + 1:last + 1] = block
    return lines


def drop_empty_pending(lines: list[str]) -> list[str]:
    """`lines` without an empty `## Log (pending)` section; the blank lines
    left at the join collapse into one (none at the end)."""
    bounds = section(lines, PENDING)
    if bounds is None:
        return lines
    start, end = bounds
    if any(lines[i].strip() for i in range(start + 1, end)):
        return lines
    del lines[start:end]
    while start > 0 and not lines[start - 1].strip() and (start == len(lines) or not lines[start].strip()):
        del lines[start - 1]
        start -= 1
    if start < len(lines) and start > 0 and lines[start - 1].strip() and _HEADING_RE.match(lines[start]):
        lines.insert(start, "")
    return lines
