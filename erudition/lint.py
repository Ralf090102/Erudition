"""`erudition lint`: check a vault's notes against its declared interface.

Lint reports and never fixes. It reads every file once (`scan_vault`), runs
the rules below, and returns findings as `level path: rule message`. The
archive folder, exempt paths and rendered files are never linted, though
links from the archive still count as links (an archived note can embed an
image or link a resource).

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

At Stop, `stop_check` lints the vault when any file changed since the last
run, keeps the result in `.erudition/lint.json`, and returns a message only
for findings that are new in files that changed.
"""

from __future__ import annotations

import dataclasses
import json
import os
import re
import stat
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING
from urllib.parse import unquote

from erudition import inputs, pending
from erudition.dailynote import read_json, write_atomic
from erudition.logline import split_source
from erudition.interface import Interface, InterfaceError, NoteType
from erudition.manifest import DEFAULT_MANIFEST_PATH, ManifestError, path_under

if TYPE_CHECKING:
    from erudition.access import AccountView
    from erudition.vault import Vault

_STATE_VERSION = 1
_MAX_STOP_LINES = 5
_MAX_INPUTS = 8

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp", ".avif", ".tif", ".tiff"}
_WIKILINK_RE = re.compile(r"(!?)\[\[([^\[\]\n]+?)\]\]")
_TARGET_END_RE = re.compile(r"[)>]")
_AFTER_ANGLE_RE = re.compile(r">(?:\s++\"[^\"]*+\")?\)")
_INLINE_CODE_RE = re.compile(r"`+[^`\n]*`+")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_HEADING_LINE_RE = re.compile(r"(#{1,6})\s+(.*)")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_OPEN_TASK_RE = re.compile(r"^\s*[-*+]\s+\[ \]")
_SOURCE_RE = re.compile(r"\((?P<source>[^()]+)\)(?:\s+\^(?P<id>[A-Za-z0-9-]+))?\s*$")
_PROVENANCE_RE = re.compile(r"\((?:stated|adopted)\s+\d{4}-\d{2}-\d{2}\)")
_ABSOLUTE_RE = re.compile(r"^(?:[A-Za-z]:[\\/]|[\\/]|~)")

Found = Iterator[tuple[str, str, str]]


@dataclass(frozen=True)
class Finding:
    """One lint result. `level` is "error" or "warn". `ident` is what makes
    two runs' findings "the same" at Stop (default: the message); size
    findings use their level, so a file that grows a little doesn't count
    as new each turn."""

    level: str
    path: str
    rule: str
    message: str
    ident: str = ""

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.path, self.rule, self.ident or self.message)

    def __str__(self) -> str:
        return f"{self.level} {self.path}: {self.rule} {self.message}"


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
    """`files`: every file's vault-relative path and mtime. `notes`: every .md file."""

    files: dict[str, float]
    notes: dict[str, Note]
    resolver: "Resolver"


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
        fence = _FENCE_RE.match(line)
        if fence and in_fence in (None, fence[1]):
            in_fence = None if in_fence else fence[1]
            continue
        if in_fence:
            continue
        prose = _INLINE_CODE_RE.sub(lambda m: " " * len(m.group(0)), line)
        note.prose.append((index, prose))
        heading = _HEADING_LINE_RE.match(prose) if index >= body_start else None
        if heading:
            note.headings.append((index, len(heading[1]), heading[2].rstrip().rstrip("#").rstrip()))
        note.links += [(bang == "!", target) for bang, target in _WIKILINK_RE.findall(prose)]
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


def names_by_folder(vault: Path) -> Iterator[tuple[str, str, list[str]]]:
    """Each folder a walk of the vault goes into, as (vault-relative path
    with a `/` at its end, "" for the vault; full path; the names of its
    files), all in name order. No walk goes into a dot folder or through a
    link, which can lead in a circle."""
    for dirpath, dirnames, filenames in os.walk(vault):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and not is_junction(os.path.join(dirpath, d)))
        rel = Path(dirpath).relative_to(vault).as_posix()
        yield "" if rel == "." else f"{rel}/", dirpath, sorted(filenames)


def _walk(vault: Path) -> Iterator[tuple[str, str, os.stat_result]]:
    """Every file of `names_by_folder` that can be looked at, as
    (vault-relative path, full path, stat)."""
    for folder, dirpath, names in names_by_folder(vault):
        for name in names:
            full = os.path.join(dirpath, name)
            try:
                found = os.stat(full)
            except OSError:
                continue
            yield f"{folder}{name}", full, found


def file_mtimes(vault: Path) -> dict[str, float]:
    """Every file's mtime, skipping dot folders: a stat-only walk."""
    return {rel: found.st_mtime for rel, _, found in _walk(Path(vault))}


def scan_vault(vault: Path) -> VaultScan:
    """Read every file in the vault once, skipping dot folders."""
    files: dict[str, float] = {}
    notes: dict[str, Note] = {}
    for rel, full, found in _walk(Path(vault)):
        files[rel] = found.st_mtime
        if rel.endswith(".md"):
            try:
                text = Path(full).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            notes[rel] = parse_note(rel, text, found.st_size)
    return VaultScan(files=files, notes=notes, resolver=Resolver(files))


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


def is_linted(rel: str, interface: Interface) -> bool:
    rendered = {interface.render.current, interface.render.dashboard, interface.render.installed}
    return not (_under(rel, interface.folders.archive) or interface.is_exempt(rel) or rel in rendered)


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
class Reach:
    """What a run may look at for L16 beyond the note itself. Without a
    `projects_root` no repo is looked into. A repo is judged by its path,
    before it is looked for, and a target the run may not read is not
    mentioned, whether or not it is there."""

    projects_root: str | None = None
    may_read_repo: Callable[[Path], bool] = lambda repo: True
    may_read_note: Callable[[str], bool] = lambda rel: True

    @classmethod
    def of(cls, vault: Vault, view: AccountView | None = None) -> Reach:
        """This machine's repos and the vault's notes, as far as the account
        may read them; None is the personal one."""
        root = (vault.manifest.current_host()[1] or {}).get("projects_root")
        if view is None:
            return cls(root)

        def may_read_repo(repo: Path) -> bool:
            from erudition import roadmap

            return roadmap._may_read(repo, Path(root or ""), vault.path, view)

        return cls(root, may_read_repo, lambda rel: view.may(rel, "read"))


def lint_vault(
    vault: Path, interface: Interface, scan: VaultScan | None = None, reach: Reach | None = None
) -> list[Finding]:
    scan, reach = scan or scan_vault(vault), reach or Reach()
    linked = _linked(scan)
    findings = size_findings(scan, interface)
    for rel, note in scan.notes.items():
        rules = [_memory(note, interface)]
        if is_linted(rel, interface):
            rules += [_note_rules(note, interface, scan.resolver, linked), _inputs(note, scan, reach)]
        findings += [Finding(level, rel, rule, message) for found in rules for level, rule, message in found]
    findings += _duplicate_names(scan, interface)
    findings += _attachments(scan, interface, linked)
    findings += _project_folders(scan, interface)
    return sorted(findings, key=lambda f: (f.path, f.rule, f.message))


def _note_rules(note: Note, interface: Interface, resolver: Resolver, linked: set[str | None]) -> Found:
    """The findings of one linted note, as (level, rule, message)."""
    expected, effective = note_type(note, interface)
    spec = interface.types[effective] if effective else None
    yield from _frontmatter(note, expected, spec)
    value = note.frontmatter.get("touched_by")
    for name in value if isinstance(value, list) else [value] if isinstance(value, str) and value else []:
        if _undeclared(interface, name):
            yield "error", "L15", f"touched_by names {name!r}, an account the manifest doesn't declare"
    if spec:
        yield from _sections(note, spec)
    if effective == "daily" or interface.daily_date(note.rel) is not None:
        yield from _log_lines(note, interface)
        yield from _pending_lines(note, interface)
    seen = set()
    for embed, raw in note.links:
        target = link_target(raw)
        if target and target not in seen and resolver.resolve(target) is None:
            yield "warn", "L7", f"{'embed' if embed else 'link'} [[{target}]] points at no note"
        seen.add(target)
    if effective == "resource" and note.rel not in linked:
        yield "warn", "L8", "no note links to this resource"
    now = section_lines(note.section("Objectives"), note.headings, "Now", level=3)
    count = sum(1 for _, line in now if _OPEN_TASK_RE.match(line))
    if count > 5:
        yield "warn", "L12", f"### Now has {count} open items (keep it to about 5)"


def _inputs(note: Note, scan: VaultScan, reach: Reach) -> Found:
    """L16. Whether a repo or a note is there is said only of one the run
    may read, and only of a repo on this machine."""
    block = inputs.block(note)
    if block.is_misplaced:
        yield "warn", "L16", "`### Inputs` is not directly under `## Links`: not read there"
    for item in block.items:
        said, declared = _short(item.said), item.input
        if declared is None:
            yield "warn", "L16", f"an input starts with `always:` or `when <words>:`: {said}"
            continue
        if not declared.targets:
            yield "warn", "L16", f"this input names no note or file: {said}"
        if declared.label != "always" and not declared.words and not item.phrases:
            yield "warn", "L16", f"`when` without a word matches nothing: {said}"
        for phrase in item.phrases:
            yield "warn", "L16", f"`{_short(phrase)}` matches nothing: write single words, separated by commas"
        for path in item.unusable:
            yield "warn", "L16", f"{_short(path)} can't be used: write a path from the repo's top, without spaces"
    found = [item.input for item in block.items if item.input]
    if len(found) > _MAX_INPUTS:
        yield "warn", "L16", f"{len(found)} inputs (keep it to {_MAX_INPUTS})"
    targets = [target for declared in found for target in declared.targets]
    for target in targets:
        if target.kind == "note" and target.heading:
            linked = scan.notes.get(scan.resolver.resolve_among(target.path, reach.may_read_note) or "")
            if linked and not inputs.holds_heading(linked.text, target.heading):
                yield "warn", "L16", f"{_short(target.said)}: the note has no such heading"
    in_repo = [target for target in targets if target.kind == "repo"]
    repo = _repo_of(note, reach) if in_repo else None
    if repo is not None:
        for target in in_repo:
            yield from _repo_file(target, repo)


def _repo_of(note: Note, reach: Reach) -> Path | None:
    """The folder the note's `repo:` names, when the run may read both and
    it is on this machine. One that can't be looked at is not there."""
    from erudition import roadmap

    named = note.frontmatter.get("repo")
    if not isinstance(named, str) or not reach.may_read_note(note.rel):
        return None
    repo = roadmap.repo_folder(named, reach.projects_root)
    try:
        return repo if repo is not None and reach.may_read_repo(repo) and repo.is_dir() else None
    except OSError:
        return None


def _repo_file(target: inputs.Target, repo: Path) -> Found:
    path = inputs.versioned(target.path, repo)
    if path is None:
        yield "warn", "L16", f"{_short(target.said)} names no file in the repo"
    elif target.heading and path.lower().endswith(".md"):
        try:
            text = (repo / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        if not inputs.holds_heading(text, target.heading):
            yield "warn", "L16", f"{_short(target.said)}: the file has no such heading"


def _undeclared(interface: Interface, account: str) -> bool:
    return interface.accounts is not None and account not in interface.accounts


def _frontmatter(note: Note, expected: str | None, spec: NoteType | None) -> Found:
    frontmatter = note.frontmatter
    declared = frontmatter.get("type")
    if expected and declared != expected:
        what = f"type is {declared!r}" if declared else "no type"
        yield "warn", "L1", f"{what}; this location holds {expected!r} notes"
    if spec is None:
        return
    for name in spec.required:
        if name not in frontmatter:
            yield "error", "L1", f"frontmatter has no {name!r} ({spec.name})"
    for name, allowed in spec.enums.items():
        if name in frontmatter and frontmatter[name] not in allowed:
            yield "error", "L1", f"{name} is {frontmatter[name]!r}; expected one of {', '.join(allowed)}"
    repo = frontmatter.get("repo")
    if isinstance(repo, str) and _ABSOLUTE_RE.match(repo) and "://" not in repo:
        yield "warn", "L1", f"repo is an absolute path ({repo}); use the folder name"


def _sections(note: Note, spec: NoteType) -> Found:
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
        extras = [t for t in actual[:last_required] if t not in spec.sections + spec.optional_sections]
        if extras:
            yield "warn", "L2", f"unexpected section(s) before {actual[last_required]}: {', '.join(extras)}"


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


def _tag_account(interface: Interface, tag: re.Match[str], short: str) -> Found:
    """L15 for a source tag the interface allows: its account, when it has
    one, must be declared."""
    account = split_source(tag["source"])[1]
    if account and _undeclared(interface, account):
        yield "error", "L15", f"Log tag names {account!r}, an account the manifest doesn't declare: {short}"


def _log_lines(note: Note, interface: Interface) -> Found:
    for index, line in note.section("Log"):
        if not line.strip() or line[0] in " \t" or line.strip() == "-":
            continue
        raw = note.lines[index].rstrip()
        short = _short(raw)
        if not raw.startswith("- [["):
            yield "warn", "L4", f"Log line doesn't start with '- [[': {short}"
        tag = _allowed_tag(raw, interface)
        if not tag:
            yield "warn", "L5", f"Log line has no source tag: {short}"
            continue
        if tag["source"].startswith("auto:") and not tag["id"]:
            yield "warn", "L5", f"automated Log line has no ^id: {short}"
        yield from _tag_account(interface, tag, short)


def _pending_lines(note: Note, interface: Interface) -> Found:
    for index, _prose in note.section(pending.PENDING):
        raw = note.lines[index].strip()
        tag = _allowed_tag(raw, interface)
        if tag:
            yield from _tag_account(interface, tag, _short(raw))
        if raw and not pending.pending_id(raw):
            yield "warn", "L14", f"pending line list_pending can't see (no ^id): {_short(raw)}"


def _linked(scan: VaultScan) -> set[str | None]:
    """Every file some other note links or embeds."""
    resolve = scan.resolver.resolve
    linked: set[str | None] = set()
    for rel, note in scan.notes.items():
        targets = [resolve(link_target(raw)) for _, raw in note.links]
        targets += [resolve(raw) or resolve(raw.rsplit("/", 1)[-1]) for raw in note.md_embeds]
        linked.update(target for target in targets if target != rel)
    return linked


def _duplicate_names(scan: VaultScan, interface: Interface) -> list[Finding]:
    by_name: dict[str, list[str]] = {}
    for rel in scan.notes:
        name = rel.rsplit("/", 1)[-1].lower()
        if name != "readme.md" and is_linted(rel, interface):
            by_name.setdefault(name, []).append(rel)
    return [
        Finding("error", rel, "L6", f"shares its name with {', '.join(p for p in paths if p != rel)}")
        for paths in by_name.values()
        if len(paths) > 1
        for rel in paths
    ]


def _attachments(scan: VaultScan, interface: Interface, linked: set[str | None]) -> Iterator[Finding]:
    folder = interface.folders.attachments
    for rel in scan.files:
        if not _under(rel, folder) or not is_linted(rel, interface):
            continue
        if PurePosixPath(rel).suffix.lower() not in _IMAGE_SUFFIXES:
            yield Finding("warn", rel, "L9", f"not an image; {folder}/ holds images only")
        elif rel not in linked:
            yield Finding("warn", rel, "L9", "no note embeds this image")


def _memory(note: Note, interface: Interface) -> Found:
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
            yield "warn", "L10", f"memory type is {value!r}; expected one of {', '.join(interface.memory.types)}"


def _project_folders(scan: VaultScan, interface: Interface) -> Iterator[Finding]:
    root = interface.folders.projects.strip("/")
    for name in child_folders(scan, root, depth=1):
        folder = f"{root}/{name}"
        if f"{folder}/{name}.md" not in scan.notes and is_linted(folder, interface):
            yield Finding("warn", folder + "/", "L13", f"project folder has no {name}.md")


def counts(findings: list[Finding]) -> tuple[int, int]:
    errors = sum(1 for f in findings if f.level == "error")
    return errors, len(findings) - errors


def count_text(errors: int, warnings: int) -> str:
    return f"{errors} error{'s' if errors != 1 else ''}, {warnings} warning{'s' if warnings != 1 else ''}"


def _state_path(vault: Path, state_name: str | None) -> Path:
    return Path(vault) / f".erudition/{state_name or 'lint'}.json"


def read_state(vault: Path, state_name: str | None = None) -> dict | None:
    data = read_json(_state_path(vault, state_name))
    return data if data.get("version") == _STATE_VERSION else None


def write_state(
    vault: Path, findings: list[Finding], mtimes: dict[str, float], state_name: str | None = None
) -> None:
    errors, warnings = counts(findings)
    data = {
        "version": _STATE_VERSION,
        "errors": errors,
        "warnings": warnings,
        "findings": [dataclasses.asdict(f) for f in findings],
        "mtimes": mtimes,
    }
    write_atomic(vault, _state_path(vault, state_name), json.dumps(data, indent=1))


def stop_check(
    vault: Path, interface: Interface, only: tuple[str, ...] | None = None, state_name: str | None = None,
    visible: Callable[[str], bool] | None = None, reach: Reach | None = None,
) -> str | None:
    """Lint when something changed since the last run; return a message
    naming findings that are new in changed files, else None. The first run
    is a silent baseline.

    `only` (vault-relative folders) limits the changes watched, the findings
    kept and the state to those folders; `state_name` keeps that state in
    its own `.erudition/<state_name>.json`, apart from the vault's;
    `visible` (a vault-relative path test) drops the rest, such as paths an
    account is denied inside those folders. `reach` is what L16 may look at,
    without it only the notes that are `visible`."""

    def kept(rel: str) -> bool:
        if visible is not None and not visible(rel.rstrip("/")):
            return False
        return only is None or any(path_under(rel.rstrip("/"), folder.strip("/")) for folder in only)

    previous = read_state(vault, state_name)
    if previous is not None and previous.get("mtimes") == {k: v for k, v in file_mtimes(vault).items() if kept(k)}:
        return None
    scan = scan_vault(vault)
    reach = reach or (Reach(may_read_note=visible) if visible else Reach())
    findings = [f for f in lint_vault(vault, interface, scan, reach) if kept(f.path)]
    mtimes = {rel: mtime for rel, mtime in scan.files.items() if kept(rel)}
    write_state(vault, findings, mtimes, state_name)
    if previous is None:
        return None

    old_mtimes = previous.get("mtimes", {})
    changed = {rel for rel, mtime in mtimes.items() if old_mtimes.get(rel) != mtime}
    old_keys = {
        (f.get("path"), f.get("rule"), f.get("ident") or f.get("message"))
        for f in previous.get("findings", [])
    }

    def in_changed(path: str) -> bool:
        if path.endswith("/"):
            return any(rel.startswith(path) for rel in changed)
        return path in changed

    new = [f for f in findings if in_changed(f.path) and f.key not in old_keys]
    if not new:
        return None
    lines = [str(f) for f in new[:_MAX_STOP_LINES]]
    if len(new) > _MAX_STOP_LINES:
        lines.append(f"+{len(new) - _MAX_STOP_LINES} more")
    noun = "finding" if len(new) == 1 else "findings"
    return f"Lint: {len(new)} new {noun} (erudition lint)\n" + "\n".join(lines)


def run(argv: list[str]) -> int:
    """`erudition lint [paths…] [--vault <dir>]`. Exit 1 when any error."""
    import argparse

    from erudition.config import EruditionConfigError, from_working_folder
    from erudition.vault import Vault

    parser = argparse.ArgumentParser(prog="erudition lint", description="Check notes against the vault's interface.")
    parser.add_argument("paths", nargs="*", help="files or folders to report on (default: the whole vault)")
    parser.add_argument("--vault", help="the vault folder (default: the configured vault)")
    args = parser.parse_args(argv)

    try:
        if args.vault:
            vault = Path(args.vault).expanduser().resolve()
            if not vault.is_dir():
                print(f"Not a folder: {vault}", file=sys.stderr)
                return 2
            manifest_path = None
        else:
            config = from_working_folder()
            vault, manifest_path = config.vault_path, config.manifest_path
        declared = Vault(vault, manifest_path or DEFAULT_MANIFEST_PATH)
        interface = declared.interface
    except (EruditionConfigError, ManifestError, InterfaceError) as exc:
        print(f"⚠️ {exc}", file=sys.stderr)
        return 2
    if interface is None:
        print("Lint is off: the vault declares no note interface ([notes] interface in its manifest).")
        return 0

    findings = lint_vault(vault, interface, reach=Reach.of(declared))
    wanted = [_vault_relative(vault, p) for p in args.paths]
    if wanted:
        findings = [f for f in findings if any(f.path.rstrip("/") == w or _under(f.path, w) for w in wanted)]
    for finding in findings:
        print(finding)
    errors, warnings = counts(findings)
    print(count_text(errors, warnings))
    return 1 if errors else 0


def _vault_relative(vault: Path, given: str) -> str:
    """A path given on the command line, relative to the vault: absolute or
    relative to the current folder when that lands inside the vault, else
    taken as vault-relative already."""
    path = Path(given).expanduser()
    try:
        return (path if path.is_absolute() else Path.cwd() / path).resolve().relative_to(vault).as_posix()
    except ValueError:
        return given.replace("\\", "/").strip("/")
