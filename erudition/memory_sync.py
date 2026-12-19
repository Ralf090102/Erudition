"""Mirror a vault's memory folder into an agent's local memory folder.

Shared by the `sync_memory` MCP tool and the Stop hook. One-way, vault to
local. The local folder may hold memories the agent wrote itself, so a file
is overwritten or deleted only when the record beside it
(`.erudition-mirror.json`) says Erudition wrote exactly what it holds. The
index, MEMORY.md, has two authors: the vault's lines live in a marked block
and everything around it is the agent's.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Literal

from erudition import logline
from erudition.dailynote import WORKDIR, _retrying, ensure_workdir, read_json, write_bytes_atomic
from erudition.git_utils import committed_lines, knows_content

RECORD = ".erudition-mirror.json"
INDEX = "MEMORY.md"
START, END = "<!-- erudition:start -->", "<!-- erudition:end -->"
_INDEX_TRIES = 3
_POINTER = re.compile(r"- \[[^\]]*\]\(")


def claude_project_slug(path: Path) -> str:
    """Claude Code's folder name for a project under ~/.claude/projects:
    the absolute path with every non-alphanumeric character turned into `-`
    (`D:\\GitHub\\Eru` → `D--GitHub-Eru`).
    """
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def destination(
    configured: Path | None, transcript_path: str | None, vault_path: Path
) -> Path:
    """Where the mirror goes, most specific first: the configured
    local_memory_dir; else the `memory` folder beside the session transcript
    Claude Code passes to hooks (exactly where it reads auto-memory from);
    else that same folder derived from the vault's path.
    """
    if configured is not None:
        return configured
    if transcript_path:
        return Path(transcript_path).parent / "memory"
    return Path.home() / ".claude" / "projects" / claude_project_slug(vault_path) / "memory"


@dataclass
class MirrorReport:
    """What one mirror run did. `notice` is the line a hook shows: only when
    it refused, or when the set of kept files changed since the last run."""

    ok: bool
    message: str
    kept: list[str] = field(default_factory=list)
    notice: str = ""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def mirror(memory_dir: Path, target: Path, memory_folder: str, vault: Path | None = None) -> MirrorReport:
    """Bring `target` up to date with the markdown files under `memory_dir`
    (`memory_folder` of `vault`, by default its parent folder).

    Refuses, changing nothing, when memory_dir itself is missing: a missing
    source folder means a broken clone or a wrong vault path, not an
    intentional cleanup. Does nothing when target is memory_dir.
    """
    if not memory_dir.is_dir():
        refusal = f"sync refused: {memory_dir} missing"
        return MirrorReport(False, refusal, notice=refusal)
    if target.resolve() == memory_dir.resolve():
        return MirrorReport(True, f"{target} is the vault's own {memory_folder}, nothing to sync.")
    vault = vault or memory_dir.parent
    target.mkdir(parents=True, exist_ok=True)
    lock = vault / WORKDIR / f"mirror-{digest(str(target.resolve()).encode())[:16]}.lock"
    try:
        with logline.file_lock(lock):
            return _Mirror(vault, memory_dir, target, memory_folder).run()
    except TimeoutError:
        busy = f"memory sync skipped: another session is syncing {target}"
        return MirrorReport(False, busy, notice=busy)


class _Mirror:
    """One run, under the target's lock."""

    def __init__(self, vault: Path, source: Path, target: Path, memory_folder: str):
        self.vault, self.source, self.target, self.memory_folder = vault, source, target, memory_folder
        record = read_json(target / RECORD)
        files = record.get("files")
        usable = record.get("schema") == 1 and isinstance(files, dict)
        self.recorded: dict[str, str] = {
            rel: value for rel, value in files.items() if _is_inside(rel)} if usable and files else {}
        block, kept = record.get("index_block"), record.get("kept")
        self.last_block: str | None = block if usable and isinstance(block, str) else None
        self.was_kept = kept if usable and isinstance(kept, list) else []
        self.unfinished = _Unfinished.read(record.get("writing") if usable else None)
        self.adopting = ((target / RECORD).exists() and not usable) or self.unfinished.adopting
        self.first_run = not (target / RECORD).exists() or self.adopting or self.unfinished.first_run
        self.planned = _Unfinished(self.first_run, adopting=self.adopting)
        self.announced = False
        self.files: dict[str, str] = {}
        self.kept: list[str] = []
        self.deleted = 0

    def run(self) -> MirrorReport:
        sources = {p.relative_to(self.source).as_posix(): p.read_bytes() for p in sorted(self.source.rglob("*.md"))}
        index = sources.pop(INDEX, None)
        self.planned.files = {rel: [digest(data)] for rel, data in sources.items()}
        lines = _index_lines(index)
        self.planned.blocks = [] if lines is None or lines is False else ["\n".join(lines)]
        for rel, data in sources.items():
            self._copy(rel, data)
        self._delete_orphans(set(sources))
        block = self._merge_index(index)
        self._save(block)
        return self._report(len(sources) + (index is not None))

    def _copy(self, rel: str, data: bytes) -> None:
        dest = self.target / rel
        if self._blocked(dest):
            self.kept.append(rel)
            return
        have = dest.read_bytes() if dest.exists() else None
        if have is not None and have != data and not self._ours(rel, have):
            self.kept.append(rel)
            return
        if have != data and not self._replace(dest, data, have):
            self.kept.append(rel)
            return
        self.files[rel] = digest(data)

    def _replace(self, dest: Path, data: bytes, have: bytes | None) -> bool:
        """`_replace_if_it_holds`, once the record names what this run may
        write: a crash between the copies and the final record leaves
        copies the next run still knows as Erudition's."""
        if not self.announced:
            self.announced = True
            self._write_record({"schema": 1, "files": self.recorded, "index_block": self.last_block, "kept": self.was_kept,
                                "writing": self.unfinished.merged(self.planned).as_json()})
        return _replace_if_it_holds(self.vault, dest, data, have)

    def _delete_orphans(self, sources: set[str]) -> None:
        candidates = set(self.recorded)
        if self.first_run and not self.adopting:
            candidates |= {p.relative_to(self.target).as_posix() for p in self.target.rglob("*.md")}
        for rel in sorted(candidates - sources - {INDEX}):
            dest = self.target / rel
            if not self._blocked(dest) and dest.is_file() and self._ours(rel, dest.read_bytes()):
                dest.unlink()
                self.deleted += 1

    def _ours(self, rel: str, have: bytes) -> bool:
        """Whether Erudition wrote these bytes: the record says so, or, with
        no record yet or an unusable one, the vault's git history has them (a
        copy made by a version that kept no record)."""
        if digest(have) in self.unfinished.files.get(rel, []):
            return True
        if self.first_run:
            return knows_content(self.vault, f"{self.memory_folder}/{rel}", self.target / rel)
        return self.recorded.get(rel) == digest(have)

    def _blocked(self, dest: Path) -> bool:
        """A link at or above `dest` inside the target, or a folder where
        the file should be."""
        inside = [dest, *(p for p in dest.parents if p != self.target and p.is_relative_to(self.target))]
        return any(p.is_symlink() for p in inside) or dest.is_dir()

    def _merge_index(self, source: bytes | None) -> str | None:
        """Put the vault's index into the target's MEMORY.md as its marked
        block. Returns the block's text for the record, None without one.
        The agent takes no lock, so a file that changed meanwhile starts the
        merge over; one that keeps changing is left to the next run."""
        dest = self.target / INDEX
        lines = _index_lines(source)
        if self._blocked(dest) or lines is False:
            self.kept.append(INDEX)
            return self.last_block
        for _ in range(_INDEX_TRIES):
            raw = dest.read_bytes() if dest.exists() else None
            start_over = raw is not None and self.first_run and (raw == source or self._ours(INDEX, raw))
            have = _utf8(None if start_over else raw)
            merged = None if have is False else self._merged(have or "", lines)
            if merged is None:
                self.kept.append(INDEX)
                return self.last_block
            if self._put_index(dest, merged.encode(), raw):
                return None if lines is None else "\n".join(lines)
        self.kept.append(INDEX)
        return self.last_block

    def _put_index(self, dest: Path, merged: bytes, raw: bytes | None) -> bool:
        """Whether `dest`, which held `raw`, now holds `merged`; an empty
        index is no file."""
        if merged:
            return merged == raw or self._replace(dest, merged, raw)
        if raw is None:
            return True
        if dest.read_bytes() != raw:
            return False
        dest.unlink()
        return True

    def _merged(self, text: str, lines: list[str] | None) -> str | None:
        """`text` with its block replaced by `lines` (removed for None), or
        None when its markers don't form one block."""
        if (text.count(START), text.count(END)) not in ((0, 0), (1, 1)) or text.find(END) < text.find(START):
            return None
        newline = "\r\n" if "\r\n" in text else "\n"
        before, after, added = text, "", []
        if START in text:
            before, rest = text.split(START)
            inside, after = rest.split(END)
            after = after.removeprefix(newline)
            known = set(lines or []) | self._earlier_lines()
            added = [line for line in inside.splitlines() if line.strip() and line not in known]
        if self.last_block is None:
            before, after = (self._without_old_pointers(part, lines) for part in (before, after))
        moved = "".join(line + newline for line in added)
        if lines is None:
            return before + moved + after
        if before and START not in text:
            before += "" if before.endswith("\n") else newline
            before += newline
        return before + newline.join([START, *lines, END]) + newline + moved + after

    def _earlier_lines(self) -> set[str]:
        """Lines the vault's index held before: the block as last written,
        else (no record of it) every line in its git history; and every
        block a run that never finished was writing."""
        unfinished = {line for block in self.unfinished.blocks for line in block.split("\n")}
        if self.last_block is not None:
            return set(self.last_block.split("\n")) | unfinished
        return committed_lines(self.vault, f"{self.memory_folder}/{INDEX}") | unfinished

    def _without_old_pointers(self, text: str, lines: list[str] | None) -> str:
        """`text` without the pointer lines older versions copied into it."""
        if not _POINTER.search(text):
            return text
        old = set(lines or []) | self._earlier_lines()
        return "".join(line for line in text.splitlines(keepends=True)
                       if not (_POINTER.match(line) and line.rstrip("\r\n") in old))

    def _save(self, block: str | None) -> None:
        self._write_record({"schema": 1, "files": self.files, "index_block": block, "kept": self.kept})

    def _write_record(self, record: dict) -> None:
        data = (json.dumps(record, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode()
        path = self.target / RECORD
        if not path.exists() or path.read_bytes() != data:
            write_bytes_atomic(self.vault, path, data)

    def _report(self, count: int) -> MirrorReport:
        message = (f"Synced {count} memory file(s) from {self.memory_folder} to {self.target}." if count
                   else f"No memory files found in {self.memory_folder}, nothing to sync.")
        if self.deleted:
            message += f" Deleted {self.deleted} whose memory is gone from the vault."
        kept = ""
        if self.kept:
            kept = (f"memory sync left {', '.join(self.kept)} in {self.target} alone: not what Erudition wrote. "
                    "Delete a file there to get the vault's copy.")
            message += f"\n{kept}"
        return MirrorReport(True, message, self.kept, kept if self.kept != self.was_kept else "")


def _replace_if_it_holds(vault: Path, target: Path, data: bytes, expected: bytes | None) -> bool:
    """Replace `target` with `data` in one rename if it holds `expected`
    (None: if nothing is there) at that moment. The check is part of what is
    retried, so waiting for a file in use never overwrites what its writer
    left there."""
    target.parent.mkdir(parents=True, exist_ok=True)
    workdir = ensure_workdir(vault / WORKDIR)
    same_volume = os.stat(workdir).st_dev == os.stat(target.parent).st_dev
    temp = (workdir if same_volume else target.parent) / f".mirror-{os.getpid()}-{threading.get_ident()}.erudition.tmp"

    def replace() -> bool:
        there = os.path.lexists(target)
        if there != (expected is not None) or there and (target.is_symlink() or target.read_bytes() != expected):
            return False
        os.replace(temp, target)
        return True

    try:
        with temp.open("wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        return _retrying(replace, temp)
    finally:
        temp.unlink(missing_ok=True)


@dataclass
class _Unfinished:
    """What a run was writing when the record last changed: the digests each
    file may hold and the index blocks, kept until a run finishes. A run that
    started as a first run stays one until a run finishes, and one that
    adopted copies after an unusable record stays one that deletes nothing."""

    first_run: bool
    files: dict[str, list[str]] = field(default_factory=dict)
    blocks: list[str] = field(default_factory=list)
    adopting: bool = False

    @classmethod
    def read(cls, writing: object) -> _Unfinished:
        if not isinstance(writing, dict):
            return cls(False)
        files, blocks = writing.get("files"), writing.get("index_blocks")
        return cls(
            writing.get("first_run") is True,
            {rel: [d for d in digests if isinstance(d, str)] for rel, digests in files.items()
             if _is_inside(rel) and isinstance(digests, list)} if isinstance(files, dict) else {},
            [block for block in blocks if isinstance(block, str)] if isinstance(blocks, list) else [],
            writing.get("adopting") is True)

    def merged(self, other: _Unfinished) -> _Unfinished:
        files = {rel: sorted({*self.files.get(rel, []), *other.files.get(rel, [])}) for rel in {*self.files, *other.files}}
        return _Unfinished(self.first_run or other.first_run, files, list(dict.fromkeys([*self.blocks, *other.blocks])),
                           self.adopting or other.adopting)

    def as_json(self) -> dict:
        return {"first_run": self.first_run, "files": self.files, "index_blocks": self.blocks, "adopting": self.adopting}


def _index_lines(source: bytes | None) -> list[str] | None | Literal[False]:
    """The vault's index as lines; None without one, False when it isn't UTF-8."""
    text = _utf8(source)
    return text if text is None or text is False else text.replace("\r\n", "\n").rstrip("\n").split("\n")


def _utf8(data: bytes | None) -> str | None | Literal[False]:
    """`data` as text; None for None, False for bytes that aren't UTF-8."""
    try:
        return None if data is None else data.decode("utf-8")
    except UnicodeDecodeError:
        return False


def _is_inside(rel: object) -> bool:
    """A record key that names a file below the target: the record is a plain
    file anyone can edit, and its entries may be deleted."""
    return (isinstance(rel, str) and bool(rel) and not PurePosixPath(rel).is_absolute() and not Path(rel).is_absolute()
            and not Path(rel).drive and ".." not in re.split(r"[/\\]", rel))
