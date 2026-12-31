"""What one agent session did with the vault, and how full its context is.

Each agent program is one `Provider` in `PROVIDERS`; everything that names a
field, folder or command of Claude Code is in the `Claude…` classes at the
end. The rest works on a provider's `Record`.

A `Record`'s events hold paths as the session gave them: vault-relative from
Erudition's own tools, absolute from the program's file tools. `story` turns
them into vault-relative paths and leaves out what an account's view may not
read, files outside the vault among them. Show a record's events only through
it.
"""

from __future__ import annotations

import base64
import binascii
import collections
import datetime as dt
import functools
import hashlib
import html
import itertools
import json
import math
import ntpath
import os
import re
import subprocess
import threading
import time
import unicodedata
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path
from typing import Any, NamedTuple, Protocol
from urllib.parse import unquote

from erudition import access, commands, inputs, programs, shellfiles, summarise
from erudition.access import AccountView
from erudition.commands import SHELL_WRAPPERS, WRAPPER_VALUE_FLAGS
from erudition.dailynote import Held as FileHeld
from erudition.dailynote import _retrying, json_to_change, read_json
from erudition.manifest import folded, same_path_key
from erudition.state import _parse as _timestamp
from erudition.transcript import (
    _RELAYED, UNDER_A_NOTICE, _inside, _prompt_text, _pure, _result_text, find_transcripts, is_no_request, is_notice,
    is_relayed, message_of, unwrapped,
)

GROWTH_POINTS = 120
PART_LIMIT = 2000
TITLE_LIMIT = 80
FRESH_SHARE = 0.02
RETRY_SECONDS = 60.0
CHARS_A_TOKEN = 4
MOST_TOKENS = 10**9
SOURCES = ("exact", "reported", "estimate")
ITEM_NAME_LIMIT = 60
IMAGE_EDGE = 1568
IMAGE_PIXELS_A_TOKEN = 750
IMAGE_TOKENS = 1600
NEVER_USED_FROM = 10
UNSEEN = "Not in the transcript"
RELAYED = "Message from another thread"
NOTICE = "Message from T3 Code"
NAMES_AN_ITEM = 2_000
NAMES_KEPT = 20_000
NAME_LIMIT = 400
PROMPT_HOOK = "UserPromptSubmit"
CWDS_KEPT = 50
UNNAMED_KEPT = 200
LINKS_FOLLOWED = 40

Event = dict[str, Any]
Step = dict[str, Any]
Turn = dict[str, Any]


class Ran(NamedTuple):
    """A shell command or a search as its tool was given it, in the folder
    `cwd`."""

    tool: str
    given: dict[str, Any]
    cwd: str


@dataclass(frozen=True)
class AutoCompaction:
    """The moment a context compacted by itself, full at `tokens`."""

    at: str
    model: str
    tokens: int


@dataclass(frozen=True)
class ShellCall:
    """A shell command, the files it names for a program to read, `opened`
    (`shellfiles.opened_by`), and what is known of it once it returned: whether
    it `failed` (None before, and for one in the background), whether it
    `went_on` in the background, and its `result`.

    Only a thread's Story and what filled its context ask the rest, while a
    page of many threads reads the transcript of each. So it is worked out
    when asked, once."""

    command: str
    cwd: str
    is_bash: bool
    opened: list[shellfiles.Read]
    failed: bool | None = None
    went_on: bool = False
    result: str = ""

    def returned(self, result: str, failed: bool | None, went_on: bool) -> ShellCall:
        """The call with its result, of which only the start is kept when no
        question needs the rest."""
        is_needed = self.opened or self._names_a_note or "checkout" in self.command
        return replace(self, failed=failed, went_on=went_on, result=result if is_needed else result[:commands.LINE_LIMIT])

    @property
    def _names_a_note(self) -> bool:
        return ".md" in self.command.casefold()

    @cached_property
    def named(self) -> str:
        return commands.named(self.command)

    @cached_property
    def is_routine(self) -> bool:
        """Whether nobody misses it in the Story: one that failed is routine
        only when its exit code 1 is an answer."""
        # platform: Claude Code starts the result of a command that failed with its exit code, and that of a refused one without (2.1.353).
        return (self.is_bash and commands.is_routine(self.command) and not commands.threw_files_away(self.command, self.result)
                and (not self.failed or re.match(r"Exit code 1\b", self.result) is not None and commands.answers_by_failing(self.command)))

    @cached_property
    def _reading(self) -> shellfiles.Reading:
        return shellfiles.reading(self.command, self.cwd, not self.is_bash)

    @cached_property
    def _surely_read(self) -> list[shellfiles.Read]:
        """None when it failed, didn't return, or goes on in the background."""
        if self.failed is not False or self.went_on or self.result.startswith("<tool_use_error>"):
            return []
        return self._reading.told(self.result)

    @cached_property
    def notes_read(self) -> list[shellfiles.Read]:
        """The `.md` files it surely read."""
        return [one for one in self._surely_read if _is_md(one.path or one.given)] if self._names_a_note else []

    @cached_property
    def brought(self) -> dict[str, shellfiles.Read]:
        """The files whose text it surely brought in, by their paths, and none
        that it only searched. Whether one is the file its path says can be
        the disk's to answer (`shellfiles.Read`)."""
        return {one.path: one for one in (self._surely_read if self.opened else ()) if one.path and not one.searched}

    @cached_property
    def placed(self) -> dict[str, shellfiles.Read]:
        """The files that surely lie where their paths say (`shellfiles.Reading`)."""
        return self._reading.placed(self.result) if self.opened else {}


class Came(NamedTuple):
    """One time a file came into the context: how many characters it
    brought, and the shell command that read it, None for a read tool."""

    chars: int
    shell: ShellCall | None = None


@dataclass(frozen=True)
class Held:
    """A file or note that was in the context when a compaction summed that
    up, by its path as given, with its `folder` and `name` as names are
    compared. It `stays` when it is in the context afterwards too: the
    message with it was kept, or the program loads it by itself; one that
    only the program loaded came no time. The rest is what the summary says of
    it (`_Summary`): whether it is `named`, with the folder before it, and
    with none."""

    path: str
    came: tuple[Came, ...] = ()
    stays: bool = False
    folder: str = ""
    name: str = ""
    named: bool = False
    named_in_folder: bool = False
    named_alone: bool = False


class SubagentCall(NamedTuple):
    """A call that started a subagent: its tool, the words it gave, and `at`,
    when it was made or a message last resumed the subagent. It `is_open`
    until the subagent's end is known: its result, or, for one in the background
    or one that a message resumed, the report whose `task-id` is its `agent`.
    `agent` is the subagent's id once a result said it. `turn` is the index of its turn in `Record.turns` as long
    as the context holds no result of it, then None. `is_compacted`: that
    result went with a compaction. A skill that ran as a subagent has here
    from when to when it `ran`: that one's own file names no call."""

    name: str
    says: str
    at: str
    turn: int | None
    agent: str = ""
    is_open: bool = True
    is_compacted: bool = False
    ran: tuple[str, str] | None = None


@dataclass
class Record:
    """One session so far. Times are the provider's ISO strings. `tokens` is
    0 before the first answer. `note_chars` is how many characters of each
    note entered the context since the last compaction, by path as given.

    `steps` are the answers since the latest compaction, each `{"at",
    "tokens", "turn", "items"}`: the context's exact size at that answer, the
    index of the latest turn, and what came in since the answer before, each
    item `{"name", "kind", "chars", "cause"}` and maybe a `target`
    (`scaled_steps`) and `files`, the paths of what a shell command read,
    with that command as `shell`. `waiting` are the items that came in since the
    last answer. A note, a file read with the Read tool and a shell command
    that read one file may have `named_by`: the item that named that file
    before the call, its `name` and `kind`, its `target`, `target_kind` and
    `event` if it has them, and `hint` when a hint of Erudition's own did
    (`_Names`); a guess at why it was read.
    A `cause` is `{"turn": <index>, "by"}`, with `by` one of `program`
    (Claude Code attached it), `hook` (with its `event`), `person`, `relay`,
    `notice`, `task` and `model` (its reply, or the result of a call it made,
    with the `skill` the answer followed).
    `turns` are those since the latest compaction, each `{"at", "kind",
    "text"}`. The first has the kind `start` or `compacted`, any other
    `prompt` (a person's), `relay` (a message T3 Code relayed), `notice` (one
    it wrote itself) or `task` (a background task's report), with the item's
    target as `text`.
    Three are of the whole session, whatever was compacted: `reads`, how
    many times each file came in, by its path as given (through the read
    tools, a shell command, a Grep of one file, or as instructions);
    `words`, those of the prompts, a person's and relayed ones, as
    `inputs.prompt_words` gives them; and `cwds`, the folders the
    records name, the first `CWDS_KEPT`. So are two that hold what no result
    spells out: `shown`, the files Claude Code attached or named by itself
    beside its instructions, and `ran`, the shell commands and searches.
    `named` are those of `reads` that a tool was given or the program
    loaded; any other only a shell command named, and may be a guess.
    `loaded` says how many of the times that a file came in it was the
    program's doing. `most` is the largest size the context ever had.
    `subagents` are the calls that started one, by their id.
    The event of a compaction whose summary has come has `held`, every file
    and note read since the one before or loaded by the program (`Held`).
    `step_start` is the size the latest compaction left (0 without one),
    `prompts` how many prompts by a person came since it, and
    `servers_used` and `skills_used` what the session ever used. `asking`
    holds the questions the session asked the person that have no answer
    yet, by the call's id."""

    session: str
    title: str = ""
    cwd: str = ""
    model: str = ""
    entrypoint: str = ""
    started: str = ""
    updated: str = ""
    tokens: int = 0
    window: int | None = None
    compactions: int = 0
    growth: list[tuple[str, int]] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    note_chars: dict[str, int] = field(default_factory=dict)
    auto_compaction: AutoCompaction | None = None
    steps: list[Step] = field(default_factory=list)
    step_start: int = 0
    prompts: int = 0
    servers_used: set[str] = field(default_factory=set)
    skills_used: set[str] = field(default_factory=set)
    asking: dict[str, str] = field(default_factory=dict)
    turns: list[Turn] = field(default_factory=list)
    waiting: list[dict[str, Any]] = field(default_factory=list)
    reads: dict[str, int] = field(default_factory=dict)
    words: set[str] = field(default_factory=set)
    cwds: list[str] = field(default_factory=list)
    shown: set[str] = field(default_factory=set)
    ran: list[Ran] = field(default_factory=list)
    named: set[str] = field(default_factory=set)
    loaded: dict[str, int] = field(default_factory=dict)
    most: int = 0
    subagents: dict[str, SubagentCall] = field(default_factory=dict)


@dataclass(frozen=True)
class Split:
    """What fills a context: `parts` are `{"name", "group", "tokens"}`, with
    `group` one of conversation, notes, setup, reserved, free, and optional
    `items`: what is in the part, each `{"name", "tokens", "source"}` with
    `source` one of `SOURCES` and optional `kind`, `key` (its spelling in
    the program's settings) and `items` of its own. Items may sum past their
    part's tokens."""

    tokens: int
    window: int
    parts: list[dict[str, Any]]

    def as_json(self) -> dict[str, Any]:
        return {"tokens": self.tokens, "window": self.window, "parts": self.parts}


class Reader(Protocol):
    def read(self) -> Record: ...


class Provider(Protocol):
    name: str

    def transcripts(self, config_dir: Path) -> list[Path]:
        """Every session file of the account, newest first."""
        ...

    def open(self, transcript: Path) -> Reader: ...

    def glance(self, transcript: Path) -> Record | None:
        """What a list of sessions shows, found without reading a long file
        whole: no events, growth or compactions. None for a session without
        a prompt by a person, and for the program's or Erudition's own runs."""
        ...

    def split(self, record: Record, config_dir: Path | None, timeout: float) -> Split | None:
        """What fills the session's context now, or None when the program
        doesn't say within `timeout` seconds. `config_dir` is None for the
        personal account. It names no vault notes: `split_for` does."""
        ...

    def steps(self, record: Record, split: Split | None = None) -> list[Step] | None:
        """Optional: the session's steps since its latest compaction, with
        `split` the session's split if one is known. A provider without it
        has none (`steps_for`)."""
        return None


def steps_for(provider: Provider, record: Record, split: Split | None = None) -> list[Step] | None:
    """The provider's steps of the session; None from one that gives none."""
    steps = getattr(provider, "steps", None)
    return steps(record, split) if callable(steps) else None


def scaled_steps(record: Record, split: Split | None = None) -> list[Step]:
    """The record's steps, each `{"at", "tokens", "growth", "unscaled",
    "items"}`. `tokens` and `growth` are exact; each item `{"name", "kind",
    "tokens", "source": "estimate"}` is its characters / `CHARS_A_TOKEN`,
    scaled so a step's items sum to its growth. An item's `name` is a fixed
    label (a tool's name, a kind's label) that never carries content; what
    may is its optional `target`, with `target_kind` `path` (a file or note
    as the session gave it) or `text`. Targets need an account's view
    before they are shown. The first step grows from
    the split's setup (its tokens less the conversation and notes), or,
    without a split, from what the compaction left, and is then unscaled. A
    step that didn't grow keeps its estimates and is unscaled too."""
    setup = _setup_total(split)
    previous = record.step_start if setup is None else setup
    told = []
    for n, raw in enumerate(record.steps):
        growth = raw["tokens"] - previous
        previous = raw["tokens"]
        found = [_without(item, "chars") for item in raw["items"]]
        guesses = [item["chars"] / CHARS_A_TOKEN for item in raw["items"]]
        scaled = growth > 0 and (n > 0 or setup is not None)
        if scaled and not found:
            found, guesses = [{"name": UNSEEN, "kind": "other"}], [1.0]
        sizes = _shares(growth, guesses) if scaled else [round(guess) for guess in guesses]
        items = [_estimated(item, size) for item, size in zip(found, sizes, strict=True)]
        told.append({"at": raw["at"], "tokens": raw["tokens"], "growth": growth, "unscaled": not scaled, "items": items})
    return told


def _estimated(item: dict[str, Any], tokens: int) -> dict[str, Any]:
    return {"name": item["name"], "kind": item["kind"], "tokens": tokens, "source": "estimate",
            **{key: item[key] for key in ("target", "target_kind", "tool") if key in item}}


def loads(provider: Provider, record: Record, split: Split | None = None) -> list[Turn] | None:
    """How the context came to hold what it holds: the record's turns, each
    with its `items` in the order they came in. An item is that of
    `scaled_steps` with its `cause`, `named_by`, `files` and `shell`
    (`Record`), and a subagent's result with the id of its `call`; one named
    `UNSEEN` has none of them and is in the latest turn before its step. What came in since the last answer is unscaled. None from a
    provider without steps. Items name paths and text: show them only
    through an account's view."""
    steps = steps_for(provider, record, split)
    if steps is None:
        return None
    turns: list[Turn] = [{**turn, "items": []} for turn in record.turns]
    for raw, step in zip(record.steps, steps, strict=False):
        if raw["items"]:
            for item, shown in zip(raw["items"], step["items"], strict=True):
                turns[item["cause"]["turn"]]["items"].append(_caused(item, shown))
        else:
            turns[raw["turn"]]["items"] += step["items"]
    for item in record.waiting:
        turns[item["cause"]["turn"]]["items"].append(_caused(item, _estimated(item, round(item["chars"] / CHARS_A_TOKEN))))
    return turns


def _caused(item: dict[str, Any], shown: dict[str, Any]) -> dict[str, Any]:
    return {**shown, **{key: item[key] for key in ("cause", "named_by", "files", "shell", "call") if key in item}}


def _setup_total(split: Split | None) -> int | None:
    if split is None:
        return None
    talk = sum(part["tokens"] for part in split.parts if part["group"] in ("conversation", "notes"))
    return max(split.tokens - talk, 0)


def _shares(total: int, weights: list[float]) -> list[int]:
    """`total` in whole parts in proportion to `weights`, summing to it: the
    largest remainders round up, the earlier first on a tie."""
    whole = sum(weights)
    exact = [total * weight / whole for weight in weights]
    sizes = [int(share) for share in exact]
    by_remainder = sorted(range(len(exact)), key=lambda i: (sizes[i] - exact[i], i))
    for i in by_remainder[: total - sum(sizes)]:
        sizes[i] += 1
    return sizes


def message_items(record: Record, split: Split | None = None, vault: Path | None = None) -> dict[str, Any]:
    """What came into the conversation since the latest compaction, summed
    over the scaled steps by kind, name (a server tool's whole `tool` name)
    and target: `items`, each an item
    of `scaled_steps` with `times` (how many steps it came in), largest
    first; `repeats`, the file and note items that came more than once;
    `unplaced`, the estimated tokens of the unscaled steps; `notes`, the
    vault notes and, with `vault`, the files read in it, left out of
    `items`: they are the split's notes (`split_for`). With `vault`, a path
    target inside it is its vault path with `/`. `items`, `repeats` and
    `notes` name paths and text: show them only through an account's view."""
    return _totals(scaled_steps(record, split), _Vault(vault) if vault else None)


def _totals(steps: list[Step], place: _Vault | None) -> dict[str, Any]:
    rows: dict[tuple[str, str, str], dict[str, Any]] = {}
    unplaced = 0
    for found in steps:
        if found["unscaled"]:
            unplaced += sum(item["tokens"] for item in found["items"])
            continue
        for item in found["items"]:
            item = _placed(item, place)
            row = rows.setdefault((item["kind"], item.get("tool", item["name"]), item.get("target", "")), {**item, "tokens": 0, "times": 0})
            row["tokens"] += item["tokens"]
            row["times"] += 1
    ordered = sorted(rows.values(), key=lambda row: (-row["tokens"], row["kind"], row["name"], row.get("target", "")))
    return {
        "items": [row for row in ordered if row["kind"] != "note"],
        "notes": [row for row in ordered if row["kind"] == "note"],
        "repeats": [row for row in ordered if row["kind"] in ("file", "note") and row["times"] > 1],
        "unplaced": unplaced,
    }


def _placed(item: dict[str, Any], place: _Vault | None) -> dict[str, Any]:
    """An item whose path target is in the vault with its vault path, and a
    file or note in it as a note; any other item as it is. Without a vault
    only Erudition's notes, given vault-relative, are in it."""
    if item.get("target_kind") != "path":
        return item
    target = item["target"]
    if place is None:
        inside = target if item["kind"] == "note" and not _pure(target).is_absolute() else None
    else:
        inside = place.relative(target)
    if not inside:
        return item
    return {**item, "target": inside, **({"kind": "note"} if item["kind"] in ("file", "note") else {})}


def never_used(record: Record, split: Split | None) -> list[dict[str, Any]]:
    """The servers and skills in the split the session never used, largest
    first, each `{"name", "kind": "server" or "skill", "tokens", "source",
    "key"}`; none before the `NEVER_USED_FROM`th prompt by a person since
    the latest compaction. `/context` lists some prefixed skills bare
    (`pdf` for the Skill tool's `anthropic-skills:pdf`), so a skill also
    counts as used under the other spelling, unless the split lists that
    spelling as a skill of its own."""
    if split is None or record.prompts < NEVER_USED_FROM:
        return []
    unused = []
    for part in split.parts:
        listed = {item["name"] for item in part.get("items", [])} if part["name"] == "Skills" else set()
        for item in part.get("items", []):
            name = item["name"]
            if part["name"] == "MCP tools" and name not in record.servers_used:
                unused.append({**_without(item, "items"), "kind": "server"})
            elif part["name"] == "Skills" and not _skill_used(name, record.skills_used, listed):
                unused.append({**item, "kind": "skill"})
    return sorted(unused, key=lambda item: -item["tokens"])


def _skill_used(name: str, used: set[str], listed: set[str]) -> bool:
    """`name` as the split lists it was used as written, or under its other
    spelling (bare for prefixed, any `prefix:name` for bare) that the split
    doesn't list."""
    if name in used:
        return True
    if ":" in name:
        bare = name.rsplit(":", 1)[1]
        return bare in used and bare not in listed
    return any(spelling.endswith(f":{name}") and spelling not in listed for spelling in used)


def _without(item: dict[str, Any], key: str) -> dict[str, Any]:
    return {k: v for k, v in item.items() if k != key}


def story(
    record: Record, vault: Path, view: AccountView | None = None, projects_root: str = access.DEFAULT_PROJECTS_NOTES,
    outside: Callable[[str], str | None] | None = None, is_top: Callable[[str, str], bool] | None = None,
    leads: Callable[[str, str, bool], bool] | None = None,
) -> list[Event]:
    """The record's events on this vault, oldest first. With a view, a note
    it may not read is absent, and so is a Log line on a project it may not
    log to (`projects_root` is the vault's projects folder); a command is
    said by its known words only, see `commands`, and has `routine` when it is.

    A `.md` file read outside the vault keeps its path and gets the `folder`
    that `outside` gives for it; it is absent when that is None, as it is
    for one the viewer may not know of. Any other file outside is absent,
    and so is a file whose way there leads to another one. One that has no
    place is told to the personal account alone, by the name it was given and
    with "" for its folder: also one that `git show` counts from a folder
    which `is_top` doesn't take for the top of the repo git ran in. `leads`
    answers for `leads_to`, where the answer is kept and asked for again."""
    place = _Vault(vault)
    projects = {p.casefold() for p in view.projects(projects_root)} if view else set()
    told = []
    for event in itertools.chain.from_iterable(map(_with_its_reads, record.events)):
        if "unanswered" in event or "reached" in event and not (leads or leads_to)(event["reached"], event["path"], view is not None):
            continue
        if "top" in event and not (is_top and is_top(*event["top"])):
            event = {**event, "path": event["given"], "folder": ""}
        event = {key: value for key, value in event.items() if key not in ("reached", "top", "given", "held")}
        if "folder" in event:
            if view is None and outside and _is_md(event["path"]):
                told.append(event)
        elif "path" in event:
            rel = place.relative(event["path"])
            if rel and (view is None or view.may(rel, "read")):
                told.append({**event, "path": rel})
            elif rel is None and outside and event["kind"] == "read" and _is_md(event["path"]):
                folder = outside(event["path"])
                if folder is not None:
                    told.append({**event, "folder": folder})
        elif event["kind"] == "command":
            shell: ShellCall = event["shell"]
            told.append({"kind": "command", "at": event["at"], "said": event["first_line"] if view is None else shell.named,
                         **({} if shell.failed is None else {"failed": shell.failed}), **({"routine": True} if shell.is_routine else {})})
        elif event["kind"] != "logged" or view is None or event["project"].casefold() in projects:
            told.append(event)
    return told


def with_unnamed(events: list[Event], record: Record, files: Files) -> list[Event]:
    """Those `events` of the record's `story`, where a compaction whose
    summary has come has `unnamed`: how many files and notes the summary
    doesn't name. It is apart from `story`, which tells of every compaction:
    a page counts for the few it shows."""
    held = {event["at"]: event["held"] for event in reversed(record.events) if "held" in event}
    return [{**event, "unnamed": files.unnamed(held[event["at"]])}
            if event["kind"] == "compacted" and event["at"] in held else event for event in events]


def unnamed(record: Record, at: str, files: Files, outside: Callable[[str], str | None]) -> list[dict[str, Any]]:
    """The files and notes that were in the context at the compaction of the
    moment `at` and that its summary doesn't name, the largest first: each
    `{"path", "tokens", "times", "again"}`, with `again` when it was read once
    more since, and the `folder` that `outside` gives for one outside the
    vault. None is listed before the summary has come."""
    here = next((n for n, event in enumerate(record.events) if "held" in event and event["at"] == at), None)
    if here is None:
        return []
    since = {file.key for event in record.events[here + 1:] for path in files.brought_by(event) if (file := files.which(path))}
    return [{"path": file.path, **({} if file.in_vault else {"folder": outside(file.path)}), "tokens": max(1, round(sum(came) / CHARS_A_TOKEN)),
             "times": len(came), "again": file.key in since} for file, came in _not_named(record.events[here]["held"], files)]


class File(NamedTuple):
    """Which file a path of a session is. Every way to it gives one `key`.
    `path` is what the viewer is told, a note's vault path. No folder can be
    said before the name of one at the top: of the vault, or of the folder
    the session started in."""

    key: str
    path: str
    in_vault: bool
    at_top: bool


class Files:
    """Which files a session's paths are, for one viewer; each path is asked
    once, and so is how many a compaction's summary doesn't name. `follows`
    gives the `Way` of a whole path. `knows` is the one place that says what
    the viewer may know of: a file by its whole path without `..`, by where
    that really leads, and by the links on the way. `is_top` is as `story`'s."""

    def __init__(self, vault: Path, cwd: str = "", knows: Callable[[str, str, tuple[str, ...]], bool] = lambda path, end, links: True,
                 follows: Callable[[str], Way] | None = None, is_top: Callable[[str, str], bool] | None = None) -> None:
        self._vault, self._knows, self._follows, self._is_top = _Vault(vault), knows, follows or way_of, is_top
        self._found: dict[str, File | None] = {}
        self._below: dict[tuple[str, str], list[str] | None] = {}
        self._counted: dict[int, tuple[tuple[Held, ...], int]] = {}
        self._cwd = _folder_of(_as_key(self._follows(os.path.join(cwd, "x")).end)) if shellfiles.is_whole(cwd) else None

    def which(self, path: str) -> File | None:
        """None for one that the viewer may not know of, or that nobody can
        tell the place of."""
        if path not in self._found:
            self._found[path] = self._find(path)
        return self._found[path]

    def unnamed(self, held: tuple[Held, ...]) -> int:
        """How many of a compaction's files `_not_named` gives."""
        if id(held) not in self._counted:
            self._counted[id(held)] = held, len(_not_named(held, self))
        return self._counted[id(held)][1]

    def surely(self, one: Held) -> list[int]:
        """The characters of each time it was surely read, whatever a shell
        command says of itself."""
        return [time.chars for time in one.came if time.shell is None or self._brought(time.shell, one.path)]

    def brought_by(self, event: Event) -> list[str]:
        """The files whose text an event says came in."""
        if event["kind"] == "read" and "searched" not in event:
            return [] if "folder" in event else [event["path"]]
        return [path for path in event["shell"].brought if self._brought(event["shell"], path)] if "shell" in event else []

    def _brought(self, shell: ShellCall, path: str) -> bool:
        one = shell.brought.get(path)
        if one is None or one.top and not (self._is_top and self._is_top(*one.top)):
            return False
        if not one.reached:
            return True
        led, meant = self.which(one.reached), self.which(path)
        return led is not None and meant is not None and led.key == meant.key

    def _find(self, path: str) -> File | None:
        if not os.path.isabs(path):
            note = access.normalise(path)
            if not note:
                return None
            path = os.path.join(self._vault.real, note)
        elif not shellfiles.is_whole(path):
            return None
        end, links = self._follows(path)
        if not end:
            return None
        if ".." in path:
            plain = os.path.normpath(path)
            path = plain if self._follows(plain).end == end else end
        rel = self.in_vault(path) or self.in_vault(end)
        if rel == "" or not self._knows(path, end, links):
            return None
        key = _as_key(end)
        return File(key, path if rel is None else rel, rel is not None, rel is not None and "/" not in rel or _folder_of(key) == self._cwd)

    def in_vault(self, path: str) -> str | None:
        """The vault path of a whole one that is in the vault as written, None
        for any other; whether a folder is in it is asked once for all files
        there."""
        folder, name = os.path.split(path)
        for vault in (self._vault.vault, self._vault.real):
            if (folder, vault) not in self._below:
                self._below[folder, vault] = _inside(folder, vault)
            below = self._below[folder, vault]
            if below is not None:
                return access.normalise("/".join((*below, name)))
        return None


def _as_key(path: str) -> str:
    return same_path_key(path.replace("\\", "/"))


def _folder_of(key: str) -> str:
    return key.rpartition("/")[0]


def _not_named(held: tuple[Held, ...], files: Files) -> list[tuple[File, list[int]]]:
    """Those of `held` that are gone and that the summary doesn't name, each
    with the characters of every time it came: the `UNNAMED_KEPT` largest, the
    largest first. A file that stays or is named by one of its ways is on no
    list. Where two files share a name and lie in folders of different names,
    the name alone means the one at the top, if one is. A file the viewer may
    not know of is out before anything is compared or cut, so that nothing
    missing tells of it."""
    told = [(one, file) for one in held if (file := files.which(one.path))]
    alike = collections.Counter(one.name for one, _ in told)
    lies_in: dict[tuple[str, str], str] = {}
    for one, file in told:
        if alike[one.name] > 1 and files.surely(one):
            lies_in.setdefault((one.name, file.key), one.folder)
    shared = collections.Counter(name for name, _ in {(name, folder) for (name, _), folder in lies_in.items()})
    settled = {file.key for one, file in told if one.stays or (
        one.named if shared[one.name] <= 1 else one.named_in_folder or file.at_top and one.named_alone)}
    gone: dict[str, tuple[File, list[int]]] = {}
    for one, file in told:
        if file.key not in settled and (came := files.surely(one)):
            gone.setdefault(file.key, (file, []))[1].extend(came)
    return sorted(gone.values(), key=lambda entry: (-sum(entry[1]), entry[0].path))[:UNNAMED_KEPT]


class _Summary:
    """What a compaction's summary names, letter case aside. A file is named
    by its name with its ending, as a word of its own, also when the summary
    writes several in braces (`_spelled_out`). A note is named without its
    `.md` too: inside a link or backticks, anywhere when that name has a
    hyphen or a digit, and where it stands in capitals when it is all
    capitals. "The plan" names no `plan.md`, "the README" its `README.md`."""

    _MARKED = re.compile(r"\[\[([^\[\]\n]+)\]\]|\[([^\[\]\n]+)\]\(([^()\n]*)\)|`([^`\n]+)`")
    _WORD = re.compile(r"[a-z\d]+", re.ASCII)
    _IN_A_FOLDER = re.compile(r"(?<!^\.)(?<![^\w./]\.)/$")

    def __init__(self, text: str) -> None:
        self.written = _spelled_out(unicodedata.normalize("NFD", _without_markdown(text)).replace("\\", "/"))
        self.text = folded(self.written)
        self.marked = "\n".join(itertools.chain.from_iterable(self._MARKED.findall(self.text)))
        self.words = set(self._WORD.findall(self.text))
        self._names = functools.cache(self._find)

    def of(self, path: str, came: list[Came], stays: bool) -> Held:
        folder, name = ("", *unicodedata.normalize("NFD", path).replace("\\", "/").split("/"))[-2:]
        named = self._names(name)
        return Held(path, tuple(came), stays, folded(folder), folded(name), named, named and folder != "" and self._names(f"{folder}/{name}"),
                    named and self._names(name, alone=True))

    def _find(self, written: str, alone: bool = False) -> bool:
        name = folded(written)
        note = name.removesuffix(".md")
        if not self.words.issuperset(self._WORD.findall(note)):
            return False
        if self._stands(name, self.text, "", alone):
            return True
        if note == name:
            return False
        if re.search(r"[-\d]", note.rpartition("/")[2]):
            return self._stands(note, self.text, "-", alone)
        bare = written[:-len(".md")]
        own = bare.rpartition("/")[2]
        return self._stands(note, self.marked, "-", alone) or own.isupper() and len(own) > 2 and self._stands(bare, self.written, "-", alone)

    def _stands(self, name: str, text: str, joined_by: str, alone: bool) -> bool:
        """Whether `name` is in `text` and no part of a longer one, which
        may go on behind it with `joined_by`. Markdown's `_` around it are no
        part of it. `alone`: with no folder before it. One that is a part of
        `LONGER_NAMES` before it stands for itself is taken for one that
        never does: the text is another program's."""
        at = -1
        for _ in range(LONGER_NAMES):
            at = text.find(name, at + 1)
            if at < 0:
                return False
            end = at + len(name)
            before, after = text[max(0, at - 5):at], text[end:end + 5]
            emphasis = len(before) - len(before.rstrip("_"))
            if emphasis and len(after) - len(after.lstrip("_")) == emphasis:
                before, after = before[:-emphasis], after[emphasis:]
            behind = after[1:] if after.startswith(".") else after.lstrip("_")
            if not (_in_a_name(before[-1:]) or before.endswith(("_", "-", ".")) or alone and self._IN_A_FOLDER.search(before)
                    or _in_a_name(behind[:1]) or joined_by and after.startswith(joined_by)):
                return True
        return False


def _without_markdown(text: str) -> str:
    """The text with what Markdown writes for a character of a name: `%20`
    in a link's target, and `\\_`, which can be a Windows path's too and so
    is read both ways."""
    text = re.sub(r"\]\([^()\n]*\)", lambda target: unquote(target[0]), text)
    return f"{text}\n{unescaped}" if (unescaped := text.replace("\\_", "_")) != text else text


_IN_BRACES = re.compile(r"\{([^{},]*(?:,[^{},]*)+)\}")
SPELLINGS, SPELLED_CHARS, LONGER_NAMES = 100, 100_000, 1_000


def _spelled_out(text: str) -> str:
    """The text with each word that has braces as a shell spells it out:
    `{prd,eval}.md` is `prd.md eval.md`; of braces in braces only the inner
    ones. A word that makes more than `SPELLINGS` stands as it is, and so do
    all once `SPELLED_CHARS` were written: the text is another program's, and
    must not grow without end."""
    room = SPELLED_CHARS

    def spelled(word: re.Match[str]) -> str:
        nonlocal room
        ways = [part.split(",") if n % 2 else [part] for n, part in enumerate(_IN_BRACES.split(word[0]))]
        count = math.prod(map(len, ways))
        if count == 1 or count > SPELLINGS or count * len(word[0]) > room:
            return word[0]
        room -= count * len(word[0])
        return " ".join(map("".join, itertools.product(*ways)))

    return re.sub(r"(?<![^\s`])[^\s`{]*\{[^\s`]*", spelled, text)


def _in_a_name(char: str) -> bool:
    """Whether a name goes on with it: a digit, an accent, or a letter of a
    script that has capitals, since one without them may put no space
    between a name and the next word. "" is not."""
    return char.isdigit() or char.lower() != char.upper() or "\u0300" <= char <= "\u036f"


def _with_its_reads(event: Event) -> list[Event]:
    """The event, and behind a shell command's those of the notes it read."""
    read = event["shell"].notes_read if "shell" in event else []
    return [event, *({"kind": "read", "at": event["at"], **({"path": one.path} if one.path else {"path": one.given, "folder": ""}),
                      **({"searched": True} if one.searched else {}), **({"reached": one.reached} if one.reached else {}),
                      **({"top": one.top, "given": one.given} if one.top else {})} for one in read)]


def _is_md(path: str) -> bool:
    return path.lower().endswith(".md")


def followed(path: str) -> str:
    """`path` with its links followed; as it is when it holds half a
    character, which names no file."""
    try:
        return os.path.realpath(path)
    except UnicodeEncodeError:
        return path


class Way(NamedTuple):
    """Where a path really leads, "" when nobody can say, and each link that
    is followed on the way, by where it lies."""

    end: str
    links: tuple[str, ...]


def way_of(path: str) -> Way:
    """A whole path's. A link is followed before the `..` behind it."""
    start = _pure(path)
    here, todo = start.anchor, list(start.parts[:0:-1])
    links: list[str] = []
    while todo:
        part = todo.pop()
        if part == "..":
            here = os.path.dirname(here)
            continue
        here = os.path.join(here, part)
        said = _link_at(here) if len(links) < LINKS_FOLLOWED else ""
        if said:
            links.append(here)
            target = type(start)(said)
            here = target.anchor or os.path.dirname(here)
            todo += target.parts[:0:-1] if target.anchor else target.parts[::-1]
    return Way(followed(here), tuple(links))


def _link_at(path: str) -> str:
    """Where the link that lies there says it leads, "" for what is no link."""
    try:
        # platform: Windows gives a junction's target with the prefix of a long path.
        return os.readlink(path).removeprefix("\\\\?\\")
    except (OSError, ValueError):
        return ""


def leads_to(way: str, path: str, surely: bool = False) -> bool:
    """Whether `way`, with `..` in it, is the file `path`: a link in it is
    followed before the `..` after it takes a part back. `surely`: a folder
    that isn't there any more may have been one."""
    here = _pure(way)
    if not shellfiles.is_whole(way):
        return False
    reached = type(here)(here.anchor)
    for part in here.parts[1:]:
        if surely and part == ".." and not os.path.isdir(reached):
            return False
        reached = type(here)(followed(str(reached))).parent if part == ".." else reached / part
    return followed(str(reached)) == followed(path)


class _Vault:
    """Turns a path a session used into a vault-relative one."""

    def __init__(self, vault: Path) -> None:
        self.vault = str(vault)
        self.real = os.path.realpath(vault)
        self.known: dict[str, str | None] = {}

    def relative(self, path: str) -> str | None:
        """Vault-relative with `/`, or None outside the vault. A path counts
        as inside as written, or once links in it and in the vault's own
        path are followed."""
        if path not in self.known:
            self.known[path] = self._find(path)
        return self.known[path]

    def _find(self, path: str) -> str | None:
        if "\x00" in path:
            return None
        if not _pure(path).is_absolute():
            return access.normalise(path)
        below = _inside(path, self.vault)
        rel = access.normalise("/".join(below)) if below else None
        if rel is None and shellfiles.is_whole(path):
            below = _inside(followed(path), self.real)
            rel = access.normalise("/".join(below)) if below else None
        return rel


def recent(
    provider: Provider, config_dirs: dict[str, Path], limit: int = 12, cache_dir: Path | None = None
) -> list[dict[str, Any]]:
    """The newest `limit` sessions with a prompt by a person over the named
    accounts' config folders, newest first. A link out of an account's folder
    is not followed. `window` is known for a model
    that `split_for` has met with the same `cache_dir`, `limit` and `share`
    as in `compacts_at` and `share_of`."""
    rows = []
    for account, config_dir in config_dirs.items():
        found = 0
        for transcript in provider.transcripts(config_dir):
            if found == limit:
                break
            if not access.inside(transcript, config_dir):
                continue
            record = provider.glance(transcript)
            if record is None:
                continue
            found += 1
            limit_tokens = compacts_at(provider, record, account, cache_dir) if cache_dir else None
            rows.append({
                "account": account, "session": record.session, "title": record.title, "cwd": record.cwd,
                "model": record.model, "tokens": record.tokens,
                "window": record.window or (known_window(provider, record.model, cache_dir) if cache_dir else None),
                "limit": limit_tokens, "share": share_of(record.tokens, limit_tokens),
                "updated": record.updated, "transcript": str(transcript),
            })
    never = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
    return sorted(rows, key=lambda row: _timestamp(row["updated"]) or never, reverse=True)[:limit]


_splitting = threading.Lock()
_failed: dict[tuple[str, str, str], float] = {}


def split_for(
    provider: Provider, record: Record, account: str, config_dir: Path | None, cache_dir: Path, timeout: float = 30,
    vault: Path | None = None,
) -> Split | None:
    """What fills the `account`'s session's context, asked of its program at
    most once until the session has moved by `FRESH_SHARE` of its window or
    compacted.
    One question runs at a time in this process, and callers who waited for
    it share its answer. None when the program gave none, for the next
    `RETRY_SECONDS` too. `vault` lets notes the program's own file tools
    opened count as notes; without it only Erudition's tools' notes do."""
    key = (provider.name, record.session, str(config_dir or ""))
    kept = kept_split(provider, record, account, cache_dir)
    if kept or _failed_lately(key) or not _splitting.acquire(timeout=timeout + 30):
        return kept
    try:
        kept = kept_split(provider, record, account, cache_dir)
        if kept or _failed_lately(key):
            return kept
        split = provider.split(record, config_dir, timeout)
        if split is None:
            _failed[key] = time.monotonic() + RETRY_SECONDS
            return None
        split = _with_notes(split, record, vault, steps_for(provider, record, split))
        _keep(provider, record, account, split, cache_dir)
        return split
    finally:
        _splitting.release()


def _failed_lately(key: tuple[str, str, str]) -> bool:
    return time.monotonic() < _failed.get(key, float("-inf"))


def known_window(provider: Provider, model: str, cache_dir: Path) -> int | None:
    """The size of the model's context window, once a split has told it."""
    return _count(_kept_window(provider, model, cache_dir).get("window")) or None


def compacts_at(provider: Provider, record: Record, account: str, cache_dir: Path) -> int | None:
    """How full the session's context gets before it compacts by itself:
    where the account's latest automatic compaction with this model started,
    in any session met with the same `cache_dir`; else the window less what
    the program keeps free, once a split has told both."""
    target = _cache_file(cache_dir, "limit", provider, f"{account}\n{record.model}")
    kept, seen = read_json(target), record.auto_compaction
    if seen and seen.model == record.model and seen.at > _text(kept.get("at")):
        kept = _later_limit(target, {"limit": seen.tokens, "at": seen.at})
    if learned := _count(kept.get("limit")):
        return learned
    window = _kept_window(provider, record.model, cache_dir)
    return max(_count(window.get("window")) - _count(window.get("reserved")), 0) or None if "reserved" in window else None


def _later_limit(target: Path, seen: dict[str, Any]) -> dict[str, Any]:
    """Keep `seen`, unless `target` knows a later one: it may have been in use
    as it was looked at."""
    try:
        kept = json_to_change(target, within=0)
    except FileHeld:
        return seen
    if _text(kept.get("at")) >= seen["at"]:
        return kept
    _keep_json(target, seen)
    return seen


def share_of(tokens: int, limit: int | None) -> float | None:
    """How full the context is, 0 to 1; None without a limit."""
    return round(min(tokens / limit, 1), 4) if limit else None


def _kept_window(provider: Provider, model: str, cache_dir: Path) -> dict[str, Any]:
    kept = read_json(_cache_file(cache_dir, "window", provider, model))
    return kept if model and kept.get("model") == model else {}


def _with_notes(split: Split, record: Record, vault: Path | None, steps: list[Step] | None = None) -> Split:
    """The split with the vault notes' share taken out of the conversation,
    never more than it holds. From a provider with steps that share is the
    note items of its scaled steps (`message_items`); from one without, the
    notes' characters / `CHARS_A_TOKEN`. The part names no note: the split
    is kept and served whole, and only an account's view may name them."""
    if steps is None:
        place = _Vault(vault) if vault else None
        tokens = sum(
            count for path, count in record.note_chars.items()
            if (place.relative(path) if place else not _pure(path).is_absolute())
        ) // CHARS_A_TOKEN
    else:
        tokens = sum(row["tokens"] for row in _totals(steps, _Vault(vault) if vault else None)["notes"])
    parts = []
    for part in split.parts:
        notes = min(tokens, part["tokens"]) if part["group"] == "conversation" else 0
        tokens -= notes
        parts.append({**part, "tokens": part["tokens"] - notes})
        if notes:
            parts.append({"name": "Vault notes", "group": "notes", "tokens": notes})
    return replace(split, parts=parts)


def _cache_file(cache_dir: Path, what: str, provider: Provider, key: str) -> Path:
    name = hashlib.sha256(f"{provider.name}\n{key}".encode()).hexdigest()[:24]
    return Path(cache_dir) / f"{what}-{name}.json"


def kept_split(provider: Provider, record: Record, account: str, cache_dir: Path, outgrown: bool = False) -> Split | None:
    """The last split of the `account`'s session, while it still fits the
    session: the same model and compactions and, unless `outgrown`, moved
    less than `FRESH_SHARE` of its window since. One kept before parts had
    items doesn't. A session id is the program's: a transcript copied to
    another account's folder keeps it."""
    kept = read_json(_cache_file(cache_dir, "split", provider, f"{account}\n{record.session}"))
    try:
        split = Split(_kept_count(kept["tokens"]), _kept_count(kept["window"]), [_kept_part(p) for p in kept["parts"]])
        moved = abs(record.tokens - _kept_count(kept["at"]))
    except (KeyError, TypeError, ValueError):
        return None
    same = (kept.get("model"), kept.get("compactions")) == (record.model, record.compactions)
    return split if same and (outgrown or moved < FRESH_SHARE * split.window) else None


def _kept_part(part: dict[str, Any]) -> dict[str, Any]:
    kept = {"name": _kept_text(part["name"]), "group": _kept_text(part["group"]), "tokens": _kept_count(part["tokens"])}
    items = _kept_items(part["items"])
    return {**kept, "items": items} if items else kept


def _kept_items(items: object) -> list[dict[str, Any]]:
    """Items from a cache file; ValueError for anything that isn't."""
    if not isinstance(items, list):
        raise ValueError("items are not a list")
    kept = []
    for item in items:
        if not isinstance(item, dict) or item.get("source") not in SOURCES:
            raise ValueError("not an item")
        one = {"name": _kept_text(item["name"]), "tokens": _kept_count(item["tokens"]), "source": item["source"]}
        one.update({key: _kept_text(item[key]) for key in ("kind", "key") if key in item})
        if "items" in item:
            one["items"] = _kept_items(item["items"])
        kept.append(one)
    return kept


def _kept_text(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError(f"not text: {type(value).__name__}")
    return value


def _keep(provider: Provider, record: Record, account: str, split: Split, cache_dir: Path) -> None:
    moment = {"at": record.tokens, "compactions": record.compactions, "model": record.model}
    parts = [{**part, "items": part.get("items", [])} for part in split.parts]
    _keep_json(_cache_file(cache_dir, "split", provider, f"{account}\n{record.session}"), {**split.as_json(), "parts": parts, **moment})
    if record.model:
        reserved = sum(part["tokens"] for part in split.parts if part["group"] == "reserved")
        _keep_json(_cache_file(cache_dir, "window", provider, record.model),
                   {"model": record.model, "window": split.window, "reserved": reserved})


def _keep_json(target: Path, data: dict[str, Any]) -> None:
    """The file is replaced whole, so a reader in another process sees the
    old one or the new one; a full disk costs the cache, never the answer.
    Only the cache's own folder is made: the vault it lies in may be gone."""
    try:
        target.parent.mkdir(exist_ok=True)
        _replace_json(target, data)
    except OSError:
        return


def _replace_json(target: Path, data: dict[str, Any]) -> None:
    temp = target.with_suffix(f".{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        temp.write_text(json.dumps(data), encoding="utf-8")
        _retrying(lambda: os.replace(temp, target), temp)
    finally:
        temp.unlink(missing_ok=True)


def _thinned(points: list[tuple[str, int]], kept: set[int]) -> list[tuple[str, int]]:
    """At most `GROWTH_POINTS` of `points`: those at the `kept` indexes (the
    newest of them, if they alone are too many) and an even choice of the
    others, first and last included."""
    if len(points) <= GROWTH_POINTS:
        return list(points)
    chosen = set(sorted(kept)[-GROWTH_POINTS:])
    others = [i for i in range(len(points)) if i not in kept]
    room = min(GROWTH_POINTS - len(chosen), len(others))
    if room == 1:
        chosen.add(others[-1])
    elif room > 1:
        chosen |= {others[i * (len(others) - 1) // (room - 1)] for i in range(room)}
    return [points[i] for i in sorted(chosen)]


def _one_line(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _dict(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _count(value: object) -> int:
    """`value` as a number of tokens, 0 when it can't be one."""
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 < value <= MOST_TOKENS else 0


def _kept_count(value: object) -> int:
    """A number of tokens from a cache file; ValueError for anything else."""
    if value != 0 and not _count(value) or isinstance(value, bool):
        raise ValueError(f"not a number of tokens: {type(value).__name__}")
    return _count(value)


def _chars(value: object) -> int:
    """How many characters the text in `value` holds: its strings', its
    numbers' and, inside lists and objects, their values'."""
    return sum(len(leaf) for leaf in _leaves(value))


def _leaves(value: object) -> Iterator[str]:
    waiting = [value]
    while waiting:
        found = waiting.pop()
        if isinstance(found, str):
            yield found
        elif isinstance(found, (int, float)) and not isinstance(found, bool):
            yield str(found)
        elif isinstance(found, dict):
            waiting.extend(reversed(found.values()))
        elif isinstance(found, list):
            waiting.extend(reversed(found))


def _raw(name: str, kind: str, chars: int, path: str = "", text: str = "") -> dict[str, Any]:
    """A step's raw item; a path or text that may carry content is its
    `target`, never its name."""
    item: dict[str, Any] = {"name": name, "kind": kind, "chars": chars}
    if path or text:
        item.update(target=path or text, target_kind="path" if path else "text")
    return item


def _program(command: str) -> str:
    """The name of the program a shell command runs, never its arguments:
    the first word of the first part that isn't a `cd`, past `NAME=value`
    words and the wrappers in `SHELL_WRAPPERS` with their options; its
    folder left out."""
    for part in re.split(r"&&|\|\||;|\|", command):
        words = part.split()
        if not words or words[0] == "cd":
            continue
        n = 0
        while n < len(words):
            word = words[n]
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", word):
                n += 1
            elif word in SHELL_WRAPPERS:
                n += 1
                while n < len(words) and words[n].startswith("-"):
                    n += 2 if words[n] in WRAPPER_VALUE_FLAGS else 1
                if word == "timeout" and n < len(words):
                    n += 1
            else:
                return re.split(r"[\\/]", word)[-1]
        return ""
    return ""


def _image_tokens(block: dict[str, Any]) -> int:
    """An image's tokens from its size (T2): width × height /
    `IMAGE_PIXELS_A_TOKEN` once its longer side is at most `IMAGE_EDGE`.
    The size is read from a PNG's header; any other image counts as
    `IMAGE_TOKENS`."""
    data = _text(_dict(block.get("source")).get("data"))
    try:
        head = base64.b64decode(data[:32], validate=True)
    except (binascii.Error, ValueError):
        return IMAGE_TOKENS
    if len(head) < 24 or not head.startswith(b"\x89PNG") or head[12:16] != b"IHDR":
        return IMAGE_TOKENS
    width, height = int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    if not width or not height:
        return IMAGE_TOKENS
    shrink = min(1.0, IMAGE_EDGE / max(width, height))
    return max(1, round(width * shrink * height * shrink / IMAGE_PIXELS_A_TOKEN))


def _part(before: object, after: object) -> dict[str, Any]:
    old, new = _text(before), _text(after)
    part: dict[str, Any] = {"before": old[:PART_LIMIT], "after": new[:PART_LIMIT]}
    return {**part, "cut": True} if max(len(old), len(new)) > PART_LIMIT else part


_NAME_BYTES = bytes(ord("/") if chr(c) == "\\" else ord(chr(c).lower()) if c < 128 else c for c in range(256))
_PARTED_BYTES = bytes(c if chr(c).isalnum() or chr(c) in "_@+~-./" or c >= 128 else ord(" ") for c in _NAME_BYTES)


def _spelled(text: str, parted: bool = False) -> str:
    """`text` with `/` for every separator and its ASCII letters small, as
    one character a byte: a spelling only to compare names by, made in a
    fraction of the time `casefold` takes. `parted` turns whatever no name
    holds into spaces."""
    return text.encode("utf-8", "replace").translate(_PARTED_BYTES if parted else _NAME_BYTES).decode("latin-1")


class _Mention(NamedTuple):
    """The item that named a file, and which of the texts since the latest
    compaction did."""

    text: int
    item: dict[str, Any]


class _Names:
    """Which item last named a file, from the items' texts since the latest
    compaction. A name is kept under one key, its case and separators
    folded: a path without its drive and leading `./`, `../` and `~/`, a wikilink as
    `[[<note>.md` or as the path it gives, a bare name with an extension as
    it is. A file's path is then found by its own whole-part endings. At
    most `NAMES_AN_ITEM` a text and `NAMES_KEPT` in all, the longest unnamed
    dropped first. `hinted` are those a hint of Erudition's own hook on the
    prompt named (`inputs.hinted`). The names of a text wait as `unseen`
    until the next answer begins (`seen`): Claude Code may write a call after
    the result of another one of the same answer."""

    _UPWARDS = re.compile(r"\A(?:\.\.?/|~/)+")
    _WIKILINK = re.compile(rf"\[\[([^\[\]|#\n]{{1,{NAME_LIMIT}}})")

    def __init__(self) -> None:
        self.texts = 0
        self.kept: dict[str, _Mention] = {}
        self.hinted: dict[str, _Mention] = {}
        self.unseen: dict[str, _Mention] = {}
        self.unseen_hints: dict[str, _Mention] = {}

    def add(self, item: dict[str, Any], text: str, folder: str) -> None:
        """`folder` is the session's: a hint's bare name is of the file in
        it, and of no other folder's."""
        self.texts += 1
        named_here = _Mention(self.texts, item)
        self.unseen = self._bounded(self.unseen, dict.fromkeys(self._in(text), named_here))
        if item["cause"].get("event") == PROMPT_HOOK and (hints := inputs.hinted(text)):
            names = [name if "/" in name or name.startswith("[[") else self._whole(f"{folder}/{name}") for name in self._in(hints)]
            self.unseen_hints = self._bounded(self.unseen_hints, dict.fromkeys(names, named_here))

    def seen(self) -> None:
        self.kept = self._bounded(self.kept, self.unseen)
        self.hinted = self._bounded(self.hinted, self.unseen_hints)
        self.unseen, self.unseen_hints = {}, {}

    @staticmethod
    def _bounded(names: dict[str, _Mention], more: dict[str, _Mention]) -> dict[str, _Mention]:
        names.update(more)
        if len(names) <= NAMES_KEPT:
            return names
        by_age = sorted(names.items(), key=lambda entry: entry[1].text, reverse=True)
        return dict(by_age[:NAMES_KEPT - NAMES_AN_ITEM])

    @staticmethod
    def _whole(path: str) -> str:
        return re.sub("^[a-z]:/", "/", _spelled(path))

    def of(self, path: str) -> dict[str, Any] | None:
        """The item that named the file at `path`: by a path or a wikilink,
        else by its bare name; among those a hint (`hint` is true), else
        the latest."""
        whole = self._whole(path)
        parts = whole.split("/")
        paths = [whole, *("/".join(parts[n:]) for n in range(1, len(parts) - 1))] if len(parts) > 1 else []
        for keys in ([*paths, f"[[{parts[-1]}"], parts[-1:]):
            hints = [self.hinted[key] for key in keys if key in self.hinted]
            found = hints or [self.kept[key] for key in keys if key in self.kept]
            if found:
                item = max(found, key=lambda mention: mention.text).item
                event = item["cause"].get("event")
                return {**{key: item[key] for key in ("name", "kind", "target", "target_kind") if key in item},
                        **({"event": event} if event else {}), **({"hint": True} if hints else {})}
        return None

    @staticmethod
    def _in(text: str) -> list[str]:
        """The first `NAMES_AN_ITEM` names in `text`, each once. Few words
        hold a separator or a dot, so they are found from those marks and not
        word by word."""
        found: dict[str, None] = {}
        if "[[" in text:
            for link in _Names._WIKILINK.findall(text):
                note = _spelled(link.strip()).removesuffix(".md") + ".md"
                found[note if "/" in note else f"[[{note}"] = None
        if not text.isascii():
            for mark in "“”‘’«»…—–→·、，。「」":
                text = text.replace(mark, " ")
        for name in _Names._marked_words(_spelled(text, parted=True)):
            if name[-1] == ".":
                name = name.rstrip(".")
            name = _Names._UPWARDS.sub("", name)
            if len(name) <= NAME_LIMIT and (name[-1:] != "/" if "/" in name else _Names._has_extension(name)):
                found[name] = None
        return list(found)[:NAMES_AN_ITEM]

    @staticmethod
    def _marked_words(parted: str) -> dict[str, None]:
        """The words with a `.` or a `/`, each once. `str.find` for one
        character passes over the text between them many times faster than a
        pattern does."""
        marks = parted.replace(".", "/")
        words: dict[str, None] = {}
        at = marks.find("/")
        while at >= 0:
            end = parted.find(" ", at)
            end = len(parted) if end < 0 else end
            words[parted[parted.rfind(" ", 0, at) + 1:end]] = None
            at = marks.find("/", end)
        return words

    @staticmethod
    def _has_extension(name: str) -> bool:
        _, dot, extension = name.rpartition(".")
        return bool(dot) and extension.isalnum() and not extension.isdecimal()


class _Call(NamedTuple):
    """A tool call that waits for its result: `compactions` is how many the
    session had when it was made, `opened` what a shell command read,
    `named_by` what had named its one file, `searched` a Grep's path, `at`
    when it was made."""

    tool: str
    given: dict[str, Any]
    cause: dict[str, Any]
    opened: list[shellfiles.Read]
    named_by: dict[str, Any] | None
    compactions: int
    searched: str = ""
    shell: ShellCall | None = None
    at: str = ""


class _Brought(NamedTuple):
    """A file or note whose text a result brought in, and the id of the
    record that holds the result."""

    path: str
    record: str
    came: Came


class _ClaudeLog:
    """A Claude Code transcript's lines turned into a Record, fed in order.

    Fields read, checked on real transcripts (2026-12-17, Claude Code
    2.1.351): `type`, `subtype`, `isSidechain`, `isMeta`, `isCompactSummary`,
    `promptSource`, `origin.kind`, `timestamp`, `cwd`, `entrypoint`,
    `customTitle`, `aiTitle`, `compactMetadata`, `message.model`,
    `message.usage`, `message.content`; (2026-12-18, 2.1.352, v16 facts
    2 and 7) `message.id`, `attachment`, `toolUseResult`; and (2026-12-24,
    2.1.353) `uuid`, `compactMetadata.preservedMessages`.

    Steps: records of one answer share its `message.id` and its `usage`. An
    answer's visible text and tool calls come into the context with the next
    one, ahead of what came in between. A skill's or a slash command's body
    (a meta record right after it) counts with it."""

    _WRITE_TOOLS = ("write_note", "append_to_note", "str_replace_in_note", "save_memory")
    _FILE_WRITES = ("Edit", "Write", "MultiEdit")
    _NAMES_A_FILE = {**dict.fromkeys(("Read", *_FILE_WRITES), "file_path"), "NotebookEdit": "notebook_path", "Grep": "path"}
    _NO_PLACE = "named without a place"
    _WATCHED = ("read_note", "append_log_line", *_WRITE_TOOLS)
    _READ_FAILED = re.compile(r"(Note not found: |Not a markdown file: |Refused: )[^\n]*|Error: result \([\s\S]*")
    _NOTE_TOOLS = ("read_note", "write_note", "append_to_note", "str_replace_in_note")
    _SUBAGENT_TOOLS = ("Agent", "Task")
    _SHELLS = ("Bash", "PowerShell")
    _HOOK_TEXT = ("hook_additional_context", "hook_system_message")
    _SHOWS_A_FILE = ("file", "edited_text_file", "compact_file_reference")
    _BOOKKEEPING = (
        "hook_success", "deferred_tools_record", "prompt_snapshot", "command_permissions", "credential_org", "auto_mode",
        "thinking_drop")
    _ATTACHED_AS = {
        "skill_listing": ("Skill list", "skill_text"), "invoked_skills": ("Skills in use", "skill_text"),
        "instructions": ("CLAUDE.md", "memory_text"),
        "mcp_instructions_delta": ("Server instructions", "server_text"), "deferred_tools_delta": ("Deferred tools", "server_text"),
        "agent_listing_delta": ("Agent list", "setup_text"), "environment": ("Environment", "setup_text"),
        "model": ("Model", "setup_text"), "session_context": ("Session context", "setup_text"), "date": ("Date", "setup_text"),
        "silent_turn_reminder": ("Reminder", "setup_text"), "compact_file_reference": ("File reference", "other"),
    }
    """Claude Code's attachments that repeat its setup, each with its label
    and the item kind of the group it repeats."""
    _COMMAND = re.compile(r"<command-name>\s*/?([^<]*?)\s*</command-name>")
    _READ = (b"user", b"assistant", b"system", b"attachment", b"custom-title", b"ai-title")
    # platform: Claude Code opens the records of its API requests, a third of a transcript, with their type (2.1.353).
    _OPENING = re.compile(rb'\{"type":"([\w-]+)"')
    _TASK = "task-notification"
    _ASK = "AskUserQuestion"

    def __init__(self, session: str, is_subagents: bool = False) -> None:
        """`is_subagents`: the lines are of a subagent's own transcript."""
        self.record = Record(session, turns=[{"at": "", "kind": "start", "text": ""}])
        self.is_subagents = is_subagents
        self.custom_title = ""
        self.ai_title = ""
        self.opening: dict[str, str] = {}
        self.points: list[tuple[str, int]] = []
        self.compaction_points: set[int] = set()
        self.calls: dict[str, tuple[str, dict[str, Any]]] = {}
        self.tools: dict[str, _Call] = {}
        self.running: dict[str, int] = {}
        self.answer_id: str | None = None
        self.reply: dict[str, Any] | None = None
        self.pending: list[dict[str, Any]] = []
        self.body_of: dict[str, Any] | None = None
        self.names = _Names()
        self.brought: list[_Brought] = []
        self.loaded: set[str] = set()
        self.summed_up: tuple[int, dict[str, list[Came]], set[str]] | None = None

    @property
    def title(self) -> str:
        return self.custom_title or self.ai_title

    def _opened_with(self, prompt: str) -> None:
        """Keeps the first prompt that a person typed, the first text that
        T3 Code relayed, without its header, the first header that came
        alone, T3 Code's first own notice, and the first that asks nothing."""
        relayed = _RELAYED.match(prompt)
        text = prompt[relayed.end():].strip() if relayed else ""
        kind = "relayed" if text else "header" if relayed else "notice" if is_notice(prompt) else (
            "no request" if is_no_request(prompt) else "typed")
        self.opening.setdefault(kind, text or prompt)

    def _opening_prompt(self) -> str:
        return next((self.opening[kind] for kind in ("typed", "relayed", "header", "notice", "no request") if kind in self.opening), "")

    def snapshot(self) -> Record:
        """The record as of now; what is fed later doesn't change it."""
        return replace(
            self.record,
            title=self.title or _one_line(self._opening_prompt(), TITLE_LIMIT),
            growth=_thinned(self.points, self.compaction_points),
            events=list(self.record.events),
            note_chars=dict(self.record.note_chars),
            steps=list(self.record.steps),
            servers_used=set(self.record.servers_used),
            skills_used=set(self.record.skills_used),
            asking=dict(self.record.asking),
            turns=list(self.record.turns),
            waiting=[dict(item) for item in self.pending if item["chars"] > 0],
            reads=dict(self.record.reads),
            words=set(self.record.words),
            cwds=list(self.record.cwds),
            shown=set(self.record.shown),
            ran=list(self.record.ran),
            named=set(self.record.named),
            loaded=dict(self.record.loaded),
            subagents=dict(self.record.subagents),
        )

    def feed(self, line: bytes) -> None:
        opening = self._OPENING.match(line)
        if opening and opening.group(1) not in self._READ:
            return
        try:
            entry = json.loads(line.decode("utf-8", "replace"))
        except (ValueError, RecursionError):
            return
        if not isinstance(entry, dict):
            return
        if entry.get("isSidechain") and not self.is_subagents:
            self._subagent_used(entry)
            return
        cwd = _text(entry.get("cwd"))
        if cwd and cwd not in self.record.cwds and len(self.record.cwds) < CWDS_KEPT:
            self.record.cwds.append(cwd)
        self._came_beside(entry, cwd or self.record.cwd)
        kind = entry.get("type")
        if kind == "custom-title":
            self.custom_title = _text(entry.get("customTitle")).strip() or self.custom_title
        elif kind == "ai-title":
            self.ai_title = _text(entry.get("aiTitle")).strip() or self.ai_title
        elif kind in ("user", "assistant", "system"):
            self._dated(entry)
            if kind == "assistant":
                self._answer(entry)
            elif kind == "user":
                self._user(entry)
            elif entry.get("subtype") == "compact_boundary":
                self._compacted(_dict(entry.get("compactMetadata")))
        elif kind == "attachment":
            self._attached(_dict(entry.get("attachment")), _text(entry.get("timestamp")))

    def _came_beside(self, entry: dict[str, Any], cwd: str) -> None:
        """Keeps `Record.shown` and `Record.ran`."""
        attachment = _dict(entry.get("attachment"))
        if attachment.get("type") in self._SHOWS_A_FILE and (path := _text(attachment.get("filename"))):
            self.record.shown.add(shellfiles.reach(path, cwd, shellfiles.system_of(cwd)) or path)
        for block in self._blocks(_dict(entry.get("message"))):
            if block.get("type") == "tool_use" and (tool := _text(block.get("name"))) in (*self._SHELLS, "Grep"):
                self.record.ran.append(Ran(tool, _dict(block.get("input")), cwd))

    def _subagent_used(self, entry: dict[str, Any]) -> None:
        """A subagent's calls count as uses of their servers; its records
        are not in the session's own context."""
        if entry.get("type") == "assistant":
            for block in self._blocks(_dict(entry.get("message"))):
                name = _text(block.get("name"))
                if block.get("type") == "tool_use" and name.startswith("mcp__") and "__" in name[5:]:
                    self.record.servers_used.add(name[5:].rsplit("__", 1)[0])

    def _dated(self, entry: dict[str, Any]) -> None:
        record = self.record
        stamp = _text(entry.get("timestamp"))
        if _timestamp(stamp):
            record.updated = stamp
            if not record.started:
                record.started = stamp
                record.turns[0] = {**record.turns[0], "at": stamp}
                self._event("started")
        record.cwd = record.cwd or _text(entry.get("cwd"))
        record.entrypoint = _text(entry.get("entrypoint")) or record.entrypoint

    def _event(self, kind: str, **fields: Any) -> None:
        self.record.events.append({"kind": kind, "at": self.record.updated, **fields})

    def _turn(self, kind: str, text: str, at: str) -> None:
        self.record.turns.append({"at": at, "kind": kind, "text": text})

    def _cause(self, by: str, turn: int | None = None, **more: str) -> dict[str, Any]:
        """A cause in the latest turn, or in `turn`; `more` without its
        empty values."""
        return {"turn": len(self.record.turns) - 1 if turn is None else turn, "by": by, **{k: v for k, v in more.items() if v}}

    def _answer(self, entry: dict[str, Any]) -> None:
        message = _dict(entry.get("message"))
        model, skill = _text(message.get("model")), _text(entry.get("attributionSkill"))
        usage = _dict(message.get("usage"))
        tokens = sum(
            _count(usage.get(key)) for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        )
        # platform: Claude Code writes its own error texts as answers of the model "<synthetic>", with no real usage.
        answered = bool(tokens) and model != "<synthetic>"
        if answered:
            self.record.model = model or self.record.model
            if tokens != self.record.tokens:
                self.record.tokens = tokens
                self._holds(tokens)
            answer = message.get("id")
            if not isinstance(answer, str) or answer != self.answer_id:
                self._step(tokens)
                self.names.seen()
                self.answer_id = answer if isinstance(answer, str) else None
                self.reply = {"text": "", "calls": [], "chars": 0, "cause": self._cause("model", skill=skill)}
        self.body_of = None
        reply = self.reply if answered else None
        cause = self._cause("model", reply["cause"]["turn"] if reply else None, skill=skill)
        cwd = _text(entry.get("cwd"))
        for block in self._blocks(message):
            name, call = _text(block.get("name")), block.get("id")
            if block.get("type") == "tool_use":
                self._called(name, call, _dict(block.get("input")), reply, cause, cwd)
            elif block.get("type") == "text" and reply is not None:
                text = _text(block.get("text"))
                reply["text"] = reply["text"] or text.strip()
                reply["chars"] += len(text)

    def _holds(self, tokens: int) -> None:
        self.points.append((self.record.updated, tokens))
        self.record.most = max(self.record.most, tokens)

    def _step(self, tokens: int) -> None:
        reply = self.reply
        if reply is not None:
            said = _one_line(reply["text"], ITEM_NAME_LIMIT) or ", ".join(dict.fromkeys(reply["calls"]))
            self.pending.insert(0, {**_raw("Reply", "reply", reply["chars"], text=said), "cause": reply["cause"]})
        items = [item for item in self.pending if item["chars"] > 0]
        self.record.steps.append(
            {"at": self.record.updated, "tokens": tokens, "turn": len(self.record.turns) - 1, "items": items})
        self.pending = []

    def _called(self, name: str, call: object, given: dict[str, Any], reply: dict[str, Any] | None, cause: dict[str, Any],
                cwd: str) -> None:
        if reply is not None:
            reply["calls"].append(name.rsplit("__", 1)[-1])
            reply["chars"] += len(name) + _chars(given)
        if name.startswith("mcp__") and "__" in name[5:]:
            self.record.servers_used.add(name[5:].rsplit("__", 1)[0])
        if name == "Skill" and _text(given.get("skill")):
            self.record.skills_used.add(_text(given.get("skill")))
        if name == self._ASK and isinstance(call, str):
            questions = given.get("questions")
            asked = [_text(_dict(one).get("question")).strip() for one in questions] if isinstance(questions, list) else []
            self.record.asking[call] = "\n".join(filter(None, asked))
        if name in self._SUBAGENT_TOOLS and isinstance(call, str):
            self.record.subagents[call] = SubagentCall(name, _text(given.get("description")), self.record.updated, cause["turn"])
        shell: ShellCall | None = None
        given = self._at_its_place(name, given, cwd)
        searched, alone = _text(given.get("path")) if name == "Grep" else "", _text(given.get(self._NO_PLACE))
        is_a_search = name == "Grep" and _is_md(searched or alone)
        if name in self._SHELLS:
            command, is_bash = _text(given.get("command")), name == "Bash"
            shell = ShellCall(command, cwd, is_bash, shellfiles.opened_by(command, cwd, not is_bash))
            self._event("command", first_line=commands.first_line(command), shell=shell)
        elif is_a_search:
            self._event("read", **({"path": searched} if searched else {"path": alone, "folder": ""}), searched=True, unanswered=True)
        if isinstance(call, str):
            opened = shell.opened if shell else []
            path = opened[0].path or opened[0].given if len(opened) == 1 else "" if opened else self._read_path(name, given)
            self.tools[call] = _Call(
                name, given, cause, opened, self.names.of(path) if path else None, self.record.compactions, searched, shell, self.record.updated)
            if (shell or is_a_search) and not given.get("run_in_background"):
                self.running[call] = len(self.record.events) - 1
            if self._tool(name):
                self.calls[call] = (self._tool(name), given)

    def _at_its_place(self, tool: str, given: dict[str, Any], cwd: str) -> dict[str, Any]:
        """What a call was given, with the file it names as an absolute path
        from `cwd`, the folder it ran in. A file without a place has "" for
        its path, and its name under `_NO_PLACE`."""
        # platform: Claude Code takes `~` and a path from the shell's folder, and writes both down as they were given (2.1.353).
        key = self._NAMES_A_FILE.get(tool, "")
        name = _text(given.get(key))
        if not name:
            return given
        # platform: Windows drops the name before a `..` without a look where a link of that name leads. Git Bash follows it first, but for a whole Windows path or one with `\`.
        find = shellfiles.place if ".." in name and shellfiles.system_of(cwd) is ntpath else shellfiles.reach
        path = find(name, cwd, shellfiles.system_of(cwd))
        return {**given, key: path} if path else {**given, key: "", self._NO_PLACE: name}

    def _returned(self, call: str, block: dict[str, Any], went_on: bool) -> None:
        """The result of a shell command or a search is there: its event
        and its item get to know it."""
        failed, text, events = bool(block.get("is_error")), _result_text(block.get("content")), self.record.events
        made, at = self.tools.get(call), self.running.pop(call, None)
        if made and made.shell:
            shell = made.shell.returned(text, None if at is None else failed, went_on)
            self.tools[call] = made._replace(shell=shell)
            if at is not None:
                events[at] = {**events[at], "shell": shell}
        elif at is not None and not failed and not text.startswith("<tool_use_error>"):
            events[at] = _without(events[at], "unanswered")

    def _answered_for_a_subagent(self, call: str, said: dict[str, Any]) -> None:
        # platform: Claude Code answers at once for a subagent in the background, with `isAsync`. Its end, a failure or a stop too, comes later as a task's report, whose `task-id` is the `agentId` of that answer (counted 2026-12-24 over 106 of them).
        calls = self.record.subagents
        if call in calls:
            calls[call] = calls[call]._replace(turn=None, agent=_text(said.get("agentId")), is_open=said.get("isAsync") is True)
        # platform: Claude Code runs some skills as a subagent and says so with `forked` (counted 2026-12-25: 21 of 211). The meta file of that one names no call, and its first record is 0.1 seconds newer than the call at most.
        elif (made := self.tools.get(call)) and made.tool == "Skill" and said.get("status") == "forked":
            calls[call] = SubagentCall("Skill", _text(made.given.get("skill")), made.at, None, _text(said.get("agentId")), is_open=False,
                                       ran=(made.at, self.record.updated))
        # platform: a message to a subagent that had ended resumes it, and the answer to that names it in `resumedAgentId`. It ends with a report again.
        for its_call, one in self._calls_of(_text(said.get("resumedAgentId"))):
            turn = len(self.record.turns) - 1 if one.is_compacted else one.turn
            calls[its_call] = one._replace(at=self.record.updated, turn=turn, is_open=True, is_compacted=False)

    def _subagent_ended(self, agent: str) -> None:
        for call, one in self._calls_of(agent):
            self.record.subagents[call] = one._replace(turn=None, is_open=False, is_compacted=one.is_compacted or one.turn is not None)

    def _calls_of(self, agent: str) -> list[tuple[str, SubagentCall]]:
        return [(call, one) for call, one in self.record.subagents.items() if agent and one.agent == agent]

    def _blocks(self, message: dict[str, Any]) -> list[dict[str, Any]]:
        content = message.get("content")
        return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []

    def _tool(self, name: str) -> str:
        """The tool's own name when its calls can be events, else ""."""
        if name.startswith("mcp__"):
            bare = name.rsplit("__", 1)[-1]
            return bare if bare in self._WATCHED else ""
        return name if name == "Read" or name in self._FILE_WRITES else ""

    def _user(self, entry: dict[str, Any]) -> None:
        message = _dict(entry.get("message"))
        if "typed" not in self.opening and self._by_a_person(entry) and (prompt := _prompt_text(message.get("content"))):
            self._opened_with(message_of(prompt))
        results = [(call, block) for block in self._blocks(message)
                   if block.get("type") == "tool_result" and isinstance(call := block.get("tool_use_id"), str)]
        for call, block in results:
            # platform: Claude Code moves a command that takes too long to the background, and its result names the task (2.1.353).
            said = _dict(entry.get("toolUseResult"))
            self._returned(call, block, "backgroundTaskId" in said)
            self._answered_for_a_subagent(call, said)
        self._came_in(entry, message.get("content"))
        for call, block in results:
            if call in self.calls:
                name, given = self.calls.pop(call)
                text = _result_text(block.get("content"))
                if not block.get("is_error") and not text.startswith("<tool_use_error>"):
                    self._succeeded(name, given, unwrapped(text))

    def _came_in(self, entry: dict[str, Any], content: object) -> None:
        """The items of a person's, a hook's or a tool's record."""
        body_of, self.body_of = self.body_of, None
        results = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_result"] if isinstance(
            content, list) else []
        if results:
            for block in results:
                self._result(block, _text(entry.get("uuid")))
            return
        text = self._words_of(content)
        cause = self._cause("program")
        if entry.get("isCompactSummary"):
            self._item("Compaction summary", "summary", len(text), cause, body=text)
            self._summed_up_as(text)
        elif entry.get("isMeta"):
            if body_of is not None:
                body_of["chars"] += len(text)
                self.names.add(body_of, text, self.record.cwd)
            else:
                self._item("System text", "setup_text", len(text), cause, text=_one_line(text, ITEM_NAME_LIMIT), body=text)
        elif "<local-command-stdout>" in text:
            self._item("Command output", "other", len(text), cause, body=text)
        elif not self._by_a_person(entry):
            origin = _text(_dict(entry.get("origin")).get("kind"))
            cause = self._reported(origin, text, self.record.updated)["cause"]
        else:
            command = self._COMMAND.search(text)
            said = f"/{command.group(1)}" if command else _one_line(_prompt_text(text), ITEM_NAME_LIMIT)
            self.body_of = self._prompted(text, said, self.record.updated)
            cause = self.body_of["cause"]
            if command:
                self.record.skills_used.add(command.group(1))
        self._pictures(content, cause)

    def _words_of(self, content: object) -> str:
        return content if isinstance(content, str) else "\n".join(
            _text(b.get("text")) for b in self._blocks({"content": content}) if b.get("type") == "text")

    def _pictures(self, content: object, cause: dict[str, Any]) -> None:
        for block in self._blocks({"content": content}):
            if block.get("type") == "image":
                self._item("Image", "image", _image_tokens(block) * CHARS_A_TOKEN, cause)

    def _prompted(self, text: str, said: str, at: str) -> dict[str, Any]:
        """The item of a prompt, a person's or one T3 Code relayed or wrote
        itself, and its turn when it asks for something. A notice that stands
        above a message has an item of its own, in that message's turn."""
        prompt = _prompt_text(text)
        message = message_of(prompt)
        relayed, noticed = is_relayed(message), is_notice(message)
        above, line, under = text.rpartition(UNDER_A_NOTICE) if message != prompt else ("", "", text)
        says = _one_line(message, ITEM_NAME_LIMIT) if above else said
        if not is_no_request(message):
            self.record.words |= inputs.prompt_words(prompt)
            self._turn("relay" if relayed else "notice" if noticed else "prompt", says, at)
        if above:
            self._item(NOTICE, "other", len(above + line), self._cause("notice"), text=said, body=above)
        if noticed:
            return self._item(NOTICE, "other", len(under), self._cause("notice"), text=says, body=under)
        self.record.prompts += not relayed
        return self._item(RELAYED if relayed else "Your prompt", "prompt", len(under),
                          self._cause("relay" if relayed else "person"), text=says, body=under)

    def _reported(self, origin: str, text: str, at: str) -> dict[str, Any]:
        """The item of a text that no person wrote. A background task's
        report starts a turn, which says the report's summary."""
        said = _one_line(text, ITEM_NAME_LIMIT)
        if origin == self._TASK:
            self._subagent_ended(text.partition("<task-id>")[2].partition("</task-id>")[0].strip())
            summary, closed, _ = text.partition("<summary>")[2].partition("</summary>")
            self._turn("task", _one_line(html.unescape(summary), ITEM_NAME_LIMIT) if closed else said, at)
        return self._item(origin or "Text", "other", len(text), self._cause("task" if origin == self._TASK else "program"),
                          text=said, body=text)

    def _result(self, block: dict[str, Any], record: str) -> None:
        """`record` is the id of the record the result is in."""
        call = block.get("tool_use_id")
        if isinstance(call, str):
            self.record.asking.pop(call, None)
        made = self.tools.pop(call, None) if isinstance(call, str) else None
        tool, given, cause, opened, named_by, compactions, searched, shell, _ = made or _Call(
            "", {}, self._cause("model"), [], None, self.record.compactions)
        if compactions != self.record.compactions:
            cause, named_by = {**cause, "turn": 0}, None
        files = [one.path for one in opened if one.path]
        item = {**self._named(tool, given), "cause": cause, **({"files": files, "shell": shell} if opened else {})}
        if tool.startswith("mcp__"):
            item["tool"] = tool
        if made and call in self.record.subagents:
            item["call"] = call
        text = unwrapped(_result_text(block.get("content")))
        if item["kind"] in ("file", "note") and (block.get("is_error") or text.startswith("<tool_use_error>")):
            item["kind"] = "tool"
        if not block.get("is_error"):
            self._came(searched)
            self._came(*files, by_shell=True)
        if named_by and (item["kind"] in ("file", "note") or opened):
            item["named_by"] = named_by
        item["chars"] = len(text)
        if text and not block.get("is_error"):
            files = files or [self._whole_read(tool, given, text)]
            self.brought += [_Brought(path, record, Came(len(text) // len(files), shell)) for path in files if path]
        self.pending.append(item)
        self.names.add(item, text, self.record.cwd)
        if tool == "Skill":
            self.body_of = item
        content = block.get("content")
        for image in content if isinstance(content, list) else []:
            if isinstance(image, dict) and image.get("type") == "image":
                self._item("Image", "image", _image_tokens(image) * CHARS_A_TOKEN, cause, text=tool.rsplit("__", 1)[-1])

    def _read_path(self, tool: str, given: dict[str, Any]) -> str:
        """The file or note a call of the tool is about; "" for another tool."""
        if tool == "Read":
            return _text(given.get("file_path")) or _text(given.get(self._NO_PLACE))
        return _text(given.get("path")) if tool.startswith("mcp__") and tool.rsplit("__", 1)[-1] in self._NOTE_TOOLS else ""

    def _whole_read(self, tool: str, given: dict[str, Any], text: str) -> str:
        """The file or note whose text a read tool's result is; "" for
        another tool, a read that failed, and a path that doesn't say by
        itself where it is."""
        if text.startswith("<tool_use_error>"):
            return ""
        if tool == "Read":
            return _text(given.get("file_path"))
        return _text(given.get("path")) if self._tool(tool) == "read_note" and not self._READ_FAILED.fullmatch(text) else ""

    def _named(self, tool: str, given: dict[str, Any]) -> dict[str, Any]:
        """A tool result's raw item, before its size."""
        bare = tool.rsplit("__", 1)[-1] or "Tool result"
        if tool != "Grep" and (key := self._NAMES_A_FILE.get(tool)):
            return _raw(bare, "file" if tool == "Read" else "tool", 0, path=_text(given.get(key)), text=_text(given.get(self._NO_PLACE)))
        if tool.startswith("mcp__") and bare in self._NOTE_TOOLS:
            return _raw(bare, "note", 0, path=self._read_path(tool, given))
        if tool in self._SUBAGENT_TOOLS:
            return _raw(bare, "subagent", 0, text=_text(given.get("description")))
        text = {"Bash": _program(_text(given.get("command"))), "Grep": _text(given.get("pattern")),
                "Skill": _text(given.get("skill"))}.get(tool, "")
        return _raw(bare, "tool", 0, text=text)

    def _attached(self, attachment: dict[str, Any], stamp: str) -> None:
        """What is attached before the first answer is the set-up: it is in
        the first turn, though the first prompt's record is ahead of it.
        Only the text of a hook on that prompt is in the prompt's."""
        kind = _text(attachment.get("type"))
        first = None if self.record.steps else 0
        if kind in self._BOOKKEEPING:
            return
        cause = self._cause("program", first)
        if kind.startswith("hook_"):
            event = _text(attachment.get("hookEvent")) or _text(attachment.get("hookName")).split(":")[0]
            cause = self._cause("hook", first if event == "SessionStart" else None, event=event)
        if kind in self._HOOK_TEXT:
            said = attachment.get("content")
            self._item(_text(attachment.get("hookName")) or "Hook", "hook", _chars(said), cause, body="\n".join(_leaves(said)))
        elif kind == "queued_command":
            prompt = self._words_of(attachment.get("prompt"))
            at = stamp if _timestamp(stamp) else self.record.updated
            if _dict(attachment.get("origin")).get("kind") == self._TASK:
                self._reported(self._TASK, prompt, at)
            else:
                item = self._prompted(prompt, _one_line(prompt, ITEM_NAME_LIMIT), at)
                self._pictures(attachment.get("prompt"), item["cause"])
        else:
            name, as_kind = self._ATTACHED_AS.get(kind, (kind or "Attachment", "other"))
            said = _without(attachment, "type")
            listed = attachment.get("files") if kind == "instructions" else None
            paths = [_text(_dict(one).get("path")) for one in listed] if isinstance(listed, list) else []
            self._came(*paths)
            for path in filter(shellfiles.names_a_file, paths):
                self.record.loaded[path] = self.record.loaded.get(path, 0) + 1
            self.loaded.update(paths)
            self._item(name, as_kind, _chars(said), cause, body="\n".join(_leaves(said)))

    def _item(self, name: str, kind: str, chars: int, cause: dict[str, Any], text: str = "", body: str = "") -> dict[str, Any]:
        """A new item; `body` is its whole text, for the names in it."""
        item = {**_raw(name, kind, chars, text=text), "cause": cause}
        self.pending.append(item)
        self.names.add(item, body, self.record.cwd)
        return item

    def _by_a_person(self, entry: dict[str, Any]) -> bool:
        """Whether a prompt may come from a person: not a hook's or a
        compaction's text, a background task's report, or a `claude -p` run.
        Such a run inside a T3 Code thread says `t3-code` too, but only T3
        Code's own prompts come from `sdk`."""
        return (
            not entry.get("isMeta")
            and not entry.get("isCompactSummary")
            and entry.get("promptSource") != "system"
            and _dict(entry.get("origin")).get("kind") in (None, "human")
            and entry.get("entrypoint") != "sdk-cli"
            and (entry.get("entrypoint") != "t3-code" or entry.get("promptSource") == "sdk")
        )

    def _succeeded(self, name: str, given: dict[str, Any], result: str) -> None:
        """The event of a call that returned without an error, if its result
        says that it did what was asked."""
        if name == "append_log_line":
            if result.startswith("Logged to "):
                self._event("logged", **{key: _text(given.get(key)) for key in ("project", "what", "outcome")})
        elif name == "read_note":
            if not self._READ_FAILED.fullmatch(result):
                self._read(_text(given.get("path")), result)
        elif name == "Read" and self._NO_PLACE in given:
            self._event("read", path=given[self._NO_PLACE], folder="")
        elif name == "Read":
            self._read(_text(given.get("file_path")), result)
        elif name in self._FILE_WRITES:
            made = result.startswith("File created successfully") or (name == "Edit" and given.get("old_string") == "")
            self._changed(_text(given.get("file_path")), given, made)
        elif result.startswith("Written: "):
            path = _text(given.get("path"))
            if name == "save_memory":
                found = re.match(r"Written: (.+?\.md)(?=[\s;(]|$)", result)
                path = found.group(1) if found else ""
            self._changed(path, given, "\n--- " not in result and self._must_be_new(name, given))

    def _must_be_new(self, name: str, given: dict[str, Any]) -> bool:
        """Whether a write that changed no existing text made the note. The
        server says the same of a note that already held that text: possible
        for an overwrite, and for an append of nothing."""
        if name == "append_to_note":
            return bool(given.get("content"))
        return name != "str_replace_in_note" and not given.get("overwrite")

    def _came(self, *paths: str, by_shell: bool = False) -> None:
        for path in filter(shellfiles.names_a_file, paths):
            self.record.reads[path] = self.record.reads.get(path, 0) + 1
            if not by_shell:
                self.record.named.add(path)

    def _read(self, path: str, text: str) -> None:
        if path:
            self._event("read", path=path)
            self.record.reads[path] = self.record.reads.get(path, 0) + 1
            self.record.named.add(path)
            self._noted(path, len(text))

    def _changed(self, path: str, given: dict[str, Any], created: bool) -> None:
        if not path:
            return
        edits = given.get("edits")
        pairs = [_dict(e) for e in edits] if isinstance(edits, list) else [given]
        texts = [(_text(p.get("old_string")), _text(p.get("new_string")) or _text(p.get("content"))) for p in pairs]
        self._event("changed", path=path, created=created, parts=[_part(old, new) for old, new in texts])
        self._noted(path, sum(len(old) + len(new) for old, new in texts))

    def _noted(self, path: str, chars: int) -> None:
        self.record.note_chars[path] = self.record.note_chars.get(path, 0) + chars

    def _compacted(self, meta: dict[str, Any]) -> None:
        before, after = _count(meta.get("preTokens")), _count(meta.get("postTokens"))
        auto = meta.get("trigger") == "auto"
        self._event("compacted", before=before, after=after, auto=auto)
        self._summing_up(_dict(meta.get("preservedMessages")))
        if auto and before and self.record.model:
            self.record.auto_compaction = AutoCompaction(self.record.updated, self.record.model, before)
        for tokens in (before, after):
            self.compaction_points.add(len(self.points))
            self._holds(tokens)
        self.record.compactions += 1
        self.record.tokens = after
        self.record.note_chars.clear()
        self.record.steps, self.record.step_start, self.record.prompts = [], after, 0
        self.record.turns = []
        self.record.subagents = {call: one._replace(turn=0) if one.is_open else one._replace(is_compacted=True)
                                 for call, one in self.record.subagents.items()}
        self._turn("compacted", "", self.record.updated)
        self.names = _Names()
        self.answer_id, self.reply, self.pending, self.body_of = None, None, [], None


    def _summing_up(self, preserved: dict[str, Any]) -> None:
        """What was read is known at the boundary, what is said of it only
        once the summary's record is there. What stayed in a kept message is
        still in the context at the next compaction. Nothing is cut here: who
        looks may not know of the largest, and `Record.reads` holds each path
        already."""
        ids = [one for key in ("uuids", "allUuids") if isinstance(preserved.get(key), list) for one in preserved[key]]
        kept = {one for one in ids if isinstance(one, str) and one}
        came: dict[str, list[Came]] = {}
        for one in self.brought:
            came.setdefault(one.path, []).append(one.came)
        self.brought = [one for one in self.brought if one.record in kept]
        self.summed_up = len(self.record.events) - 1, came, {one.path for one in self.brought}

    def _summed_up_as(self, text: str) -> None:
        if self.summed_up is None:
            return
        (at, came, stays), self.summed_up = self.summed_up, None
        summary = _Summary(text)
        self.record.events[at] = {**self.record.events[at], "held": (
            *(summary.of(path, times, path in stays) for path, times in came.items()),
            *(Held(path, stays=True) for path in sorted(self.loaded)))}


def subagents_record(transcript: Path) -> Record:
    """What a subagent's own transcript holds, whose records Claude Code
    marks as beside the session: of a subagent they are its own. Raises
    OSError when it can't be read."""
    log = _ClaudeLog(transcript.stem, is_subagents=True)
    with transcript.open("rb") as handle:
        for line in handle:
            log.feed(line)
    return log.snapshot()


class ClaudeReader:
    """Reads a transcript from where the last read ended: Claude Code only
    adds to it. A file that shrank, was replaced, or no longer holds the last
    bytes read is read again from its start; one that can't be opened leaves
    the record as it was."""

    _TAIL = 256

    def __init__(self, transcript: Path) -> None:
        self.path = Path(transcript)
        self._lock = threading.Lock()
        self._start_over()

    def _start_over(self) -> None:
        self._log = _ClaudeLog(self.path.stem)
        self._offset = 0
        self._tail = b""
        self._file_id: tuple[int, int] | None = None

    def read(self) -> Record:
        with self._lock:
            try:
                with self.path.open("rb") as handle:
                    self._read_on(handle)
            except OSError:
                pass
            return self._log.snapshot()

    def _read_on(self, handle) -> None:
        found = os.fstat(handle.fileno())
        handle.seek(max(0, self._offset - len(self._tail)))
        if self._file_id not in (None, (found.st_dev, found.st_ino)) or handle.read(len(self._tail)) != self._tail:
            self._start_over()
            handle.seek(0)
        self._file_id = (found.st_dev, found.st_ino)
        line = b""
        for line in handle:
            if not line.endswith(b"\n"):
                break
            self._log.feed(line)
            self._offset += len(line)
            self._tail = (self._tail + line[-self._TAIL:])[-self._TAIL:]


class ClaudeCode(Provider):
    """Claude Code: `<config folder>/projects/<folder>/<session id>.jsonl`."""

    name = "claude"
    TAIL_BYTES = 2_000_000
    _CONTEXT = ("--fork-session", "--no-session-persistence", "--output-format", "json", "/context")
    _GROUPS = {"Messages": "conversation", "Free space": "free", "Autocompact buffer": "reserved"}
    _HEADER = ["category", "tokens", "percentage"]

    def __init__(self) -> None:
        self._glanced: dict[Path, tuple[tuple[int, int], Record | None]] = {}

    def transcripts(self, config_dir: Path) -> list[Path]:
        dated = []
        for path in find_transcripts(Path(config_dir) / "projects"):
            try:
                dated.append((path.stat().st_mtime, path))
            except OSError:
                continue
        return [path for _, path in sorted(dated, reverse=True)]

    def open(self, transcript: Path) -> ClaudeReader:
        return ClaudeReader(transcript)

    def steps(self, record: Record, split: Split | None = None) -> list[Step]:
        return scaled_steps(record, split)

    def glance(self, transcript: Path) -> Record | None:
        """Reads the file's start up to the first prompt and its last
        `TAIL_BYTES`, and the rest only when the title, the model or the
        size isn't there. An unchanged file isn't read again. Erudition's own
        runs are known by the summariser's work folder."""
        try:
            found = transcript.stat()
            stamp = (found.st_size, found.st_mtime_ns)
            if self._glanced.get(transcript, (None, None))[0] != stamp:
                self._glanced[transcript] = (stamp, self._look(transcript, found.st_size))
        except OSError:
            return None
        record = self._glanced[transcript][1]
        return replace(record) if record else None

    def _look(self, transcript: Path, size: int) -> Record | None:
        head, tail = _ClaudeLog(transcript.stem), _ClaudeLog(transcript.stem)
        with transcript.open("rb") as handle:
            for line in handle:
                head.feed(line)
                if head.opening:
                    break
            else:
                return None
            handle.seek(max(0, size - self.TAIL_BYTES))
            if handle.tell():
                handle.readline()
            for line in handle:
                tail.feed(line)
        start, end = head.snapshot(), tail.snapshot()
        if _pure(start.cwd).name.casefold() == summarise.WORK_DIR_NAME:
            return None
        if size > self.TAIL_BYTES and not (tail.title and end.model and end.tokens):
            end = self.open(transcript).read()
        return Record(
            start.session, title=end.title, cwd=start.cwd, model=end.model, entrypoint=end.entrypoint,
            started=start.started, updated=end.updated, tokens=end.tokens,
            auto_compaction=end.auto_compaction,
        )

    def split(self, record: Record, config_dir: Path | None, timeout: float) -> Split | None:
        """Claude Code's own `/context` on a copy of the session that is
        never saved. It asks no model, so it costs nothing."""
        claude = programs.find("claude")
        if claude is None or not record.cwd or not self._is_session_id(record.session):
            return None
        argv = [claude, "-p", "--resume", record.session, *self._CONTEXT]
        try:
            result = summarise.run(argv, "", timeout, record.cwd, self._environment(config_dir))
            answer = json.loads(result.stdout) if result.returncode == 0 else None
        except (OSError, ValueError, RecursionError, subprocess.TimeoutExpired):
            return None
        if not isinstance(answer, dict) or answer.get("is_error"):
            return None
        return self._parsed(_text(answer.get("result")))

    def _is_session_id(self, session: str) -> bool:
        try:
            return str(uuid.UUID(session)) == session.lower()
        except ValueError:
            return False

    def _environment(self, config_dir: Path | None) -> dict[str, str]:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("T3CODE_", "ERUDITION_", "CLAUDE"))}
        # platform: Claude Code keeps its login elsewhere when CLAUDE_CONFIG_DIR is set, even to its default folder.
        if config_dir is not None and not access.same_folder(config_dir, access.personal_config_dir()):
            env["CLAUDE_CONFIG_DIR"] = str(config_dir)
        return {**env, "ERU_AUTOMATION": "1"}

    def _parsed(self, text: str) -> Split | None:
        """The `/context` text as a Split; None unless its total and every
        row of its table of categories read as expected. Deferred rows
        aren't in the context. A row never seen before counts as setup. The
        setup tables after it give their parts items (`_items`)."""
        total = re.search(r"^\*\*Tokens:\*\*\s*(\S+)\s*/\s*(\S+)", text, re.MULTILINE)
        rows = [self._cells(line) for line in text.splitlines()]
        header = next((i for i, row in enumerate(rows) if [c.lower() for c in row] == self._HEADER), None)
        if total is None or header is None:
            return None
        tokens, window = self._number(total.group(1)), self._number(total.group(2))
        parts = []
        for row in rows[header + 2:]:
            if not row:
                break
            size = self._number(row[1]) if len(row) == 3 else None
            if size is None:
                return None
            if not row[0].endswith("(deferred)"):
                parts.append({"name": row[0], "group": self._GROUPS.get(row[0], "setup"), "tokens": size})
        if tokens is None or not window or not parts:
            return None
        items = self._items(text)
        return Split(tokens, window, [{**p, "items": items[p["name"]]} if p["name"] in items else p for p in parts])

    def _cells(self, line: str) -> list[str]:
        """A table row's cells, with `\\|` read as `|`; [] for a line that
        isn't a row."""
        line = line.strip()
        if not line.startswith("|"):
            return []
        return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", line.strip("|"))]

    def _items(self, text: str) -> dict[str, list[dict[str, Any]]]:
        """The items of the setup tables, by the name of their part. MCP
        tools are grouped by server, deferred ones included: the table
        doesn't mark them. A table that doesn't read as expected gives its
        part no items; a table not named here is left out."""
        tables: dict[str, list[list[str]]] = {}
        heading = ""
        for line in text.splitlines():
            if found := re.fullmatch(r"###\s+(.+?)", line.strip()):
                heading = found.group(1).lower()
                tables[heading] = []
            elif heading and (row := self._cells(line)):
                tables[heading].append(row)
        items = {}
        if tools := self._table(tables.get("mcp tools", []), ["tool", "server", "tokens"]):
            items["MCP tools"] = self._servers(tools)
        if files := self._table(tables.get("memory files", []), ["type", "path", "tokens"]):
            items["Memory files"] = [
                {"name": path, "tokens": size, "source": "reported", "kind": kind} for kind, path, size in files]
        if skills := self._table(tables.get("skills", []), ["skill", "source", "tokens"]):
            items["Skills"] = [{"name": skill, "tokens": size, "source": "reported", "kind": source, "key": skill}
                               for skill, source, size in skills]
        return items

    def _table(self, rows: list[list[str]], header: list[str]) -> list[tuple[str, str, int]]:
        """The rows under `header` as (first cell, second cell, tokens); []
        unless every row reads."""
        if len(rows) < 3 or [c.lower() for c in rows[0]] != header:
            return []
        read = []
        for row in rows[2:]:
            size = self._number(row[2]) if len(row) == 3 and row[0] else None
            if size is None:
                return []
            read.append((row[0], row[1], size))
        return read

    def _servers(self, tools: list[tuple[str, str, int]]) -> list[dict[str, Any]]:
        """Each server with its tools, in the order first met. A tool's name
        drops its `mcp__<server>__` prefix; its `key` keeps it."""
        servers: dict[str, list[dict[str, Any]]] = {}
        for tool, server, size in tools:
            servers.setdefault(server, []).append(
                {"name": tool.removeprefix(f"mcp__{server}__"), "tokens": size, "source": "reported", "key": tool})
        return [{"name": server, "tokens": sum(t["tokens"] for t in found), "source": "reported", "key": server,
                 "items": found} for server, found in servers.items()]

    def _number(self, text: str) -> int | None:
        """`650`, `5.4k`, `1m`, `~120` or `< 20` as a number."""
        found = re.fullmatch(r"(?:~|<\s*)?([\d,]*\.?\d+)([km]?)", text.lower())
        return round(float(found.group(1).replace(",", "")) * {"": 1, "k": 1e3, "m": 1e6}[found.group(2)]) if found else None


PROVIDERS: dict[str, Provider] = {"claude": ClaudeCode()}
