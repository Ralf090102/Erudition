"""`erudition lint`: check a vault's notes against its declared interface.

Lint reports and never fixes. It reads every file once (`scan_vault`), runs
the rules below, and returns findings as `level path: rule message`. The
archive folder and rendered files are never linted, though links from the
archive still count as links (an archived note can embed an image or link a
resource). An exempt path is so from the rules for notes: L17 and L18 read
it too.

| Rule | Checks | Level |
|---|---|---|
| L1  | type, required frontmatter, enum values, `repo:` not absolute | error / warn |
| L2  | `##` sections in the type's order | warn |
| L3  | size past the tier's caution / action | warn / error |
| L4  | a Log line that doesn't start with `- [[` | warn |
| L5  | a Log line with no source tag, or `auto:` with no `^id` | warn |
| L6  | two notes share a basename | error |
| L7  | a wikilink or embed that points at nothing | warn |
| L8  | a resource nothing links to | warn |
| L9  | a non-image in attachments, or an image nothing embeds | warn |
| L10 | memory: index length, provenance tags, memory type | warn |
| L11 | the threads file over 5 lines | warn |
| L12 | `### Now` with more than 5 open items | warn |
| L13 | a project folder without `<P>.md` | warn |
| L14 | a `## Log (pending)` line without a `^id`, which `list_pending` can't see | warn |
| L15 | a `touched_by` entry or a Log tag's account the manifest doesn't declare | error |
| L16 | a project note's `### Inputs` (`inputs`): a line that can't be read, a target that isn't there | warn |
| L17 | a note whose name or text holds a client term, a word of `erudition-client-terms.txt` in an account's Claude config folder | error |
| L18 | a line of a skill or a CLAUDE.md template that says must, never, always or don't, and names no check | warn |

At Stop, `stop_check` lints the vault when any file changed since the last
run, keeps the result in `.erudition/lint.json`, and returns a message only
for findings that are new in files that changed. L17 and L18 read a file of
their own, the client terms and the list of accepted rules. One that no
waiting mends is an error itself; what the rule found before still stands,
and what changed meanwhile is told once the file is mended.

A work account, at its Stop and by the command, gets what the notes it may
read say (v21 D18). Each rule is handed a `Seen`, which holds nothing else:
a hidden note is never opened, and what one could decide is not said. So L7
is "can't be checked from this account" (`info`) whether the target is hidden
or missing, L8 and an unused image (L9) are left out, L6 counts what the
account sees, L13 needs a folder the account may read, and L15 names only
what no manifest could declare. L17 looks for the account's own terms alone,
and an account that may not read the list of accepted rules can't check
whether a line of L18 is new (`info`).
"""

from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import json
import os
import re
import stat
import sys
import time
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from functools import cache, cached_property
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote

from erudition import inputs
from erudition.dailynote import FENCE_RE, PENDING, _retrying, read_json, read_text, write_atomic
from erudition.logline import split_source
from erudition.interface import Interface, InterfaceError, NoteType
from erudition.manifest import DEFAULT_MANIFEST_PATH, ManifestError, folded, host_key, path_under

if TYPE_CHECKING:
    from argparse import Namespace

    from erudition.access import AccessTable, Account, AccountView, LockProblem
    from erudition.vault import Vault

_STATE_VERSION = 1
_ACCOUNT_STATE_VERSION = 2
_HELD_WITHIN = 1.0
_LONGEST_PATH = 4096
_MAX_STOP_LINES = 5
_MAX_INPUTS = 8

CLIENT_TERMS = "erudition-client-terms.txt"
_LARGEST_TERMS = 1_000_000
_NOT_USED = f"so it isn't used: save it as UTF-8 text of at most {_LARGEST_TERMS // 1_000_000} MB, in a file of its own"
_MOST_TERM_LINES = 5
_FEW_WORDS = 24
_SHORTEST_ANCHOR = 3
_HEAD = 1000
_BLANKS = r"\s++"
_BLANKS_OR_DASHES = r"(?:(?:[^\S\n]|[-_])++|\s++)"
_BETWEEN_WORDS_RE = re.compile(r"[\s_-]+")
_ASCII = bytes(range(128))

RULES_BASELINE = "System/rules-baseline.json"
_RULES_VERSION = 1
_NOT_A_LIST = "so no rule is checked: restore it, or write it anew from the personal account with `erudition lint --accept-rules`"
_NO_LIST = (f"rules: {RULES_BASELINE} isn't there, so every rule without a check counts as new; "
            "the personal account accepts those of now with `erudition lint --accept-rules`")
_OWN_FILE = "own file "
_READ, _NONE, _HELD, _BROKEN = "read", "none", "held", "broken"
_ACCOUNTS = "accounts"
_ABOUT_RULES = "Rule lines without a check that the personal account accepted with `erudition lint --accept-rules`, by digest."

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp", ".avif", ".tif", ".tiff"}
_WIKILINK_RE = re.compile(r"(!?)\[\[([^\[\]\n]+?)\]\]")
_TARGET_END_RE = re.compile(r"[)>]")
_AFTER_ANGLE_RE = re.compile(r">(?:\s++\"[^\"]*+\")?\)")
_INLINE_CODE_RE = re.compile(r"`+[^`\n]*`+")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_HEADING_LINE_RE = re.compile(r"(#{1,6})\s+(.*)")
_FENCE_RE = FENCE_RE
_OPEN_TASK_RE = re.compile(r"^\s*[-*+]\s+\[ \]")
_SOURCE_RE = re.compile(r"\((?P<source>[^()]+)\)(?:\s+\^(?P<id>[A-Za-z0-9-]+))?\s*$")
_PROVENANCE_RE = re.compile(r"\((?:stated|adopted)\s+\d{4}-\d{2}-\d{2}\)")
_RUN_RE = re.compile(r"[^\W_]+")
_ASCII_RUN_RE = re.compile(r"[a-z0-9]+")
_RULE_WORD_RE = re.compile(r"(?<![^\W_])(?:must|never|always|do[\s*_]+not|don['\u2019]t)(?![^\W_])", re.IGNORECASE)
_CHECK_RE = re.compile(r"(?<![^\W_])(?:enforced[*_]*:[\s*_`'\"(\[./~]*[^\W_]|prose\s+only(?![^\W_]))", re.IGNORECASE)
_LIST_ITEM_RE = re.compile(r"(?:[-*+]|\d{1,9}[.)])(?:\s|$)")
_RULER_RE = re.compile(r"(?:[-*_=]\s*){3,}")
_DIGEST_RE = re.compile(r"[0-9a-f]{16}")
_ABSOLUTE_RE = re.compile(r"^(?:[A-Za-z]:[\\/]|[\\/]|~)")

Found = Iterator[tuple[str, str, str]]


@dataclass(frozen=True)
class Finding:
    """One lint result. `level` is "error", "warn", or "info" for what an
    account can't be told. `ident` is what makes
    two runs' findings "the same" at Stop (default: the message); size
    findings use their level, so a file that grows a little doesn't count
    as new each turn. `shown` is what a message says for the path, where
    that isn't the path itself; no state keeps it."""

    level: str
    path: str
    rule: str
    message: str
    ident: str = ""
    shown: str = ""

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.path, self.rule, self.ident or self.message)

    @property
    def keys(self) -> frozenset[tuple[str, str, str]]:
        """A key for each line of `ident`: a finding that tells of several
        things is new when one of them is."""
        path, rule, said = self.key
        return frozenset((path, rule, part) for part in said.split("\n"))

    def __str__(self) -> str:
        return f"{self.level} {self.shown or self.path}: {self.rule} {self.message}"


@dataclass
class Note:
    """One parsed note. `prose`: lines outside fenced code, inline code
    blanked, with their line index. `headings`: (line index, level, title).
    `links`: (is embed, raw target)."""

    rel: str
    text: str
    size: int
    frontmatter: dict
    prose: list[tuple[int, str]] = field(default_factory=list)
    headings: list[tuple[int, int, str]] = field(default_factory=list)
    links: list[tuple[bool, str]] = field(default_factory=list)
    md_embeds: list[str] = field(default_factory=list)

    @property
    def lines(self) -> list[str]:
        return self.text.split("\n")

    def section(self, title: str, level: int = 2) -> list[tuple[int, str]]:
        """Prose lines under a heading, up to the next heading of the same or
        a higher level. Empty when the heading is missing."""
        return section_lines(self.prose, self.headings, title, level)


@dataclass
class VaultScan:
    """`files`: every file's vault-relative path and mtime. `notes`: every
    .md file but the `unread`, which are there and couldn't be read. Those
    have the mtime 0.0, so that the next Stop takes them for changed.
    `unlisted`: the folders nobody could look into."""

    files: dict[str, float]
    notes: dict[str, Note]
    resolver: "Resolver"
    unread: tuple[str, ...] = field(default=(), kw_only=True)
    unlisted: tuple[str, ...] = field(default=(), kw_only=True)


def parse_frontmatter(text: str) -> tuple[dict, int]:
    """A small YAML subset: `key: value`, inline `[a, b]` lists, block lists
    and one level of nested mapping. Returns (data, index of the first body
    line); ({}, 0) when there is no frontmatter."""
    lines = text.split("\n")
    if lines[0].strip() != "---":
        return {}, 0
    end = next((i for i in range(1, len(lines)) if lines[i].strip() in ("---", "...")), None)
    if end is None:
        return {}, 0
    data: dict = {}
    key = None
    for raw in lines[1:end]:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        nested = raw[0] in " \t"
        if nested and key is None:
            continue
        if nested and (stripped.startswith("- ") or stripped == "-"):
            if not isinstance(data[key], list):
                data[key] = []
            data[key].append(_unquote(stripped[1:].strip()))
            continue
        name, colon, value = (part.strip() for part in stripped.partition(":"))
        if not colon:
            continue
        if nested:
            if not isinstance(data[key], dict):
                data[key] = {}
            data[key][name] = _unquote(value)
        elif value.startswith("[") and value.endswith("]"):
            key, data[name] = name, [_unquote(v.strip()) for v in value[1:-1].split(",") if v.strip()]
        else:
            key, data[name] = name, _unquote(value)
    return data, end + 1


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def parse_note(rel: str, text: str, size: int) -> Note:
    frontmatter, body_start = parse_frontmatter(text)
    note = Note(rel=rel, text=text, size=size, frontmatter=frontmatter)
    in_fence = None
    for index, line in enumerate(text.split("\n")):
        fence = _FENCE_RE.match(line) if "```" in line or "~~~" in line else None
        if fence and in_fence in (None, fence[1]):
            in_fence = None if in_fence else fence[1]
            continue
        if in_fence:
            continue
        prose = _INLINE_CODE_RE.sub(lambda m: " " * len(m.group(0)), line) if "`" in line else line
        note.prose.append((index, prose))
        heading = _HEADING_LINE_RE.match(prose) if prose.startswith("#") and index >= body_start else None
        if heading:
            note.headings.append((index, len(heading[1]), heading[2].rstrip().rstrip("#").rstrip()))
        if "[[" in prose:
            note.links += [(bang == "!", target) for bang, target in _WIKILINK_RE.findall(prose)]
        if "](" in prose:
            note.md_embeds += _md_embeds(prose)
    return note


def _md_embeds(line: str) -> list[str]:
    """The targets of the line's `![text](target "title")` images, in time
    that grows with its length. The text ends at the first `]`, the target at
    the first `)` or `>`, or before a title. An image that doesn't end there
    leaves none to a later one that would end at the same place."""
    found: list[str] = []
    start, target_end, unended = 0, -1, -1
    while (close := line.find("](", start)) >= 0:
        text, target = line.rfind("]", start, close) + 1, close + 2
        is_image = line.find("![", max(text, start), close) >= 0
        start = target - 1
        if not is_image:
            continue
        if target_end < target:
            ends = _TARGET_END_RE.search(line, target)
            target_end = ends.start() if ends else len(line)
        if target_end == unended:
            continue
        image = line[target] == "<" and _md_target(line, target + 1, target_end) if target < len(line) else None
        image = image or _md_target(line, target, target_end)
        if image:
            found.append(image[0])
            start = image[1]
        else:
            unended = target_end
    return found


def _md_target(line: str, start: int, end: int) -> tuple[str, int] | None:
    """The target that starts at `start`, whose first `)` or `>` is at `end`,
    and where its image ends."""
    quote = line.find('"', start + 2, end)
    while quote >= 0:
        close = line.find('"', quote + 1)
        if line[quote - 1].isspace() and close >= 0 and line.startswith(")", close + 1):
            return line[start:quote].rstrip() or line[start], close + 2
        quote = line.find('"', quote + 1, end)
    if end <= start:
        return None
    if line.startswith(")", end):
        return line[start:end], end + 1
    after = _AFTER_ANGLE_RE.match(line, end)
    return (line[start:end], after.end()) if after else None


def section_lines(
    prose: list[tuple[int, str]], headings: list[tuple[int, int, str]], title: str, level: int = 2
) -> list[tuple[int, str]]:
    start = next((i for i, lvl, t in headings if lvl == level and t == title), None)
    if start is None:
        return []
    end = next((i for i, lvl, _ in headings if i > start and lvl <= level), None)
    return [(i, line) for i, line in prose if i > start and (end is None or i < end)]


def link_target(raw: str) -> str:
    """The note or file part of a wikilink: alias, heading and block ref dropped."""
    target = raw.split("|", 1)[0].rstrip("\\")
    return target.split("#", 1)[0].strip()


class Resolver:
    """Obsidian-style link resolution over every file in the vault."""

    def __init__(self, paths):
        self._paths: dict[str, str] = {}
        self._names: dict[str, list[str]] = {}
        for path in sorted(paths):
            lower = path.lower()
            self._paths[lower] = path
            self._names.setdefault(lower.rsplit("/", 1)[-1], []).append(path)

    def resolve(self, target: str) -> str | None:
        found = self.matches(target)
        return found[0] if found else None

    def matches(self, target: str) -> list[str]:
        """Every file `target` could mean, sorted: `resolve` picks the first,
        and more than one marks an ambiguous basename."""
        lower = self._key(target)
        if not lower:
            return []
        for candidate in (lower, lower + ".md"):
            if "/" in candidate:
                if candidate in self._paths:
                    return [self._paths[candidate]]
                suffix = "/" + candidate
                found = [path for path_lower, path in self._paths.items() if path_lower.endswith(suffix)]
                if found:
                    return found
            elif candidate in self._names:
                return list(self._names[candidate])
        return []

    def resolve_among(self, target: str, may_read: Callable[[str], bool]) -> str | None:
        """What `resolve` finds when the files `may_read` refuses aren't there."""
        name = self._key(target).rsplit("/", 1)[-1]
        named = [path for form in (name, name + ".md") for path in self._names.get(form, ())]
        return Resolver(filter(may_read, named)).resolve(target)

    @staticmethod
    def _key(target: str) -> str:
        target = unquote(target.replace("\\", "/")).strip()
        while target.startswith(("./", "/")):
            target = target[2:] if target.startswith("./") else target[1:]
        return target.lower()


def is_junction(path: str) -> bool:
    """Whether a folder is a junction, Windows' other link to a folder. A
    folder that a cloud drive keeps is marked much like one, and is none."""
    if sys.platform != "win32":
        return False
    try:
        # platform: `os.path.islink` and `os.walk` take a junction for a plain folder in every Python, and `os.path.isjunction` came with 3.12.
        return os.lstat(path).st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT
    except (OSError, ValueError):
        return False


def names_by_folder(vault: Path, enters: Callable[[str], bool] = lambda folder: True,
                    misses: Callable[[str], object] = lambda folder: None) -> Iterator[tuple[str, str, list[str]]]:
    """Each folder a walk of the vault goes into, as (vault-relative path
    with a `/` at its end, "" for the vault; full path; the names of its
    files), all in name order. No walk goes into a dot folder or through a
    link, which can lead in a circle, nor where `enters` says no. `misses`
    is told of a folder that is there and can't be listed."""
    def unlisted(exc: OSError) -> None:
        if not isinstance(exc, FileNotFoundError):
            misses(Path(exc.filename or vault).relative_to(vault).as_posix())

    for dirpath, dirnames, filenames in os.walk(vault, onerror=unlisted):
        rel = Path(dirpath).relative_to(vault).as_posix()
        folder = "" if rel == "." else f"{rel}/"
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and enters(f"{folder}{d}")
                             and not is_junction(os.path.join(dirpath, d)))
        yield folder, dirpath, sorted(filenames)


def _walk(vault: Path, reach: Reach, misses: Callable[[str], object] = lambda folder: None) -> Iterator[tuple[str, str, os.stat_result | None]]:
    """Every file of `names_by_folder` that the run may read and that is
    there, as (vault-relative path, full path, stat). The stat is None for
    one whose folder names it and lets nobody look at it."""
    for folder, dirpath, names in names_by_folder(vault, reach.enters, misses):
        for name in names:
            if not reach.sees(f"{folder}{name}"):
                continue
            full = os.path.join(dirpath, name)
            found: os.stat_result | None = None
            try:
                found = os.stat(full)
            except PermissionError:
                pass
            except OSError:
                continue
            yield f"{folder}{name}", full, found


def file_mtimes(vault: Path, reach: Reach | None = None) -> dict[str, float]:
    """Every file's mtime, skipping dot folders: a stat-only walk."""
    return {rel: found.st_mtime for rel, _, found in _walk(Path(vault), reach or Reach()) if found}


def scan_vault(vault: Path, reach: Reach | None = None) -> VaultScan:
    """Read every file in the vault once, skipping dot folders. With an
    account's `reach` what it may not read is neither opened nor in the scan.
    Notes that another program holds are waited for all together, for
    `_HELD_WITHIN` seconds. A note's time is looked at right before it is
    read and again after: one that was written meanwhile has the time 0.0,
    so that this Stop and the next take it for changed."""
    files: dict[str, float] = {}
    notes: dict[str, Note] = {}
    left: dict[str, Path] = {}
    unread: set[str] = set()
    unlisted: list[str] = []
    for rel, full, found in _walk(Path(vault), reach or Reach(), unlisted.append):
        is_a_note = rel.endswith(".md")
        if found or is_a_note:
            files[rel] = found.st_mtime if found else 0.0
        if found and is_a_note:
            left[rel] = Path(full)
        elif is_a_note:
            unread.add(rel)

    def read_what_is_left() -> None:
        for rel, path in [*left.items()]:
            try:
                found = path.stat()
                text = path.read_text(encoding="utf-8", errors="replace")
                after = path.stat()
                is_same = (found.st_mtime_ns, found.st_size) == (after.st_mtime_ns, after.st_size)
                files[rel] = found.st_mtime if is_same else 0.0
                notes[rel] = parse_note(rel, text, found.st_size)
            except PermissionError:
                continue
            except (FileNotFoundError, NotADirectoryError):
                del files[rel]
            except OSError:
                unread.add(rel)
            del left[rel]
        if left:
            raise PermissionError

    try:
        read_what_is_left()
    except PermissionError:
        with contextlib.suppress(PermissionError):
            _retrying(read_what_is_left, Path(vault), within=_HELD_WITHIN)
        unread.update(left)
        notes = {rel: notes[rel] for rel in files if rel in notes}
    files.update(dict.fromkeys(unread, 0.0))
    return VaultScan(files=files, notes=notes, resolver=Resolver(files), unread=tuple(sorted(unread)), unlisted=tuple(unlisted))


def child_folders(scan: VaultScan, root: str, depth: int) -> list[str]:
    """Folders under `root` that hold files, as paths relative to it, from
    one to `depth` levels down; sorted, so a parent comes before its children."""
    root = root.strip("/")
    base = root.count("/") + 1
    found: set[str] = set()
    for rel in scan.files:
        if rel.startswith(root + "/"):
            parts = rel.split("/")[base:-1]
            found.update("/".join(parts[:level]) for level in range(1, min(depth, len(parts)) + 1))
    return sorted(found)


def _under(rel: str, folder: str) -> bool:
    folder = folder.strip("/")
    return bool(folder) and (rel == folder or rel.startswith(folder + "/"))


def _is_authored(rel: str, interface: Interface) -> bool:
    """Neither rendered nor in the archive."""
    rendered = {interface.render.current, interface.render.dashboard, interface.render.installed}
    return not (_under(rel, interface.folders.archive) or rel in rendered)


def is_linted(rel: str, interface: Interface) -> bool:
    return _is_authored(rel, interface) and not interface.is_exempt(rel)


def note_type(note: Note, interface: Interface) -> tuple[str | None, str | None]:
    """(expected type from the location, effective type to check against).
    A note not migrated yet (declared type differs) has no effective type:
    L1 warns once and the type's rules wait."""
    expected = interface.type_for(note.rel)
    declared = note.frontmatter.get("type")
    if expected and declared != expected:
        return expected, None
    return expected, declared if declared in interface.types else None


@dataclass(frozen=True)
class TermsRead:
    """What was read of a run's files of client terms. `said` is what the
    command says of them. `broken` has a finding for each that no waiting
    mends. `found` says what became of each file, by the digest of whose it
    is, and of the list of accounts (`_ACCOUNTS`): `_READ`; `_NONE`, not there
    or without a term; `_HELD`, not to be read just now; or `_BROKEN`."""

    texts: tuple[str, ...] = field(default=(), repr=False)
    said: tuple[str, ...] = ()
    broken: tuple[Finding, ...] = ()
    found: dict[str, str] = field(default_factory=dict)

    @property
    def is_held(self) -> bool:
        return _HELD in self.found.values()

    @property
    def is_whole(self) -> bool:
        """Without it nobody knows what the rule would find."""
        return not (self.broken or self.is_held)

    def became_of(self, which: str) -> str:
        """Of a file that this run didn't come across, too: it may be one of an
        account that couldn't be read."""
        is_known = self.found.get(_digest(_ACCOUNTS)) not in (_HELD, _BROKEN)
        return self.found.get(which, _NONE if is_known else _HELD)


def _of_its_own_file(path: str, rule: str, message: str, which: str = "", shown: str = "") -> Finding:
    """An error about a file that a rule reads for itself, which no waiting
    mends. Two runs know it by `which` file it is and why."""
    return Finding("error", path, rule, message, f"{_OWN_FILE}{_digest(which)} {_digest(message)}", shown)


@dataclass(frozen=True)
class TermFile:
    """An account's `CLIENT_TERMS`: None on a machine without the account.
    `whose` is how the personal account is told of it, and "" in a run for
    the account itself. One with a professional zone `has_clients`."""

    path: Path | None
    whose: str
    has_clients: bool


@dataclass(frozen=True)
class TermFiles:
    """Where a run looks for client terms. `accounts` is what became of the
    file that names the approved accounts (`TermsRead.found`): while it is
    `_HELD` or `_BROKEN` there may be more."""

    files: tuple[TermFile, ...] = ()
    accounts: str = _READ

    @classmethod
    def of(cls, vault: Path, view: AccountView | None) -> TermFiles:
        """The file of the run's own account alone, or, for the personal one,
        that of every account whose config folder is on this machine."""
        from erudition import access

        lock = view.table if view else access.load_lock(vault)
        table = lock if isinstance(lock, access.AccessTable) else access.AccessTable()
        files = []
        for name in [view.account] if view else table.accounts:
            folder = access.account_config_dir(table, name, host_key())
            has_clients = any(table.zones[grant.zone].kind == "professional" for grant in table.accounts[name].grants)
            if view or folder and os.path.isdir(folder):
                files.append(TermFile(folder and folder / CLIENT_TERMS, "" if view else f" for {name}", has_clients))
        if isinstance(lock, access.AccessTable):
            return cls(tuple(files))
        return cls(tuple(files), _NONE if lock.kind == "missing" else _HELD if lock.transient else _BROKEN)

    def stamp(self) -> str:
        """Another one when a file changed, without a word of whose or what it
        holds. "" when there is none."""
        found: list[tuple[object, ...]] = [(self.accounts,)] if self.accounts in (_HELD, _BROKEN) else []
        for number, file in enumerate(self.files):
            with contextlib.suppress(OSError, ValueError):
                looked = os.lstat(file.path or "")
                found.append((number, looked.st_size, looked.st_mtime_ns, looked.st_mode, looked.st_nlink, _may_not_read(Path(file.path or ""))))
        return _digest(repr(found)) if found else ""

    def read(self) -> TermsRead:
        """All that are held by another program share one wait."""
        from erudition import access

        texts: list[str] = []
        said: list[str] = []
        broken: list[Finding] = []
        found, ends = {_digest(_ACCOUNTS): self.accounts}, time.monotonic() + _HELD_WITHIN
        why = "the approved accounts can't be read, so only the personal account's client terms are looked for"
        if self.accounts == _HELD:
            said.append(f"client terms: {why}")
        elif self.accounts == _BROKEN:
            broken.append(_of_its_own_file(access.LOCK_PATH, "L17", why, _ACCOUNTS))
        for file in self.files:
            which = _digest(file.whose)
            try:
                text = _terms_text(file.path, ends - time.monotonic()) if file.path else ""
            except _NotRead as exc:
                broken.append(_of_its_own_file(CLIENT_TERMS, "L17", f"{exc}, {_NOT_USED}", file.whose, f"{CLIENT_TERMS}{file.whose}"))
                found[which] = _BROKEN
            except (OSError, ValueError):
                said.append(f"client terms: {CLIENT_TERMS}{file.whose} can't be read just now, so it isn't used")
                found[which] = _HELD
            else:
                texts.append(text)
                found[which] = _READ if _RUN_RE.search(text) else _NONE
                if file.has_clients and found[which] == _NONE:
                    said.append(f"client terms: none on this machine{file.whose}")
        return TermsRead(tuple(texts), tuple(said), tuple(broken), found)


class _NotRead(Exception):
    """Why a file of client terms can't be read, however long one waits, and
    without a word of what it holds."""


def _may_not_read(path: Path) -> bool:
    """Whether a file is there that this user has no right to read, which
    looks like one that another program holds."""
    if sys.platform != "win32":
        return os.path.exists(path) and not os.access(path, os.R_OK)
    # platform: Windows' os.access asks for the read-only flag alone, and open() names no winerror: 5 is a right, 32 a holder.
    import _winapi

    shared_by_all, access_denied = 7, 5
    try:
        _winapi.CloseHandle(_winapi.CreateFile(str(path), _winapi.GENERIC_READ, shared_by_all, 0, _winapi.OPEN_EXISTING, 0, 0))
    except OSError as exc:
        return exc.winerror == access_denied and os.path.isfile(path)
    return False


def _terms_text(path: Path, within: float) -> str:
    """A file of client terms, "" when it isn't there. An account can write in
    its config folder, and what its lint finds would tell what a link there
    leads to: a file is read only when it is no link and has no second name.
    Raises `OSError` for one that may be read soon."""

    def looked_at() -> tuple[int, ...]:
        found = os.lstat(path)
        if not stat.S_ISREG(found.st_mode) or found.st_nlink > 1:
            raise _NotRead("is a link or no file")
        if found.st_size > _LARGEST_TERMS:
            raise _NotRead(f"is larger than {_LARGEST_TERMS // 1_000_000} MB")
        return found.st_dev, found.st_ino, found.st_size, found.st_mtime_ns, found.st_ctime_ns

    def read() -> bytes:
        before, data = looked_at(), path.read_bytes()
        if looked_at() != before:
            raise PermissionError
        return data

    try:
        text = _retrying(read, path, within).decode("utf-8-sig")
    except (FileNotFoundError, NotADirectoryError):
        return ""
    except UnicodeDecodeError:
        text = "\0"
    except PermissionError:
        if _may_not_read(path):
            raise _NotRead("can't be read") from None
        raise
    if "\0" in text:
        raise _NotRead("isn't UTF-8 text")
    return text


class ClientTerms:
    """The words L17 looks for: each line of `texts` that has a letter or a
    digit, but for the names `but`. They are compared as `folded` has them,
    and any white space is as good as any other, and between two words as good
    as dashes and low lines on one line. A word ends where no letter, digit or
    mark follows. Nothing an instance gives out holds a term.

    A note is read in two steps, since most hold no term: `_candidates` looks
    for one word of each term, and only a term whose word is there is looked
    for as a whole."""

    def __init__(self, texts: Iterable[str] = (), but: Iterable[str] = ()) -> None:
        lines = (" ".join(line.split()) for text in texts for line in folded(text).splitlines())
        names: dict[str, list[str]] = {}
        for name in map(folded, but):
            names.setdefault(_BETWEEN_WORDS_RE.sub(" ", name), []).append(name)
        terms = {line for line in lines if _RUN_RE.search(line)}
        for term in [term for term in terms if names and _BETWEEN_WORDS_RE.sub(" ", term) in names]:
            if any(map(_pattern(term).fullmatch, names[_BETWEEN_WORDS_RE.sub(" ", term)])):
                terms.remove(term)
        runs = {term: _ASCII_RUN_RE.findall(term) for term in terms}
        common = Counter(run for found in runs.values() for run in found)
        self._by_word: dict[bytes, list[str]] = {}
        self._by_letters: dict[str, list[str]] = {}
        for term in sorted(terms):
            if word := _anchor(term, runs[term], common):
                self._by_word.setdefault(word.encode(), []).append(term)
            else:
                self._by_letters.setdefault(_RUN_RE.findall(term)[0], []).append(term)
        self._words = frozenset(self._by_word)
        self._letters = frozenset(char for found in self._by_letters.values() for term in found for char in term if not char.isascii())
        used = frozenset(b"abcdefghijklmnopqrstuvwxyz").union(*self._words)
        self._table = bytes(low if (low := ord(chr(byte).lower())) in used else 32 for byte in range(128)) + b" " * 128
        self._ended = {word: re.compile(re.escape(word) + rb"(?![a-z0-9])") for word in self._words if len(self._words) <= _FEW_WORDS}
        self._patterns: dict[str, re.Pattern[str]] = {}

    def __bool__(self) -> bool:
        return bool(self._by_word or self._by_letters)

    def _candidates(self, data: bytes, letters: set[str]) -> list[str]:
        """The terms that what `_spelled_out` made of a text may hold, every
        one that it does among them."""
        found: set[str] = set()
        if not self._letters.isdisjoint(letters):
            found.update(*(self._by_letters[run] for run in self._by_letters.keys() & {*_RUN_RE.findall(_small(data))}))
        words: Iterable[bytes] = ()
        if self._ended:
            data = data.lower()
            words = [word for word, ended in self._ended.items() if word in data and ended.search(data)]
        elif self._words:
            words = self._words.intersection(data.translate(self._table).split())
        found.update(*(self._by_word[word] for word in words))
        return sorted(found)

    def _spans(self, whole: str, term: str) -> Iterator[tuple[int, int]]:
        """Where the term stands as a whole word in a `folded` text."""
        pattern = self._patterns.get(term)
        if pattern is None:
            pattern = self._patterns[term] = _pattern(term)
        found = pattern.search(whole)
        while found:
            start, end = found.span()
            is_inside = (start > 0 and _in_word(whole[start]) and _in_word(whole[start - 1])
                         or end < len(whole) and _in_word(whole[end - 1]) and _in_word(whole[end]))
            if not is_inside:
                yield start, end
            found = pattern.search(whole, start + 1 if is_inside else end)

    def lines(self, text: str) -> tuple[dict[int, str], bool]:
        """The first `_MOST_TERM_LINES` lines that hold a term, by number, each
        `masked`, and whether there are more. A text's head often has them all."""
        if not self:
            return {}, False
        data, letters = _spelled_out(text)
        terms = self._candidates(data, letters)
        held: dict[int, list[tuple[int, int]]] = {}
        whole = ""
        for end in (data.find(b"\n", _HEAD) + 1, len(data)) if terms else ():
            whole = _small(data[:end])
            held = self._held(whole, terms)
            if len(held) > _MOST_TERM_LINES:
                break
        told = {whole.count("\n", 0, start) + 1: _without(whole, start, held[start]) for start in sorted(held)[:_MOST_TERM_LINES]}
        return told, len(held) > _MOST_TERM_LINES

    def _held(self, whole: str, terms: list[str]) -> dict[int, list[tuple[int, int]]]:
        """The terms' places by the start of their line, for the first lines
        that have one: one more of them than are told."""
        held: dict[int, list[tuple[int, int]]] = {}
        for term in terms:
            for start, end in self._spans(whole, term):
                line = whole.rfind("\n", 0, start) + 1
                if len(held) > _MOST_TERM_LINES and line > max(held):
                    break
                held.setdefault(line, []).append((start, end))
                if len(held) > _MOST_TERM_LINES + 1:
                    del held[max(held)]
        return held

    def masked(self, value: Any) -> Any:
        """What a note says, for a message: `***` for each term in a text, and
        in the texts of a list or a table."""
        if isinstance(value, list):
            return [self.masked(item) for item in value]
        if isinstance(value, dict):
            return {self.masked(key): self.masked(item) for key, item in value.items()}
        terms = self._candidates(*_spelled_out(value)) if self and isinstance(value, str) else []
        if not terms:
            return value
        starts = [0, *(i for i, char in enumerate(value) if i and not _is_mark(char)), len(value)]
        letters = [folded(value[start:end]) for start, end in zip(starts, starts[1:], strict=False)]
        place = [i for i, letter in enumerate(letters) for _ in letter]
        whole, is_hidden = "".join(letters), [False] * len(letters)
        for term in terms:
            for start, end in self._spans(whole, term):
                first, last = place[start], place[end - 1]
                is_hidden[first : last + 1] = [True] * (last + 1 - first)
        shown = ("***" if hides else value[starts[i] : starts[i + 1]]
                 for i, hides in enumerate(is_hidden) if not (hides and i and is_hidden[i - 1]))
        return "".join(shown)


def _spelled_out(text: str) -> tuple[bytes, set[str]]:
    """A text as `folded` has it, in bytes, but for the case of its ASCII
    letters, and the other characters in it. It takes a third of the time for
    a note, whose few characters outside ASCII are replaced one by one. Accents
    that stand by themselves can change places with one another, so a text with
    one is left to `folded`."""
    data = text.encode("utf-8", "surrogatepass")
    if text.isascii():
        return data, set()
    forms = {char: folded(char) for char in {*data.translate(None, _ASCII).decode("utf-8", "surrogatepass")}}
    if any(unicodedata.combining(char) or unicodedata.combining(form[0]) for char, form in forms.items()):
        data = folded(text).encode("utf-8", "surrogatepass")
    else:
        for char, form in forms.items():
            if form != char:
                data = data.replace(char.encode("utf-8", "surrogatepass"), form.encode("utf-8", "surrogatepass"))
    return data, {*"".join(forms.values())}


def _small(data: bytes) -> str:
    return data.lower().decode("utf-8", "surrogatepass")


def _anchor(term: str, runs: list[str], common: Counter[str]) -> str:
    """The word a note is searched for before it is searched for the term: of
    the term's ASCII runs the one fewest terms have. "" for a term in other
    letters that has no such run, or only short ones, which many names share."""
    shortest = 1 if term.isascii() else _SHORTEST_ANCHOR
    return min((run for run in runs if len(run) >= shortest), key=lambda run: (common[run], -len(run), run), default="")


def _pattern(term: str) -> re.Pattern[str]:
    """How a term can be written. No sign that a gap can take stands at its
    ends, so a long row of dashes is gone through once."""
    first, *rest = term.split()
    said, before = re.escape(first), first
    for word in rest:
        has_a_sign = before[-1] in "-_" or word[0] in "-_"
        said, before = f"{said}{_BLANKS if has_a_sign else _BLANKS_OR_DASHES}{re.escape(word)}", word
    return re.compile(f"{said}(?![a-z0-9])" if term[-1].isascii() and term[-1].isalnum() else said)


def _is_mark(char: str) -> bool:
    return unicodedata.category(char)[0] == "M"


def _in_word(char: str) -> bool:
    return char.isalnum() or _is_mark(char)


def _without(whole: str, line: int, places: list[tuple[int, int]]) -> str:
    """The line that starts at `line`, with `***` for what the places cover."""
    end = whole.find("\n", line)
    said, at = "", line
    for start, stop in sorted(places):
        if stop > at:
            said, at = f"{said}{whole[at : max(start, at)]}***", stop
    return said + whole[at : end if end >= 0 else len(whole)]


@dataclass(frozen=True)
class Reach:
    """What a run may look at. Without a `projects_root` no repo is looked
    into, and a repo is judged by its path before it is looked for.
    `may_read_note` says which of the vault's files the run knows of; None is
    the personal account, which knows them all. `entries` are the folders and
    files that hold what an account may read: a walk goes nowhere else.
    `term_files` are the run's own files of client terms, `rule_places` the
    folders and files that hold rules for agents."""

    projects_root: str | None = None
    may_read_repo: Callable[[Path], bool] = lambda repo: True
    may_read_note: Callable[[str], bool] | None = None
    entries: tuple[str, ...] = ()
    term_files: TermFiles = TermFiles()
    rule_places: tuple[str, ...] = ()

    @classmethod
    def of(cls, vault: Vault, view: AccountView | None = None) -> Reach:
        """This machine's repos and the vault's notes, as far as the account
        may read them; None is the personal one. A repo's zone is asked for
        without the hints that tell a personal repo from one of nobody's:
        they walk the whole vault, and the account may read neither."""
        root = (vault.manifest.current_host()[1] or {}).get("projects_root")
        term_files, setup = TermFiles.of(vault.path, view), vault.manifest.bootstrap
        if view is None:
            templates = [setup.claude_md_import, *(account.claude_md for account in vault.manifest.access.accounts.values())]
            return cls(root, term_files=term_files, rule_places=_places(setup.skills_dir, *templates))
        from erudition import access, denyrules

        @cache
        def may_read_repo(repo: Path) -> bool:
            zone = access.repo_zone(view.table, repo, denyrules.origin_of(repo), Path(root or ""))
            return zone is not None and view.table.accounts[view.account].allows(zone, "read")

        def may_read_note(rel: str) -> bool:
            return access.normalise(rel) == rel and view.may(rel, "read")

        reach = cls(root, may_read_repo, may_read_note, view.zone_notes("read"), term_files)
        places = _places(setup.skills_dir, view.table.accounts[view.account].claude_md)
        return dataclasses.replace(reach, rule_places=tuple(filter(reach.enters, places)))

    @property
    def is_partial(self) -> bool:
        """Whether the vault may hold notes that this run isn't told of."""
        return self.may_read_note is not None

    def sees(self, rel: str) -> bool:
        return self.may_read_note is None or self.may_read_note(rel)

    def enters(self, folder: str) -> bool:
        return any(path_under(entry, folder) for entry in self.entries) or self.sees(folder)


def _places(*declared: str | None) -> tuple[str, ...]:
    from erudition import access

    return tuple(dict.fromkeys(place for rel in declared if rel and (place := access.normalise(rel))))


@dataclass(frozen=True)
class RulesRead:
    """The skills and templates among the files of a run, and the digests of
    the lines in them that the personal account accepted without a check.
    Without `is_shown` the run may not read that list. `broken` has a finding
    when no waiting mends it, `is_held` when it couldn't be read just now."""

    files: tuple[str, ...] = ()
    accepted: frozenset[str] = frozenset()
    is_shown: bool = True
    broken: tuple[Finding, ...] = ()
    is_held: bool = False
    is_missing: bool = False

    @property
    def is_whole(self) -> bool:
        return not (self.broken or self.is_held)

    def hint(self, told: Iterable[Finding]) -> list[str]:
        """How the rules that a vault always had are accepted, once some are told of."""
        return [_NO_LIST] if self.is_missing and any(finding.rule == "L18" for finding in told) else []

    @classmethod
    def of(cls, vault: Path, scan: VaultScan, interface: Interface, reach: Reach) -> RulesRead:
        files = tuple(rel for rel in scan.files if rel.endswith(".md") and _is_authored(rel, interface)
                      and any(path_under(rel, place) for place in reach.rule_places))
        if not files or not reach.sees(RULES_BASELINE):
            return cls(files, is_shown=not files)
        path = Path(vault) / RULES_BASELINE

        def broken(why: str) -> RulesRead:
            return cls(files, broken=(_of_its_own_file(RULES_BASELINE, "L18", f"{why}, {_NOT_A_LIST}"),))

        if path.is_dir():
            return broken("is a folder")
        try:
            listed = json.loads(_retrying(path.read_bytes, path, _HELD_WITHIN))
        except (FileNotFoundError, NotADirectoryError):
            return cls(files, is_missing=True)
        except OSError:
            return broken("can't be read") if _may_not_read(path) else cls(files, is_held=True)
        except (ValueError, RecursionError):
            listed = None
        accepted = listed.get("accepted") if isinstance(listed, dict) and listed.get("version") == _RULES_VERSION else None
        if not isinstance(accepted, list) or not all(isinstance(line, str) and _DIGEST_RE.fullmatch(line) for line in accepted):
            return broken("is no list of accepted rules")
        return cls(files, frozenset(accepted))


@dataclass(frozen=True)
class Seen:
    """All that a rule is given: the notes and files the run may read, what
    the vault declares, and the repos the run may look into. What a note the
    run can't see could decide is asked here (`is_surely_unlinked`,
    `is_surely_no_account`), and the answer is the same whether there is such
    a note. `of` makes one, and nothing in it leads back to the vault. What a
    message quotes of a note goes through `quoted` or `short`."""

    scan: VaultScan
    interface: Interface
    reach: Reach
    terms: ClientTerms
    terms_read: TermsRead
    rules: RulesRead

    @classmethod
    def of(cls, vault: Path, interface: Interface, reach: Reach) -> Seen:
        if reach.is_partial:
            interface = dataclasses.replace(interface, accounts=None, path=Path(interface.path.name))
        scan, read = scan_vault(vault, reach), reach.term_files.read()
        terms = ClientTerms(read.texts, _project_names(scan, interface))
        return cls(scan, interface, reach, terms, read, RulesRead.of(vault, scan, interface, reach))

    @property
    def unjudged(self) -> tuple[str, ...]:
        """The rules whose own file couldn't be read."""
        return (*(() if self.terms_read.is_whole else ("L17",)), *(() if self.rules.is_whole else ("L18",)))

    @property
    def broken(self) -> tuple[Finding, ...]:
        """What is wrong with the files that rules read for themselves."""
        return (*self.terms_read.broken, *self.rules.broken)

    def may_be_broken_still(self, finding: Finding) -> bool:
        """Whether nobody could look just now if what an earlier run said of
        a rule's own file is over."""
        which = finding.ident.removeprefix(_OWN_FILE).split(" ")[0]
        return self.rules.is_held if finding.rule == "L18" else self.terms_read.became_of(which) == _HELD

    def quoted(self, value: Any) -> Any:
        return self.terms.masked(value)

    def short(self, raw: str) -> str:
        return _short(self.quoted(raw))

    @cached_property
    def authored(self) -> list[str]:
        """The notes somebody wrote and works with: neither rendered nor in
        the archive. Those that are exempt from the note types' rules are
        among them."""
        return [rel for rel in self.scan.notes if _is_authored(rel, self.interface)]

    @cached_property
    def masked_paths(self) -> dict[str, str]:
        """How a message names each of these notes, `***` for a term. Those
        that read alike then are numbered in the order of their paths,
        whatever was found in them and also while one is held: a number is
        the same as long as the notes are."""
        masked = {rel: self.quoted(rel) for rel in sorted(self.scan.files) if rel.endswith(".md") and _is_authored(rel, self.interface)}
        alike, numbers = Counter(masked.values()), Counter[str]()
        for rel, shown in masked.items():
            if alike[shown] > 1:
                numbers[shown] += 1
                masked[rel] = f"{shown} ({numbers[shown]})"
        return masked

    @cached_property
    def types(self) -> dict[str, tuple[str | None, str | None]]:
        """Each linted note's `note_type`."""
        return {rel: note_type(self.scan.notes[rel], self.interface) for rel in self.authored if not self.interface.is_exempt(rel)}

    def spec(self, note: Note) -> NoteType | None:
        effective = self.types[note.rel][1]
        return self.interface.types[effective] if effective else None

    @cached_property
    def _linked(self) -> set[str | None]:
        return _linked(self.scan)

    def is_surely_unlinked(self, rel: str) -> bool:
        """Whether no other note links or embeds a file. Never sure for an
        account, as a note it can't see may, nor when a note couldn't be read."""
        return not (self.reach.is_partial or self.scan.unread or self.scan.unlisted) and rel not in self._linked

    def is_surely_no_account(self, name: str) -> bool:
        """Whether the manifest declares no work account of this name. An
        account isn't told which others there are, only what can't be one."""
        from erudition import access

        if self.reach.is_partial:
            return name in {access.PERSONAL, *access.RESERVED_ACCOUNT_IDS} or access._NAME.fullmatch(name) is None
        return self.interface.accounts is not None and name not in self.interface.accounts


def lint_vault(vault: Path, interface: Interface, reach: Reach | None = None) -> list[Finding]:
    return lint_seen(Seen.of(vault, interface, reach or Reach()))


def lint_seen(seen: Seen) -> list[Finding]:
    """The findings of every rule. The command and the Stop both get them
    here, for the personal account and for a work account. Those of L18 come
    in the order of their lines."""
    findings = [finding for rule in VAULT_RULES for finding in rule(seen)]
    for rel in seen.types:
        found = (finding for rule in NOTE_RULES for finding in rule(seen.scan.notes[rel], seen))
        findings += [Finding(level, rel, rule, message) for level, rule, message in found]
    return sorted(findings, key=lambda f: (f.path, f.rule, "" if f.rule == "L18" else f.message))


def _links(note: Note, seen: Seen) -> Found:
    """L7. An account isn't told whether a target it can't see is there."""
    level, said = ("info", "can't be checked from this account") if seen.reach.is_partial else ("warn", "points at no note")
    told = set()
    for embed, raw in note.links:
        target = link_target(raw)
        if target and target not in told and seen.scan.resolver.resolve(target) is None:
            yield level, "L7", f"{'embed' if embed else 'link'} [[{seen.quoted(target)}]] {said}"
        told.add(target)


def _unused_resource(note: Note, seen: Seen) -> Found:
    if seen.types[note.rel][1] == "resource" and seen.is_surely_unlinked(note.rel):
        yield "warn", "L8", "no note links to this resource"


def _open_items(note: Note, seen: Seen) -> Found:
    now = section_lines(note.section("Objectives"), note.headings, "Now", level=3)
    count = sum(1 for _, line in now if _OPEN_TASK_RE.match(line))
    if count > 5:
        yield "warn", "L12", f"### Now has {count} open items (keep it to about 5)"


def _inputs(note: Note, seen: Seen) -> Found:
    """L16. Whether a repo or a note is there is said only of one the run
    may read, and only of a repo on this machine."""
    block = inputs.block(note)
    if block.is_misplaced:
        yield "warn", "L16", "`### Inputs` is not directly under `## Links`: not read there"
    for item in block.items:
        said, declared = seen.short(item.said), item.input
        if declared is None:
            yield "warn", "L16", f"an input starts with `always:` or `when <words>:`: {said}"
            continue
        if not declared.targets:
            yield "warn", "L16", f"this input names no note or file: {said}"
        if declared.label != "always" and not declared.words and not item.phrases:
            yield "warn", "L16", f"`when` without a word matches nothing: {said}"
        for phrase in item.phrases:
            yield "warn", "L16", f"`{seen.short(phrase)}` matches nothing: write single words, separated by commas"
        for path in item.unusable:
            yield "warn", "L16", f"{seen.short(path)} can't be used: write a path from the repo's top, without spaces"
    found = [item.input for item in block.items if item.input]
    if len(found) > _MAX_INPUTS:
        yield "warn", "L16", f"{len(found)} inputs (keep it to {_MAX_INPUTS})"
    targets = [target for declared in found for target in declared.targets]
    for target in targets:
        if target.kind == "note" and target.heading:
            linked = seen.scan.notes.get(seen.scan.resolver.resolve(target.path) or "")
            if linked and not inputs.holds_heading(linked.text, target.heading):
                yield "warn", "L16", f"{seen.short(target.said)}: the note has no such heading"
    in_repo = [target for target in targets if target.kind == "repo"]
    repo = _repo_of(note, seen.reach) if in_repo else None
    if repo is not None:
        for target in in_repo:
            yield from _repo_file(target, repo, seen.short(target.said))


def _repo_of(note: Note, reach: Reach) -> Path | None:
    """The folder the note's `repo:` names, when the run may read it and it
    is on this machine. One that can't be looked at is not there."""
    from erudition import roadmap

    named = note.frontmatter.get("repo")
    if not isinstance(named, str):
        return None
    repo = roadmap.repo_folder(named, reach.projects_root)
    try:
        return repo if repo is not None and reach.may_read_repo(repo) and repo.is_dir() else None
    except OSError:
        return None


def _repo_file(target: inputs.Target, repo: Path, said: str) -> Found:
    path = inputs.versioned(target.path, repo)
    if path is None:
        yield "warn", "L16", f"{said} names no file in the repo"
    elif target.heading and path.lower().endswith(".md"):
        try:
            text = (repo / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        if not inputs.holds_heading(text, target.heading):
            yield "warn", "L16", f"{said}: the file has no such heading"


def _touched_by(note: Note, seen: Seen) -> Found:
    value = note.frontmatter.get("touched_by")
    for name in value if isinstance(value, list) else [value] if isinstance(value, str) and value else []:
        if seen.is_surely_no_account(name):
            yield "error", "L15", f"touched_by names {seen.quoted(name)!r}, an account the manifest doesn't declare"


def _frontmatter(note: Note, seen: Seen) -> Found:
    frontmatter, expected, spec = note.frontmatter, seen.types[note.rel][0], seen.spec(note)
    declared = frontmatter.get("type")
    if expected and declared != expected:
        what = f"type is {seen.quoted(declared)!r}" if declared else "no type"
        yield "warn", "L1", f"{what}; this location holds {expected!r} notes"
    if spec is None:
        return
    for name in spec.required:
        if name not in frontmatter:
            yield "error", "L1", f"frontmatter has no {name!r} ({spec.name})"
    for name, allowed in spec.enums.items():
        if name in frontmatter and frontmatter[name] not in allowed:
            yield "error", "L1", f"{name} is {seen.quoted(frontmatter[name])!r}; expected one of {', '.join(allowed)}"
    repo = frontmatter.get("repo")
    if isinstance(repo, str) and _ABSOLUTE_RE.match(repo) and "://" not in repo:
        yield "warn", "L1", f"repo is an absolute path ({seen.quoted(repo)}); use the folder name"


def _sections(note: Note, seen: Seen) -> Found:
    spec = seen.spec(note)
    if spec is None:
        return
    actual = [title for _, level, title in note.headings if level == 2]
    required = [t for t in actual if t in spec.sections]
    present = [t for t in spec.sections if t in actual]
    missing = [t for t in spec.sections if t not in actual]
    if missing:
        yield "warn", "L2", f"missing section(s): {', '.join(missing)}"
    if required != present:
        yield "warn", "L2", f"sections out of order: {', '.join(required)} (expected {', '.join(present)})"
    if present:
        last_required = max(i for i, t in enumerate(actual) if t in spec.sections)
        known = (*spec.sections, *spec.optional_sections, *([PENDING] if _is_daily(note, seen) else []))
        extras = [t for t in actual[:last_required] if t not in known]
        if extras:
            yield "warn", "L2", f"unexpected section(s) before {actual[last_required]}: {', '.join(seen.quoted(extras))}"


def size_kind(note: Note, interface: Interface) -> str | None:
    """Which tier a file is measured against: a memory-folder kind, a
    `CLAUDE.md`, or its note type; None when it isn't measured."""
    rel = note.rel
    memory = interface.folders.memory.strip("/")
    if _under(rel, memory):
        if rel == interface.folders.threads:
            return None
        return "MEMORY.md" if rel == f"{memory}/MEMORY.md" else "memory"
    if not is_linted(rel, interface):
        return None
    if PurePosixPath(rel).name == "CLAUDE.md":
        return "CLAUDE.md"
    return note_type(note, interface)[1]


def size_findings(scan: VaultScan, interface: Interface) -> list[Finding]:
    """L3 for every measured file."""
    out = []
    for note in scan.notes.values():
        kind = size_kind(note, interface)
        tier = interface.tier_for(kind) if kind else None
        if tier is None:
            continue
        kb = note.size / 1024
        for level, name, limit in (("error", "action", tier.action), ("warn", "caution", tier.caution)):
            if kb > limit:
                message = f"{kb:.1f} KB is past the {kind} {name} size ({limit:g} KB)"
                out.append(Finding(level, note.rel, "L3", message, ident=name))
                break
    return out


def _short(raw: str) -> str:
    return raw if len(raw) <= 60 else raw[:57] + "..."


def _allowed_tag(raw: str, interface: Interface) -> re.Match[str] | None:
    """The line's trailing `(source)` tag when the interface allows it."""
    match = _SOURCE_RE.search(raw)
    return match if match and interface.log.allows(match["source"].strip()) else None


def _tag_account(seen: Seen, tag: re.Match[str], short: str) -> Found:
    """L15 for a source tag the interface allows: its account, when it has
    one, must be declared."""
    account = split_source(tag["source"])[1]
    if account and seen.is_surely_no_account(account):
        yield "error", "L15", f"Log tag names {seen.quoted(account)!r}, an account the manifest doesn't declare: {short}"


def _is_daily(note: Note, seen: Seen) -> bool:
    return seen.types[note.rel][1] == "daily" or seen.interface.daily_date(note.rel) is not None


def _daily(note: Note, seen: Seen) -> Found:
    if _is_daily(note, seen):
        yield from _log_lines(note, seen)
        yield from _pending_lines(note, seen)


def _log_lines(note: Note, seen: Seen) -> Found:
    for index, line in note.section("Log"):
        if not line.strip() or line[0] in " \t" or line.strip() == "-":
            continue
        raw = note.lines[index].rstrip()
        short = seen.short(raw)
        if not raw.startswith("- [["):
            yield "warn", "L4", f"Log line doesn't start with '- [[': {short}"
        tag = _allowed_tag(raw, seen.interface)
        if not tag:
            yield "warn", "L5", f"Log line has no source tag: {short}"
            continue
        if tag["source"].startswith("auto:") and not tag["id"]:
            yield "warn", "L5", f"automated Log line has no ^id: {short}"
        yield from _tag_account(seen, tag, short)


def _pending_lines(note: Note, seen: Seen) -> Found:
    from erudition import pending

    for index, _prose in note.section(pending.PENDING):
        raw = note.lines[index].strip()
        tag = _allowed_tag(raw, seen.interface)
        if tag:
            yield from _tag_account(seen, tag, seen.short(raw))
        if raw and not pending.pending_id(raw):
            yield "warn", "L14", f"pending line list_pending can't see (no ^id): {seen.short(raw)}"


def _linked(scan: VaultScan) -> set[str | None]:
    """Every file some other note links or embeds."""
    resolve = scan.resolver.resolve
    linked: set[str | None] = set()
    for rel, note in scan.notes.items():
        targets = [resolve(link_target(raw)) for _, raw in note.links]
        targets += [resolve(raw) or resolve(raw.rsplit("/", 1)[-1]) for raw in note.md_embeds]
        linked.update(target for target in targets if target != rel)
    return linked


def _duplicate_names(seen: Seen) -> list[Finding]:
    """L6. A note that couldn't be read has a name too."""
    by_name: dict[str, list[str]] = {}
    for rel in seen.scan.files:
        name = rel.rsplit("/", 1)[-1].lower()
        if rel.endswith(".md") and name != "readme.md" and is_linted(rel, seen.interface):
            by_name.setdefault(name, []).append(rel)
    return [
        Finding("error", rel, "L6", f"shares its name with {', '.join(p for p in paths if p != rel)}")
        for paths in by_name.values()
        if len(paths) > 1
        for rel in paths
    ]


def _attachments(seen: Seen) -> Iterator[Finding]:
    folder = seen.interface.folders.attachments
    for rel in seen.scan.files:
        if not _under(rel, folder) or not is_linted(rel, seen.interface):
            continue
        if PurePosixPath(rel).suffix.lower() not in _IMAGE_SUFFIXES:
            yield Finding("warn", rel, "L9", f"not an image; {folder}/ holds images only")
        elif seen.is_surely_unlinked(rel):
            yield Finding("warn", rel, "L9", "no note embeds this image")


def _memories(seen: Seen) -> Iterator[Finding]:
    """L10 and L11, for exempt notes too: a vault exempts its memory folder
    from the rules for notes."""
    for rel, note in seen.scan.notes.items():
        yield from (Finding(level, rel, rule, message) for level, rule, message in _memory(note, seen))


def _memory(note: Note, seen: Seen) -> Found:
    interface = seen.interface
    rel, folder, threads = note.rel, interface.folders.memory, interface.folders.threads
    if not _under(rel, folder) and rel != threads:
        return
    body = [line for line in note.lines[parse_frontmatter(note.text)[1] :] if line.strip()]
    if rel == threads:
        if len(body) > 5:
            yield "warn", "L11", f"{len(body)} lines; keep open threads to 5"
    elif rel == f"{folder.strip('/')}/MEMORY.md":
        if len(body) > 8:
            yield "warn", "L10", f"{len(body)} lines; keep the memory index to 8"
    else:
        if interface.memory.require_provenance and not _PROVENANCE_RE.search("\n".join(body)):
            yield "warn", "L10", "no rule carries a (stated YYYY-MM-DD) or (adopted YYYY-MM-DD) tag"
        meta = note.frontmatter.get("metadata")
        value = note.frontmatter.get("type") or (meta.get("type") if isinstance(meta, dict) else None)
        if interface.memory.types and value not in interface.memory.types:
            yield "warn", "L10", f"memory type is {seen.quoted(value)!r}; expected one of {', '.join(interface.memory.types)}"


def _project_folders(seen: Seen) -> Iterator[Finding]:
    """L13. A folder an account may read only a part of can have a note that
    isn't the account's to see, so nothing is said of it."""
    root, whose = seen.interface.folders.projects.strip("/"), " this account can read" if seen.reach.is_partial else ""
    for name in child_folders(seen.scan, root, depth=1):
        folder = f"{root}/{name}"
        if f"{folder}/{name}.md" not in seen.scan.files and is_linted(folder, seen.interface) and seen.reach.sees(folder):
            yield Finding("warn", folder + "/", "L13", f"project folder has no {name}.md{whose}")


def _project_names(scan: VaultScan, interface: Interface) -> Iterator[str]:
    """The folders in the projects folder, and those in them that hold a
    project note of their own name."""
    root = interface.folders.projects.strip("/")
    for folder in child_folders(scan, root, depth=2):
        name = folder.rsplit("/", 1)[-1]
        if name == folder or f"{root}/{folder}/{name}.md" in scan.files:
            yield name


def _client_terms(seen: Seen) -> Iterator[Finding]:
    """L17, one finding a note, exempt ones too: a vault exempts its inbox and
    its templates from the rules for notes. It is the same as long as the same
    lines hold a term, wherever in the note they are."""
    names = {rel: rel.rsplit("/", 1)[-1].removesuffix(".md") for rel in seen.authored} if seen.terms else {}
    is_in_a_name = bool(seen.terms.lines("\n".join(names.values()))[0])
    for rel, name in names.items():
        lines, has_more = seen.terms.lines(seen.scan.notes[rel].text)
        in_name = is_in_a_name and bool(seen.terms.lines(name)[0])
        if lines or in_name:
            ident = "\n".join([*(["its name"] if in_name else []), *(_digest(line) for line in lines.values())])
            said = _places_said(in_name, [*map(str, lines)], has_more)
            shown = seen.quoted(rel)
            yield Finding("error", rel, "L17", f"{said} a client term", ident, shown if shown == rel else seen.masked_paths[rel])


def _digest(line: str) -> str:
    return hashlib.sha256(line.strip().encode("utf-8", "surrogatepass")).hexdigest()[:16]


def _places_said(in_name: bool, lines: list[str], has_more: bool) -> str:
    """That a note's name, lines of it, or both hold something."""
    if not lines:
        return "its name holds"
    *first, last = [*lines, "more"] if has_more else lines
    said = f"lines {', '.join(first)} and {last}" if first else f"line {last}"
    return f"its name and {said} hold" if in_name else f"{said} hold{'' if first else 's'}"


@dataclass(frozen=True)
class _Rule:
    """A line that says a rule and names no check: its number, the first word
    in it that says so, and the digest it is accepted by."""

    number: int
    word: str
    digest: str


def _paragraphs(note: Note) -> Iterator[list[tuple[int, str, str]]]:
    """The note's prose in parts, as (line index, line, line with its inline
    code), without the marks of a quote: a paragraph or an item of a list
    each, and a heading, a row of a table and a ruler by itself. What stands
    further in than an item's mark is the item's, after an empty line too: in
    the same quote, and a quote of its own when that stands further in. A
    fence ends a part."""
    part: list[tuple[int, str, str]] = []
    lines, is_alone, is_cut, last = note.lines, False, False, -1
    item: list[int] = []
    for index, line in note.prose:
        said, written = line.lstrip("> \t"), lines[index].lstrip("> \t")
        is_cut, last = is_cut or index > last + 1, index
        if not written.strip():
            continue
        margins = [len(margin.expandtabs(4)) for margin in line[: len(line) - len(said)].split(">")]
        was_alone, is_alone = is_alone, bool(said.startswith("|") or _HEADING_LINE_RE.match(said) or _RULER_RE.fullmatch(said))
        is_item = _LIST_ITEM_RE.match(said) is not None
        is_after_a_gap = bool(part) and index > part[-1][0] + 1
        is_the_items = 0 < len(item) <= len(margins) and margins[len(item) - 1] > item[-1]
        if part and (was_alone or is_alone or is_item or is_cut or is_after_a_gap and not is_the_items):
            yield part
            part = []
        if not part:
            item = margins if is_item else []
        is_cut = False
        part.append((index, said, written))
    if part:
        yield part


def _rules_without_a_check(note: Note) -> Iterator[_Rule]:
    """At most one for a line. A check is named in the same paragraph or list
    item, in inline code too, where no word makes a rule."""
    lines = note.lines
    for part in _paragraphs(note):
        said, at, end = "\n".join(line for _, line, _ in part), 0, 0
        first: dict[int, str] = {}
        for found in _RULE_WORD_RE.finditer(said):
            at, end = at + said.count("\n", end, found.start()), found.start()
            first.setdefault(part[at][0], found[0])
        if first and not _CHECK_RE.search("\n".join(written for _, _, written in part)):
            for index, word in first.items():
                spelled = " ".join(re.split(r"[\s*_]+", word.lower().replace("\u2019", "'")))
                yield _Rule(index + 1, spelled, _digest(lines[index]))


def _unchecked_rules(seen: Seen) -> Iterator[Finding]:
    """L18, for exempt files too: a vault exempts its skills from the rules
    for notes. Without the list every such line counts as new."""
    level, said = ("warn", "") if seen.rules.is_shown else ("info", "; whether it is new can't be checked from this account")
    for rel in seen.rules.files if seen.rules.is_whole else ():
        for rule in _rules_without_a_check(seen.scan.notes[rel]) if rel in seen.scan.notes else ():
            if rule.digest not in seen.rules.accepted:
                message = f"line {rule.number} says {rule.word}, and names no check (`enforced: <what>`) or `prose only`{said}"
                yield Finding(level, rel, "L18", message, rule.digest)


def _sizes(seen: Seen) -> list[Finding]:
    return size_findings(seen.scan, seen.interface)


VAULT_RULES: tuple[Callable[[Seen], Iterable[Finding]], ...] = (
    _sizes, _memories, _duplicate_names, _attachments, _project_folders, _client_terms, _unchecked_rules)
NOTE_RULES: tuple[Callable[[Note, Seen], Found], ...] = (
    _frontmatter, _touched_by, _sections, _daily, _links, _unused_resource, _open_items, _inputs)
"""Asked of each note that is linted, exempt and archived ones left out."""


def counts(findings: list[Finding]) -> tuple[int, int, int]:
    """(errors, warnings, what couldn't be told)."""
    errors, warnings = (sum(1 for f in findings if f.level == level) for level in ("error", "warn"))
    return errors, warnings, len(findings) - errors - warnings


def count_text(errors: int, warnings: int, infos: int = 0) -> str:
    text = f"{errors} error{'s' if errors != 1 else ''}, {warnings} warning{'s' if warnings != 1 else ''}"
    return f"{text}, {infos} info" if infos else text


_ASK_OTHER_NOTES = ("L8", "L9", "L16")


def _state_path(vault: Path, state_name: str | None) -> Path:
    return Path(vault) / f".erudition/{state_name or 'lint'}.json"


def _state_version(state_name: str | None) -> int:
    """An account's state has a version of its own since v21, when its Stop
    stopped looking at the whole vault. One from before holds what hidden
    notes decided: it isn't read, and the next Stop writes it anew."""
    return _STATE_VERSION if state_name is None else _ACCOUNT_STATE_VERSION


def read_state(vault: Path, state_name: str | None = None) -> dict | None:
    """The last run's result, None where there is none. What isn't a finding
    is left out of it: the next Stop writes the file anew."""
    data = read_json(_state_path(vault, state_name))
    findings, waiting, awaited = data.get("findings", []), data.get("waiting"), data.get("awaited")
    if data.get("version") != _state_version(state_name) or not isinstance(findings, list) or not isinstance(data.get("mtimes", {}), dict):
        return None
    waiting = {rule: [rel for rel in files if isinstance(rel, str)]
               for rule, files in waiting.items() if isinstance(files, list)} if isinstance(waiting, dict) else {}
    awaited = [which for which in awaited if isinstance(which, str)] if isinstance(awaited, list) else []
    return {**data, "findings": [found for found in findings if _is_finding(found)], "waiting": waiting, "awaited": awaited}


def _is_finding(found: object) -> bool:
    if not isinstance(found, dict) or not all(isinstance(value, str) for value in found.values()):
        return False
    fields = {each.name for each in dataclasses.fields(Finding)} - {"shown"}
    return fields - {"ident"} <= found.keys() <= fields


def write_state(
    vault: Path, findings: list[Finding], mtimes: dict[str, float], state_name: str | None = None, terms: str = "",
    waiting: dict[str, list[str]] | None = None, awaited: Iterable[str] = (),
) -> None:
    """`terms` is the `_stamp` the findings go with, `_HELD` for one that the
    next Stop is not to take for its own. `waiting` has the files that changed
    while a rule couldn't be asked, `awaited` the digests of the files of
    terms that L17 waits for."""
    errors, warnings, _ = counts(findings)
    data = {
        "version": _state_version(state_name),
        "errors": errors,
        "warnings": warnings,
        "findings": [{name: value for name, value in dataclasses.asdict(f).items() if name != "shown"} for f in findings],
        "mtimes": mtimes,
        "terms": terms,
        "waiting": waiting or {},
        "awaited": [*awaited],
    }
    write_atomic(vault, _state_path(vault, state_name), json.dumps(data, indent=1))


def _stamp(vault: Path, reach: Reach) -> str:
    """Another one when a file changed that a rule reads for itself and the
    vault's files don't show it. Of the list of accepted rules that is whether
    it may be read, or a folder in its place."""
    stamp = reach.term_files.stamp()
    if reach.sees(RULES_BASELINE):
        with contextlib.suppress(OSError):
            path = Path(vault) / RULES_BASELINE
            stamp = _digest(f"{stamp} {os.stat(path).st_mode} {_may_not_read(path)}")
    return stamp


def _wait_until_free(state: Path) -> None:
    """Wait for a state that another program holds, as long as its write
    would. Taken for none, it makes this run a first one, which tells nothing
    of what is new: so one that stays held is a PermissionError. One without
    the right to read it is none, since no waiting mends it."""
    if _may_not_read(state):
        return
    try:
        read_text(state)
    except PermissionError:
        raise
    except (OSError, ValueError):
        return


def stop_check(
    vault: Path, interface: Interface, only: tuple[str, ...] | None = None, state_name: str | None = None,
    reach: Reach | None = None, share: Callable[[VaultScan], object] = lambda scan: None,
) -> str | None:
    """Lint when something changed since the last run; return a message
    naming findings that are new in changed files, else None. The first run
    is a silent baseline, but for a rule whose own file can't be used.

    `only` (vault-relative folders) limits the changes watched, the findings
    kept and the state to those folders; `state_name` keeps that state in
    its own `.erudition/<state_name>.json`, apart from the vault's; `reach`
    is what the run may look at, the whole vault and no repo without it.
    `share` is given the vault as it was read, for whoever needs it next.
    While a note can't be read, what was found in it still stands, and so
    does what it may decide of the other files (`_ASK_OTHER_NOTES`), and what
    a rule found whose own file can't be read (`Seen.unjudged`). The files
    that changed count as changed at the next Stop too, which can judge
    them; not so after the first run, or that one would tell of old things.
    When no waiting mends a rule's own file (`Seen.broken`), that is told once
    and counted, an unchanged vault isn't read again, and what changed
    meanwhile waits for the rule, also while a broken file of terms is gone
    and no new one is there. A file of client terms that changed is a
    reason to lint and none to tell of a note that didn't. A rule of which
    nobody can say here whether it is new (L18 as `info`) is kept, not told."""

    def kept(rel: str) -> bool:
        return only is None or any(path_under(rel.rstrip("/"), folder.strip("/")) for folder in only)

    reach = reach or Reach()
    _wait_until_free(_state_path(vault, state_name))
    previous, stamp = read_state(vault, state_name), _stamp(vault, reach)
    has_these_terms = (previous or {}).get("terms", "") == stamp
    if (previous is not None and has_these_terms
            and previous.get("mtimes") == {k: v for k, v in file_mtimes(vault, reach).items() if kept(k)}):
        return None
    seen = Seen.of(vault, interface, reach)
    share(seen.scan)
    broken = [f for f in seen.broken if f.path != RULES_BASELINE or kept(f.path)]
    findings = [f for f in lint_seen(seen) if kept(f.path)]
    mtimes = {rel: mtime for rel, mtime in seen.scan.files.items() if kept(rel)}
    old_mtimes = (previous or {}).get("mtimes", {})
    changed = {rel for rel, mtime in mtimes.items() if old_mtimes.get(rel) != mtime}
    before = [Finding(**f) for f in (previous or {}).get("findings", [])]
    old_keys = {key for f in before for key in f.keys}
    told = {f.key for f in broken}
    broken += [f for f in before if f.ident.startswith(_OWN_FILE) and f.key not in told and seen.may_be_broken_still(f)]
    before = [f for f in before if not f.ident.startswith(_OWN_FILE)]
    if not has_these_terms:
        before = [dataclasses.replace(f, message=seen.quoted(f.message)) for f in before]
        old_keys.update(key for f in before for key in f.keys)
    unjudged = (*(_ASK_OTHER_NOTES if seen.scan.unread else ()), *seen.unjudged)
    if previous is not None and (seen.scan.unread or unjudged):
        known = {key for f in findings for key in f.keys}
        findings += [f for f in before if not f.keys <= known and f.path in mtimes
                     and (f.path in seen.scan.unread or f.rule in unjudged)]
    waited, terms_read = (previous or {}).get("waiting", {}), seen.terms_read
    were_awaited = {*(previous or {}).get("awaited", ())}
    awaited = sorted(which for which in {*were_awaited, *terms_read.found} if (became := terms_read.became_of(which)) in (_HELD, _BROKEN)
                     or became == _NONE and which in were_awaited)
    waiting = {rule: sorted(mtimes.keys() & {*waited.get(rule, ()), *(changed if rule in seen.unjudged else ())})
               for rule in {*seen.unjudged, *(["L17"] if awaited else [])} if previous is not None}
    if previous is not None and (seen.scan.unread or terms_read.is_held or seen.rules.is_held):
        mtimes.update(dict.fromkeys(changed, 0.0))
    write_state(vault, [*broken, *findings], mtimes, state_name, _HELD if terms_read.is_held else stamp, waiting, awaited)

    def is_asked(finding: Finding) -> bool:
        path = finding.path
        if path.endswith("/"):
            return any(rel.startswith(path) for rel in changed)
        return path in changed or path in waited.get(finding.rule, ())

    asked = [*broken, *(f for f in findings if previous is not None and is_asked(f))]
    new = [f for f in asked if not f.keys <= old_keys and (f.rule, f.level) != ("L18", "info")]
    if not new:
        return None
    lines = [str(f) for f in new[:_MAX_STOP_LINES]]
    if len(new) > _MAX_STOP_LINES:
        lines.append(f"+{len(new) - _MAX_STOP_LINES} more")
    lines += seen.rules.hint(new)
    noun = "finding" if len(new) == 1 else "findings"
    return f"Lint: {len(new)} new {noun} (erudition lint)\n" + "\n".join(lines)


_OFF = "Lint is off: the vault declares no note interface ([notes] interface in its manifest)."


def run(argv: list[str]) -> int:
    """`erudition lint [paths…] [--vault <dir>] [--scope <account>]`, and
    `erudition lint --accept-rules [--vault <dir>]`. Exit 1 when any error,
    or when this process may not run as that account."""
    import argparse

    from erudition import access
    from erudition.config import EruditionConfigError

    parser = argparse.ArgumentParser(prog="erudition lint", description="Check notes against the vault's interface.")
    parser.add_argument("paths", nargs="*", help="files or folders to report on (default: the whole vault)")
    parser.add_argument("--vault", help="the vault folder (default: the configured vault)")
    parser.add_argument("--scope", metavar="ACCOUNT", help="lint as this account: only what it may read")
    parser.add_argument("--accept-rules", action="store_true",
                        help=f"list the rules that name no check now in {RULES_BASELINE} and tell of new ones only (the personal account's)")
    args = parser.parse_args(argv)
    if args.accept_rules and args.paths:
        parser.error("--accept-rules takes no paths: it lists the rules of the whole vault")

    try:
        return _run_whole(args) if access.env_config_dir() is None and args.scope is None else _run_as(args)
    except access.AccessRefused as exc:
        print(f"Refused: {exc}.")
        return 1
    except _NotAFolder as exc:
        print(f"Not a folder: {exc}", file=sys.stderr)
    except EruditionConfigError as exc:
        print(f"⚠️ {exc}", file=sys.stderr)
    return 2


class _NotAFolder(Exception):
    """What `--vault` names is no folder."""


def _folder(given: str) -> Path:
    try:
        vault = Path(given).expanduser().resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise _NotAFolder(given) from exc
    if not os.path.isdir(vault):
        raise _NotAFolder(vault)
    return vault


def _ask(vault: Path) -> None:
    from erudition import access, cli

    if why := cli.why_not_opened(vault):
        raise access.AccessRefused(why)


def _run_whole(args: Namespace) -> int:
    """The personal account's run."""
    from erudition.config import from_working_folder
    from erudition.vault import Vault

    try:
        if args.vault:
            vault, manifest_path = _folder(args.vault), None
        else:
            config = from_working_folder()
            vault, manifest_path = config.vault_path, config.manifest_path
        _ask(vault)
        declared = Vault(vault, manifest_path or DEFAULT_MANIFEST_PATH)
        interface = declared.interface
    except (ManifestError, InterfaceError) as exc:
        print(f"⚠️ {exc}", file=sys.stderr)
        return 2
    if interface is None:
        print(_OFF)
        return 0

    seen, asked = Seen.of(vault, interface, Reach.of(declared)), [_vault_relative(vault, given) for given in args.paths]
    if args.accept_rules:
        return _accept_rules(vault, seen)
    return _report(seen, lambda rel: not asked or any(rel == path or _under(rel, path) for path in asked))


def _accept_rules(vault: Path, seen: Seen) -> int:
    """Write the list of the rules that name no check now. It holds no file's
    name and no text, and is the same on every machine with the same files."""
    files, path = seen.rules.files, vault / RULES_BASELINE
    unlisted = [folder for folder in seen.scan.unlisted
                if any(path_under(folder, place) or path_under(place, folder) for place in seen.reach.rule_places)]
    if not files and not unlisted:
        print("nothing to accept: the vault holds no skill and no CLAUDE.md template that its manifest names")
        return 0
    why_not = [f"{folder}/: couldn't be listed" for folder in unlisted]
    why_not += [f"{rel}: couldn't be read" for rel in files if rel not in seen.scan.notes]
    why_not += [f"{RULES_BASELINE} is a folder: move it away first"] if path.is_dir() else []
    accepted = sorted({rule.digest for rel in files if rel in seen.scan.notes for rule in _rules_without_a_check(seen.scan.notes[rel])})
    is_the_same = seen.rules.is_whole and not seen.rules.is_missing and seen.rules.accepted == {*accepted}
    if not (why_not or is_the_same):
        listed = {"about": _ABOUT_RULES, "version": _RULES_VERSION, "accepted": accepted}
        try:
            write_atomic(vault, path, json.dumps(listed, indent=1) + "\n", newline="\n")
        except OSError as exc:
            why_not = [f"{RULES_BASELINE}: couldn't be written ({exc.strerror})"]
    if why_not:
        print("\n".join([*why_not, "nothing is accepted"]))
        return 1
    print(f"accepted: {len(accepted)} rule line{'s' if len(accepted) != 1 else ''} without a check, listed in {RULES_BASELINE}")
    return 0


def _report(seen: Seen, wanted: Callable[[str], bool], summary: str | None = None) -> int:
    """Print what is found in the `wanted` paths, the `summary` and the
    counts; the exit code. A note that couldn't be read may hold an error,
    and so may any note when a file of client terms couldn't, so the run
    ends as with one."""
    unread, asks_for_rules = [rel for rel in seen.scan.unread if wanted(rel)], any(map(wanted, seen.rules.files))
    if seen.rules.is_held and asks_for_rules:
        unread.append(RULES_BASELINE)
    unlisted = [folder for folder in seen.scan.unlisted if wanted(folder)]
    findings = [finding for finding in seen.broken if finding.rule != "L18" or asks_for_rules]
    findings += [finding for finding in lint_seen(seen) if wanted(finding.path.rstrip("/"))]
    said = [*([summary] if summary else []), *seen.terms_read.said, *seen.rules.hint(findings)]
    for line in (*(f"{folder}/: couldn't be listed" for folder in unlisted), *(f"{rel}: couldn't be read" for rel in unread),
                 *findings, *said):
        print(line)
    errors, warnings, infos = counts(findings)
    print(count_text(errors, warnings, infos))
    return 1 if errors or unread or unlisted or seen.terms_read.is_held else 0


def _vault_relative(vault: Path, given: str) -> str:
    """A path given on the command line, relative to the vault: absolute or
    relative to the current folder when that lands inside the vault, else
    taken as vault-relative already."""
    path = Path(given).expanduser()
    try:
        return (path if path.is_absolute() else Path.cwd() / path).resolve().relative_to(vault).as_posix()
    except ValueError:
        return given.replace("\\", "/").strip("/")


def _run_as(args: Namespace) -> int:
    """A run by a process with a Claude config folder of its own, or with
    `--scope`. Raises AccessRefused when it may not run as that account."""
    from erudition import access, cli
    from erudition.config import from_machine
    from erudition.vault import Vault

    named, is_whole = cli.named_vault(args.vault), (args.scope or "").strip() in ("", access.PERSONAL)
    given = named[0] if named else None
    account = cli.account_here(named, cli.working_folders_vault() if is_whole and not named else ())
    is_personal = account.kind == "personal"
    if is_personal and is_whole:
        return _run_whole(args)
    if args.accept_rules:
        raise access.AccessRefused("only the personal account accepts rules, and for the whole vault")
    lock: AccessTable | LockProblem
    vault: Path | None
    if is_personal:
        vault = _folder(args.vault) if given else from_machine().vault_path
        _ask(vault)
        lock = access.load_lock(vault)
    else:
        own, lock, vault = _on_this_machine(given)
        if own.kind == "foreign" and is_whole and not given and isinstance(lock, access.LockProblem):
            raise access.AccessRefused(cli.NOBODY_SAYS)
        if own.kind == "personal":
            raise access.AccessRefused(f"the vault this would read knows this Claude account as {account.id}, not as the personal one")
        account = own
    name = access.run_as(account, args.scope, lock)
    assert name is not None and vault is not None and isinstance(lock, access.AccessTable)
    if given and not is_personal and not access.same_folder(given, vault):
        raise access.AccessRefused(f"{name} can lint this machine's vault only")
    try:
        declared = Vault(vault, DEFAULT_MANIFEST_PATH if given and is_personal else from_machine(vault).manifest_path)
        return _lint_as(access.AccountView(name, lock, declared.path), declared, args.paths)
    except Exception as exc:  # noqa: BLE001
        from erudition.hook_account import scoped_error

        print(f"⚠️ {scoped_error(exc, name, 'lint', vault)}", file=sys.stderr)
        return 2


def _on_this_machine(given: Path | None) -> tuple[Account, AccessTable | LockProblem, Path | None]:
    """What this machine's own vault calls an account that isn't personal
    everywhere (`cli.account_here`), with that vault's lock and the vault.
    Only on a machine without one is it the vault named with `--vault`; an
    `erudition.toml` in the working folder, which a session can write, never
    says it."""
    from erudition import access
    from erudition.config import configured_vault_path

    vault: Path | None = None
    lock: AccessTable | LockProblem = access.LockProblem("missing", "no vault")
    try:
        if vault := configured_vault_path() or given:
            lock = access.load_lock(vault)
            if vault.resolve(strict=True) != vault:
                raise ValueError(f"{vault} leads elsewhere now")
    except (OSError, RuntimeError, ValueError) as exc:
        lock = access.LockProblem("unreadable", str(exc))
    return access.current_account(Path("."), lock=lock), lock, vault


def _lint_as(view: AccountView, declared: Vault, paths: list[str]) -> int:
    """Lint the notes the account may read, or those of them that `paths`
    name. A path that names none gets one line, whatever the reason."""
    if declared.interface is None:
        print(_OFF)
        return 0
    seen = Seen.of(declared.path, declared.interface, Reach.of(declared, view))
    asked = [_named(declared.path, given) for given in paths]
    for given, named in zip(paths, asked, strict=True):
        if not any(_is_named(rel, named) for rel in seen.scan.files):
            print(f"{_on_one_line(given)}: not a note this account can lint")

    def wanted(rel: str) -> bool:
        return not paths or any(_is_named(rel, named) for named in asked)

    notes = sum(1 for rel in seen.scan.notes if wanted(rel))
    return _report(seen, wanted, f"as {view.account}: {notes} note{'s' if notes != 1 else ''}")


def _named(vault: Path, given: str) -> str | None:
    """The vault-relative path that a text on an account's command line
    spells ("" for the vault), None when it leads out of the vault. From the
    vault's own folder on only the text counts: following a link in it, or
    looking whether something is there, could tell of a file it can't see. A
    text longer than any path names nothing: each folder on the way is looked
    at, and that takes the square of the length."""
    from erudition import access

    if len(given) > _LONGEST_PATH:
        return None
    try:
        full = Path(os.path.abspath(Path(given).expanduser()))
        root = next((folder for folder in (*reversed(full.parents), full) if access.same_folder(folder, vault)), None)
    except (OSError, RuntimeError, ValueError):
        root = None
    return access.normalise(full.relative_to(root)) if root else access.normalise(given) or None


def _is_named(rel: str, named: str | None) -> bool:
    return named is not None and (not named or path_under(rel, named))


def _on_one_line(given: str) -> str:
    return "".join(char if char.isprintable() else char.encode("unicode_escape").decode() for char in given)
