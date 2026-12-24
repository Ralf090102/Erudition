"""The subagents of a session: each one's own window and what it read (v21 D13).

Claude Code keeps a subagent's records beside the session's transcript, in
`<session>/subagents/agent-<id>.jsonl`, and in `agent-<id>.meta.json` which
call started it (`toolUseId`, `description`, `agentType`, `model`; counted
2026-12-24 over 435 of them). What a subagent read never came into the
session's own context.

Only files that lie in the account's own config folder are opened. A
subagent's paths, its description and its type are the session's text: show
them only through an account's view.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from stat import S_IFREG
from typing import NamedTuple

from erudition import access, sessions, shellfiles
from erudition.vaultscan import Disk, Stamp, isnt_there

MOST = 200
KEPT = 2_000
_NAME, _ENDING, _META = "agent-", ".jsonl", ".meta.json"


class Way(NamedTuple):
    """One way a shell command read a file: as it named it, and, when it
    surely lies where its path says, as that (`shellfiles.Reading.placed`)."""

    named: shellfiles.Read
    placed: shellfiles.Read | None


@dataclass(frozen=True)
class Subagent:
    """`call` is the session's call it belongs to, "" when no file names one:
    of one that another subagent started, `is_nested`, it is that one's.
    `tokens` is the most its context held, 0 before its first answer. `reads`
    is as `sessions.Record`'s, and `by_shell` has the ways to each of those
    files that only shell commands named. `folders` are those it was in.
    `loaded` are the files of `reads` that it opened never itself: Claude
    Code put them into its context."""

    call: str
    is_nested: bool
    description: str
    type: str
    model: str
    tokens: int
    began: str
    wrote: str
    compactions: int
    reads: dict[str, int]
    by_shell: dict[str, tuple[Way, ...]]
    folders: tuple[str, ...]
    loaded: frozenset[str] = frozenset()


class Found(NamedTuple):
    """A session's subagents, and whether the file of one couldn't be opened
    just now: it is left out, or as it was."""

    subagents: list[Subagent]
    one_is_unread: bool


class _Files(NamedTuple):
    """The stamps of a subagent's two files."""

    transcript: Stamp
    meta: Stamp | None


@dataclass(frozen=True)
class _Read:
    """What a subagent's files held: `subagent` with the call its meta file
    names, None for a transcript without a record, and the `calls` with which
    it started others."""

    files: _Files
    subagent: Subagent | None
    calls: frozenset[str]


_kept: dict[Path, _Read] = {}
_keeping = threading.Lock()


def of(transcript: Path, config_dir: Path) -> list[Subagent]:
    """The subagents of the session `transcript` of the account with this
    config folder, the `MOST` written last, the newest first. A file is read
    again only once it changed."""
    return look(transcript, config_dir).subagents


def look(transcript: Path, config_dir: Path) -> Found:
    folder, read, one_is_unread = folder_of(transcript), [], False
    for name, files in _newest(folder, config_dir):
        path = folder / name
        kept = _kept.get(path)
        if kept is None or kept.files != files:
            try:
                kept = _read(path, files)
            except OSError as exc:
                if isnt_there(exc):
                    continue
                one_is_unread = True
        if kept is not None:
            _keep(path, kept)
            read.append(kept)
    return Found(_each_at_its_call(read), one_is_unread)


def grown(transcript: Path, config_dir: Path) -> tuple[int, int]:
    """How many subagents the session has, as `of`, and how many bytes their
    files hold: another number once one came or wrote on. It opens none."""
    found = [files for _, files in _newest(folder_of(transcript), config_dir)]
    return len(found), sum(stamp.size for files in found for stamp in files if stamp)


def folder_of(transcript: Path) -> Path:
    return transcript.with_suffix("") / "subagents"


def _keep(path: Path, read: _Read) -> None:
    with _keeping:
        _kept.pop(path, None)
        _kept[path] = read
        while len(_kept) > KEPT:
            del _kept[next(iter(_kept))]


def _newest(folder: Path, config_dir: Path) -> list[tuple[str, _Files]]:
    if not access.inside(folder, config_dir):
        return []
    there = {name: stamp for name, stamp in Disk().at("folder", str(folder)).entries if stamp and _is_open(stamp, config_dir)}
    found = [(name, _Files(stamp, there.get(name.removesuffix(_ENDING) + _META))) for name, stamp in there.items()
             if name.startswith(_NAME) and name.endswith(_ENDING)]
    return sorted(found, key=lambda one: (-one[1].transcript.mtime, one[0]))[:MOST]


def _is_open(stamp: Stamp, config_dir: Path) -> bool:
    """Whether it is a file, or can't be asked just now, and no link that
    leads out of the account's folder."""
    return stamp.kind in (0, S_IFREG) and (not stamp.place or access.inside(Path(stamp.place), config_dir))


def _read(path: Path, files: _Files) -> _Read:
    meta = _said(path.with_name(path.name.removesuffix(_ENDING) + _META)) if files.meta else {}
    record = sessions.subagents_record(path)
    if not record.started:
        return _Read(files, None, frozenset())
    text = {key: value if isinstance(value := meta.get(key), str) else "" for key in ("toolUseId", "description", "agentType", "model")}
    return _Read(files, Subagent(
        text["toolUseId"], False, text["description"], text["agentType"], record.model or text["model"], record.most, record.started,
        record.updated, record.compactions, record.reads, _by_shell(record), tuple(record.cwds),
        frozenset(path for path, times in record.loaded.items() if record.reads[path] == times)), frozenset(record.subagents))


def _said(meta: Path) -> dict[str, object]:
    """Nothing for one that is gone or holds something else. Raises OSError
    for one that can't be opened just now."""
    try:
        data = json.loads(meta.read_bytes())
    except (OSError, ValueError, RecursionError) as exc:
        if isinstance(exc, OSError) and not isnt_there(exc):
            raise
        return {}
    return data if isinstance(data, dict) else {}


def _by_shell(record: sessions.Record) -> dict[str, tuple[Way, ...]]:
    ways: dict[str, dict[Way, None]] = {}
    for event in record.events:
        shell: sessions.ShellCall | None = event.get("shell")
        if shell is None or shell.failed:
            continue
        for one in shell.opened:
            if one.path in record.reads and one.path not in record.named:
                ways.setdefault(one.path, {})[Way(one, shell.placed.get(one.path))] = None
    return {path: tuple(found) for path, found in ways.items()}


def _each_at_its_call(read: Iterable[_Read]) -> list[Subagent]:
    """One that another subagent started stands under that one's call. What
    the files say can be wrong: subagents that start each other have none."""
    found = [(one.subagent, one.calls) for one in read if one.subagent]
    started_by = {call: subagent for subagent, calls in found for call in calls}

    def placed(subagent: Subagent) -> Subagent:
        call, met = subagent.call, set[str]()
        while call in started_by and call not in met:
            met.add(call)
            call = started_by[call].call
        return replace(subagent, call="" if call in met else call, is_nested=bool(met)) if met else subagent

    return [placed(subagent) for subagent, _ in found]
