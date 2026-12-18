"""What one agent session did with the vault, and how full its context is.

Each agent program is one `Provider` in `PROVIDERS`; everything that names a
field, folder or command of Claude Code is in the `Claude…` classes at the
end. The rest works on a provider's `Record`.

A `Record`'s events hold paths as the session gave them: vault-relative from
Erudition's own tools, absolute from the program's file tools. `story` turns
them into vault-relative paths, drops files outside the vault, and leaves out
what an account's view may not read. Show a record's events only through it.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Protocol

from erudition import access, summarise
from erudition.access import AccountView
from erudition.dailynote import _retrying, read_json
from erudition.state import _parse as _timestamp
from erudition.transcript import _inside, _prompt_text, _pure, _result_text, find_transcripts, unwrapped

GROWTH_POINTS = 120
PART_LIMIT = 2000
TITLE_LIMIT = 80
FRESH_SHARE = 0.02
RETRY_SECONDS = 60.0
CHARS_A_TOKEN = 4
MOST_TOKENS = 10**9
SOURCES = ("exact", "reported", "estimate")

Event = dict[str, Any]


@dataclass(frozen=True)
class AutoCompaction:
    """The moment a context compacted by itself, full at `tokens`."""

    at: str
    model: str
    tokens: int


@dataclass
class Record:
    """One session so far. Times are the provider's ISO strings. `tokens` is
    0 before the first answer. `note_chars` is how many characters of each
    note entered the context since the last compaction, by path as given."""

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


Step = dict[str, Any]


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

    def steps(self, record: Record) -> list[Step] | None:
        """Optional: the session's steps since its latest compaction. A
        provider without it has none (`steps_for`)."""
        return None


def steps_for(provider: Provider, record: Record) -> list[Step] | None:
    """The provider's steps of the session; None from one that gives none."""
    steps = getattr(provider, "steps", None)
    return steps(record) if callable(steps) else None


def story(
    record: Record, vault: Path, view: AccountView | None = None, projects_root: str = access.DEFAULT_PROJECTS_NOTES
) -> list[Event]:
    """The record's events on this vault, oldest first. With a view, a note
    it may not read is absent, and so is a Log line on a project it may not
    log to (`projects_root` is the vault's projects folder)."""
    place = _Vault(vault)
    projects = {p.casefold() for p in view.projects(projects_root)} if view else set()
    told = []
    for event in record.events:
        if "path" in event:
            rel = place.relative(event["path"])
            if rel and (view is None or view.may(rel, "read")):
                told.append({**event, "path": rel})
        elif event["kind"] != "logged" or view is None or event["project"].casefold() in projects:
            told.append(event)
    return told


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
        if rel is None and os.path.isabs(path):
            below = _inside(os.path.realpath(path), self.real)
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
    provider: Provider, record: Record, config_dir: Path | None, cache_dir: Path, timeout: float = 30,
    vault: Path | None = None,
) -> Split | None:
    """What fills the session's context, asked of its program at most once
    until the session has moved by `FRESH_SHARE` of its window or compacted.
    One question runs at a time in this process, and callers who waited for
    it share its answer. None when the program gave none, for the next
    `RETRY_SECONDS` too. `vault` lets notes the program's own file tools
    opened count as notes; without it only Erudition's tools' notes do."""
    key = (provider.name, record.session, str(config_dir or ""))
    kept = kept_split(provider, record, cache_dir)
    if kept or _failed_lately(key) or not _splitting.acquire(timeout=timeout + 30):
        return kept
    try:
        kept = kept_split(provider, record, cache_dir)
        if kept or _failed_lately(key):
            return kept
        split = provider.split(record, config_dir, timeout)
        if split is None:
            _failed[key] = time.monotonic() + RETRY_SECONDS
            return None
        split = _with_notes(split, record, vault)
        _keep(provider, record, split, cache_dir)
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
        kept = {"limit": seen.tokens, "at": seen.at}
        _keep_json(target, kept)
    if learned := _count(kept.get("limit")):
        return learned
    window = _kept_window(provider, record.model, cache_dir)
    return max(_count(window.get("window")) - _count(window.get("reserved")), 0) or None if "reserved" in window else None


def share_of(tokens: int, limit: int | None) -> float | None:
    """How full the context is, 0 to 1; None without a limit."""
    return round(min(tokens / limit, 1), 4) if limit else None


def _kept_window(provider: Provider, model: str, cache_dir: Path) -> dict[str, Any]:
    kept = read_json(_cache_file(cache_dir, "window", provider, model))
    return kept if model and kept.get("model") == model else {}


def _with_notes(split: Split, record: Record, vault: Path | None) -> Split:
    """The split with the vault notes' estimated share taken out of the
    conversation, never more than it holds."""
    place = _Vault(vault) if vault else None
    chars = sum(
        count for path, count in record.note_chars.items()
        if (place.relative(path) if place else not _pure(path).is_absolute())
    )
    parts = []
    for part in split.parts:
        notes = min(chars // CHARS_A_TOKEN, part["tokens"]) if part["group"] == "conversation" else 0
        chars -= notes * CHARS_A_TOKEN
        parts.append({**part, "tokens": part["tokens"] - notes})
        if notes:
            parts.append({"name": "Vault notes", "group": "notes", "tokens": notes})
    return replace(split, parts=parts)


def _cache_file(cache_dir: Path, what: str, provider: Provider, key: str) -> Path:
    name = hashlib.sha256(f"{provider.name}\n{key}".encode()).hexdigest()[:24]
    return Path(cache_dir) / f"{what}-{name}.json"


def kept_split(provider: Provider, record: Record, cache_dir: Path) -> Split | None:
    """The last split, while it still fits the session. One kept before
    parts had items doesn't."""
    kept = read_json(_cache_file(cache_dir, "split", provider, record.session))
    try:
        split = Split(_kept_count(kept["tokens"]), _kept_count(kept["window"]), [_kept_part(p) for p in kept["parts"]])
        moved = abs(record.tokens - _kept_count(kept["at"]))
    except (KeyError, TypeError, ValueError):
        return None
    same = (kept.get("model"), kept.get("compactions")) == (record.model, record.compactions)
    return split if same and moved < FRESH_SHARE * split.window else None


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


def _keep(provider: Provider, record: Record, split: Split, cache_dir: Path) -> None:
    moment = {"at": record.tokens, "compactions": record.compactions, "model": record.model}
    parts = [{**part, "items": part.get("items", [])} for part in split.parts]
    _keep_json(_cache_file(cache_dir, "split", provider, record.session), {**split.as_json(), "parts": parts, **moment})
    if record.model:
        reserved = sum(part["tokens"] for part in split.parts if part["group"] == "reserved")
        _keep_json(_cache_file(cache_dir, "window", provider, record.model),
                   {"model": record.model, "window": split.window, "reserved": reserved})


def _keep_json(target: Path, data: dict[str, Any]) -> None:
    """The file is replaced whole, so a reader in another process sees the
    old one or the new one; a full disk costs the cache, never the answer."""
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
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


def _part(before: object, after: object) -> dict[str, Any]:
    old, new = _text(before), _text(after)
    part: dict[str, Any] = {"before": old[:PART_LIMIT], "after": new[:PART_LIMIT]}
    return {**part, "cut": True} if max(len(old), len(new)) > PART_LIMIT else part


class _ClaudeLog:
    """A Claude Code transcript's lines turned into a Record, fed in order.

    Fields read, checked on real transcripts (2026-12-17, Claude Code
    2.1.351): `type`, `subtype`, `isSidechain`, `isMeta`, `isCompactSummary`,
    `promptSource`, `origin.kind`, `timestamp`, `cwd`, `entrypoint`,
    `customTitle`, `aiTitle`, `compactMetadata`, `message.model`,
    `message.usage`, `message.content`."""

    _WRITE_TOOLS = ("write_note", "append_to_note", "str_replace_in_note", "save_memory")
    _FILE_WRITES = ("Edit", "Write", "MultiEdit")
    _WATCHED = ("read_note", "append_log_line", *_WRITE_TOOLS)
    _READ_FAILED = re.compile(r"(Note not found: |Not a markdown file: |Refused: )[^\n]*|Error: result \([\s\S]*")

    def __init__(self, session: str) -> None:
        self.record = Record(session)
        self.custom_title = ""
        self.ai_title = ""
        self.first_prompt = ""
        self.points: list[tuple[str, int]] = []
        self.compaction_points: set[int] = set()
        self.calls: dict[str, tuple[str, dict[str, Any]]] = {}

    @property
    def title(self) -> str:
        return self.custom_title or self.ai_title

    def snapshot(self) -> Record:
        """The record as of now; what is fed later doesn't change it."""
        return replace(
            self.record,
            title=self.title or _one_line(self.first_prompt, TITLE_LIMIT),
            growth=_thinned(self.points, self.compaction_points),
            events=list(self.record.events),
            note_chars=dict(self.record.note_chars),
        )

    def feed(self, line: bytes) -> None:
        try:
            entry = json.loads(line.decode("utf-8", "replace"))
        except (ValueError, RecursionError):
            return
        if not isinstance(entry, dict) or entry.get("isSidechain"):
            return
        kind = entry.get("type")
        if kind == "custom-title":
            self.custom_title = _text(entry.get("customTitle")).strip() or self.custom_title
        elif kind == "ai-title":
            self.ai_title = _text(entry.get("aiTitle")).strip() or self.ai_title
        elif kind in ("user", "assistant", "system"):
            self._dated(entry)
            if kind == "assistant":
                self._answer(_dict(entry.get("message")))
            elif kind == "user":
                self._user(entry)
            elif entry.get("subtype") == "compact_boundary":
                self._compacted(_dict(entry.get("compactMetadata")))

    def _dated(self, entry: dict[str, Any]) -> None:
        record = self.record
        stamp = _text(entry.get("timestamp"))
        if _timestamp(stamp):
            record.updated = stamp
            if not record.started:
                record.started = stamp
                self._event("started")
        record.cwd = record.cwd or _text(entry.get("cwd"))
        record.entrypoint = _text(entry.get("entrypoint")) or record.entrypoint

    def _event(self, kind: str, **fields: Any) -> None:
        self.record.events.append({"kind": kind, "at": self.record.updated, **fields})

    def _answer(self, message: dict[str, Any]) -> None:
        model = _text(message.get("model"))
        usage = _dict(message.get("usage"))
        tokens = sum(
            _count(usage.get(key)) for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        )
        # platform: Claude Code writes its own error texts as answers of the model "<synthetic>", with no real usage.
        if tokens and model != "<synthetic>":
            self.record.model = model or self.record.model
            if tokens != self.record.tokens:
                self.record.tokens = tokens
                self.points.append((self.record.updated, tokens))
        for block in self._blocks(message):
            name, call = _text(block.get("name")), block.get("id")
            if block.get("type") == "tool_use" and isinstance(call, str) and self._tool(name):
                self.calls[call] = (self._tool(name), _dict(block.get("input")))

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
        if not self.first_prompt and self._by_a_person(entry):
            self.first_prompt = _prompt_text(message.get("content"))
        for block in self._blocks(message):
            call = block.get("tool_use_id")
            if block.get("type") == "tool_result" and isinstance(call, str) and call in self.calls:
                name, given = self.calls.pop(call)
                text = _result_text(block.get("content"))
                if not block.get("is_error") and not text.startswith("<tool_use_error>"):
                    self._succeeded(name, given, unwrapped(text))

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
        elif name == "Read":
            self._read(self._file(given), result)
        elif name in self._FILE_WRITES:
            made = result.startswith("File created successfully") or (name == "Edit" and given.get("old_string") == "")
            self._changed(self._file(given), given, made)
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

    def _file(self, given: dict[str, Any]) -> str:
        path = _text(given.get("file_path"))
        cwd = self.record.cwd
        return str(_pure(cwd) / path) if path and cwd and not _pure(path).is_absolute() else path

    def _read(self, path: str, text: str) -> None:
        if path:
            self._event("read", path=path)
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
        if auto and before and self.record.model:
            self.record.auto_compaction = AutoCompaction(self.record.updated, self.record.model, before)
        for tokens in (before, after):
            self.compaction_points.add(len(self.points))
            self.points.append((self.record.updated, tokens))
        self.record.compactions += 1
        self.record.tokens = after
        self.record.note_chars.clear()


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
            self._tail = (self._tail + line)[-self._TAIL:]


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

    def glance(self, transcript: Path) -> Record | None:
        """Reads the file's start up to the person's first prompt and its
        last `TAIL_BYTES`, and the rest only when the title, the model or the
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
                if head.first_prompt:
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
            start = replace(start, title=end.title)
        return Record(
            start.session, title=tail.title or start.title, cwd=start.cwd, model=end.model, entrypoint=end.entrypoint,
            started=start.started, updated=end.updated, tokens=end.tokens,
            auto_compaction=end.auto_compaction,
        )

    def split(self, record: Record, config_dir: Path | None, timeout: float) -> Split | None:
        """Claude Code's own `/context` on a copy of the session that is
        never saved. It asks no model, so it costs nothing."""
        claude = shutil.which("claude")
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
