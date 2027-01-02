"""Write a line typed on the page as one new note in the viewer's inbox.

A capture is `<date time> <first words>.md`, frontmatter and the line itself.
It goes to the account's own inbox and nowhere else, never over a note that
is there, and once for each id however often the page sends it: the id is
recorded with its path and the second of its capture before the note is written
and marked after, so a crash between the two leaves the next request what it
needs to finish, also when somebody edited the note since.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import posixpath
import re
import sqlite3
import unicodedata
from pathlib import Path
from typing import Any, NamedTuple

from erudition import access, dailynote, logline, notewrite
from erudition.access import AccountView
from erudition.config import EruditionConfig
from erudition.git_utils import commit_write

INBOX = "00-Inbox"
MAX_CHARS = 500
NAME_CHARS = 60
NAME_BYTES = 200
KEPT_IDS = 200
UNNAMED = "Capture"

_CONTROLS_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+")
_UNSAFE_RE = re.compile(r'[\\/:*?"<>|#^\[\]]')
_DEVICES = {"con", "prn", "aux", "nul", *(f"{port}{n}" for port in ("com", "lpt") for n in range(1, 10))}


class BadText(ValueError):
    """The text can't be a capture; the message says why."""


class NoInbox(Exception):
    """The viewer has no inbox it may write this note to: the folder, its
    zone, and the rule that refused it."""

    def __init__(self, path: str, zone: str | None, rule: str) -> None:
        super().__init__(rule)
        self.path, self.zone, self.rule = path, zone, rule


def has_inbox(vault: Path, view: AccountView | None) -> bool:
    """May the viewer add to an inbox, whether or not its folder is there yet?"""
    try:
        _inbox(vault, view, f"{UNNAMED}.md")
    except NoInbox:
        return False
    return True


def add(config: EruditionConfig, id: str, text: str, view: AccountView | None, now: dt.datetime) -> dict[str, Any]:
    """Write `text` as a note at `now`, a local time with its zone, unless
    `id` wrote one before: then `state` is `kept` and the path is that one's,
    also when the note was moved or deleted since."""
    vault, line = config.vault_path, _one_line(text)
    name = f"{now:%Y-%m-%d %H%M} {_words(line)}"
    folder = _inbox(vault, view, f"{name}.md")
    with logline.vault_lock(vault):
        ids = _Ids(vault, view.account if view else access.PERSONAL)
        known = ids.kept.get(id)
        if known and known.written:
            return {"state": "kept", "path": known.path, "warnings": []}
        if known and posixpath.dirname(known.path) == folder and _free_or_holds(vault / known.path, line, known.captured):
            rel = known.path
        else:
            rel = _free(vault, folder, name, ids.promised())
        if not (vault / rel).exists():
            captured = now.isoformat(timespec="seconds")
            ids.keep(id, _Kept(rel, False, captured))
            note = f"---\ntype: capture\ncaptured: {captured}\n---\n\n{line}\n"
            dailynote.write_atomic(vault, vault / rel, notewrite.provenance(vault, "", note, view, rel), newline="")
        ids.keep(id, _Kept(rel, True))
    return {"state": "done", "path": rel, "warnings": _recorded(config, rel)}


def _free_or_holds(path: Path, line: str, captured: str) -> bool:
    """Is there no note at `path`, or the one this capture wrote, whatever was
    made of its text since? A note of that name can arrive from another machine
    after a crash, and one that is held may be either: raises `Held`."""
    try:
        text = dailynote.read_text(path)
    except FileNotFoundError:
        return True
    except PermissionError as exc:
        raise dailynote.Held(exc.errno, "it can't be read; another program may be using it", str(path)) from exc
    except (OSError, ValueError):
        return False
    head = text.partition("\n---")[0].split("\n") if text.startswith("---\n") else []
    return text.endswith(f"---\n\n{line}\n") or bool(captured) and {"type: capture", f"captured: {captured}"} <= {*head}


class _Kept(NamedTuple):
    path: str
    written: bool
    captured: str = ""
    """What its note says of that, for one that isn't known to be written. Releases before 0.31 kept none."""


class _Ids:
    """The newest ids of one account's captures, oldest first, in
    `.erudition/captures/<account>.json`. Used under the vault lock. What
    can't be understood in it counts as never kept."""

    def __init__(self, vault: Path, account: str) -> None:
        self.vault, self.path = vault, vault / dailynote.WORKDIR / "captures" / f"{account}.json"
        held = dailynote.json_to_change(self.path).get("ids")
        self.kept = {id: _Kept(entry["path"], entry["written"], str(entry.get("captured", "")))
                     for id, entry in (held.items() if isinstance(held, dict) else ())
                     if isinstance(entry, dict) and isinstance(entry.get("path"), str)
                     and isinstance(entry.get("written"), bool)}

    def promised(self) -> list[str]:
        """The paths recorded for a note that isn't written yet."""
        return [entry.path for entry in self.kept.values() if not entry.written]

    def keep(self, id: str, entry: _Kept) -> None:
        self.kept.pop(id, None)
        self.kept = dict([*self.kept.items(), (id, entry)][-KEPT_IDS:])
        text = json.dumps({"ids": {id: entry._asdict() for id, entry in self.kept.items()}}) + "\n"
        dailynote.write_atomic(self.vault, self.path, text)


def _inbox(vault: Path, view: AccountView | None, file: str) -> str:
    """The folder of the viewer's own inbox, once it may write `file` there.
    An inbox in a zone the account shares is never used: a capture is read by
    whoever wrote it."""
    folder = INBOX if view is None else _own_inbox(view)
    if view is not None and not (decision := view.decision(f"{folder}/{file}", "write")).allowed:
        raise NoInbox(folder, decision.zone, decision.rule)
    try:
        resolved = (vault / folder).resolve().relative_to(vault.resolve()).as_posix()
    except (OSError, RuntimeError, ValueError):
        raise NoInbox(folder, None, "inbox leads outside the vault") from None
    if view is not None and (zone := access.zone_of(view.table, resolved)) != f"professional/{view.account}":
        raise NoInbox(folder, zone, "inbox leads to another zone")
    return folder


def _own_inbox(view: AccountView) -> str:
    own = view.table.zones.get(f"professional/{view.account}")
    entries = [entry for entry in (own.notes if own else ())
               if entry.startswith(f"{INBOX}/") and not entry.endswith(".md")]
    if len(entries) != 1:
        raise NoInbox(INBOX, own.id if own else None, f"{len(entries)} inbox entries in the account's own zone")
    return entries[0]


def _one_line(text: str) -> str:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise BadText("The text is unreadable.") from None
    line = _CONTROLS_RE.sub(" ", text).strip()
    if not line:
        raise BadText("A capture needs a text.")
    if len(line) > MAX_CHARS:
        raise BadText(f"A capture is at most {MAX_CHARS} characters.")
    return line


def _words(line: str) -> str:
    """The first words of `line` as a file name every system can write."""
    clean = " ".join(_UNSAFE_RE.sub("", unicodedata.normalize("NFC", line)).split()).lstrip(". ")
    cut = clean[:NAME_CHARS]
    if clean[NAME_CHARS:NAME_CHARS + 1].strip() and " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    # platform: a file name holds 255 bytes on Linux, so 60 characters of four bytes each are too many.
    name = cut.encode("utf-8")[:NAME_BYTES].decode("utf-8", errors="ignore").rstrip(". ")
    return name if name and name.lower() not in _DEVICES else UNNAMED


def _free(vault: Path, folder: str, name: str, promised: list[str]) -> str:
    """The path of `name` in `folder`, numbered from 2 while it is taken by a
    file there or `promised` to another capture."""
    taken = {access.folded(posixpath.basename(path)) for path in promised}
    try:
        taken.update(access.folded(entry) for entry in os.listdir(vault / folder))
    except FileNotFoundError:
        pass
    number, file = 1, f"{name}.md"
    while access.folded(file) in taken or (vault / folder / file).exists():
        number += 1
        file = f"{name} {number}.md"
    return f"{folder}/{file}"


def _recorded(config: EruditionConfig, rel: str) -> list[str]:
    """Index and (with auto_commit) commit the note just written; what
    failed, as warnings: the note itself is there."""
    try:
        index = notewrite.index_written(config.vault_path, rel)
    except (OSError, sqlite3.Error) as exc:
        index = f"search index update skipped: {exc}"
    commit = commit_write(config.vault_path, rel, "capture") if config.auto_commit else None
    return [warning for warning in (index, commit) if warning]
