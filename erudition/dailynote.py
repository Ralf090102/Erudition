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
import threading
import time
from pathlib import Path

from erudition.workdir import NAME as WORKDIR
from erudition.workdir import ensure as ensure_workdir

# platform: Windows can't replace a file a reader has open without FILE_SHARE_DELETE, as Python's open() does.
_REPLACE_RETRY_SECONDS = 5.0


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
