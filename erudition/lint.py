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

At Stop, `stop_check` lints the vault when any file changed since the last
run, keeps the result in `.erudition/lint.json`, and returns a message only
for findings that are new in files that changed.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from erudition import pending
from erudition.logline import split_source
from erudition.interface import Interface
from erudition.manifest import path_under
from erudition.workdir import ensure as ensure_workdir

STATE_FILE = ".erudition/lint.json"
_STATE_VERSION = 1
_MAX_STOP_LINES = 5

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp", ".avif", ".tif", ".tiff"}
_WIKILINK_RE = re.compile(r"(!?)\[\[([^\[\]\n]+?)\]\]")
_MD_EMBED_RE = re.compile(r"!\[[^\]\n]*\]\(<?([^)>\n]+?)>?(?:\s+\"[^\"]*\")?\)")
_INLINE_CODE_RE = re.compile(r"`+[^`\n]*`+")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_OPEN_TASK_RE = re.compile(r"^\s*[-*+]\s+\[ \]")
_SOURCE_RE = re.compile(r"\((?P<source>[^()]+)\)(?:\s+\^(?P<id>[A-Za-z0-9-]+))?\s*$")
_PROVENANCE_RE = re.compile(r"\((?:stated|adopted)\s+\d{4}-\d{2}-\d{2}\)")
_ACCOUNT_RE = re.compile(r"[a-z0-9-]+")
_ABSOLUTE_RE = re.compile(r"^(?:[A-Za-z]:[\\/]|[\\/]|~)")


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

    root: Path
    files: dict[str, float]
    notes: dict[str, Note]
    resolver: "Resolver"




def parse_frontmatter(text: str) -> tuple[dict, int]:
    """A small YAML subset: `key: value`, inline `[a, b]` lists, block lists
    and one level of nested mapping. Returns (data, index of the first body
    line); ({}, 0) when there is no frontmatter."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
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
        if raw[0] in " \t":
            if key is None:
                continue
            if stripped.startswith("- ") or stripped == "-":
                if not isinstance(data.get(key), list):
                    data[key] = []
                data[key].append(_unquote(stripped[1:].strip()))
            elif ":" in stripped:
                if not isinstance(data.get(key), dict):
                    data[key] = {}
                sub, value = stripped.split(":", 1)
                data[key][sub.strip()] = _unquote(value.strip())
            continue
        if ":" not in raw:
            continue
        name, value = raw.split(":", 1)
        key, value = name.strip(), value.strip()
        if value.startswith("[") and value.endswith("]"):
            data[key] = [_unquote(v.strip()) for v in value[1:-1].split(",") if v.strip()]
        else:
            data[key] = _unquote(value)
    return data, end + 1


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def parse_note(rel: str, text: str, size: int) -> Note:
    text = text.replace("\r\n", "\n")
    frontmatter, body_start = parse_frontmatter(text)
    note = Note(rel=rel, text=text, size=size, frontmatter=frontmatter)
    in_fence = None
    for index, line in enumerate(text.split("\n")):
        fence = _FENCE_RE.match(line)
        if fence:
            marker = fence.group(1)
            if in_fence is None:
                in_fence = marker
                continue
            if marker == in_fence:
                in_fence = None
                continue
        if in_fence is not None:
            continue
        prose = _INLINE_CODE_RE.sub(lambda m: " " * len(m.group(0)), line)
        note.prose.append((index, prose))
        if index >= body_start:
            heading = _HEADING_RE.match(prose)
            if heading:
                note.headings.append((index, len(heading.group(1)), heading.group(2)))
        for match in _WIKILINK_RE.finditer(prose):
            note.links.append((match.group(1) == "!", match.group(2)))
        for match in _MD_EMBED_RE.finditer(prose):
            note.md_embeds.append(match.group(1))
    return note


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
        target = unquote(target.replace("\\", "/")).strip()
        while target.startswith(("./", "/")):
            target = target[2:] if target.startswith("./") else target[1:]
        if not target:
            return []
        lower = target.lower()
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


def file_mtimes(vault: Path) -> dict[str, float]:
    """Every file's mtime, skipping dot folders: a stat-only walk."""
    vault = Path(vault)
    out: dict[str, float] = {}
    for dirpath, dirnames, filenames in os.walk(vault):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        rel_dir = Path(dirpath).relative_to(vault).as_posix()
        for name in filenames:
            try:
                out[name if rel_dir == "." else f"{rel_dir}/{name}"] = os.stat(os.path.join(dirpath, name)).st_mtime
            except OSError:
                continue
    return out


def scan_vault(vault: Path) -> VaultScan:
    """Read every file in the vault once, skipping dot folders."""
    vault = Path(vault)
    files: dict[str, float] = {}
    notes: dict[str, Note] = {}
    for dirpath, dirnames, filenames in os.walk(vault):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        base = Path(dirpath)
        for name in sorted(filenames):
            full = base / name
            rel = full.relative_to(vault).as_posix()
            try:
                stat = full.stat()
            except OSError:
                continue
            files[rel] = stat.st_mtime
            if name.endswith(".md"):
                try:
                    text = full.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                notes[rel] = parse_note(rel, text, stat.st_size)
    return VaultScan(root=vault, files=files, notes=notes, resolver=Resolver(files))




def _under(rel: str, folder: str) -> bool:
    folder = folder.strip("/")
    return bool(folder) and (rel == folder or rel.startswith(folder + "/"))


def is_linted(rel: str, interface: Interface) -> bool:
    rendered = {interface.render.current, interface.render.dashboard, interface.render.installed}
    return not (
        _under(rel, interface.folders.archive) or interface.is_exempt(rel) or rel in rendered
    )


def note_type(note: Note, interface: Interface) -> tuple[str | None, str | None]:
    """(expected type from the location, effective type to check against).
    A note not migrated yet (declared type differs) has no effective type:
    L1 warns once and the type's rules wait."""
    expected = interface.type_for(note.rel)
    declared = note.frontmatter.get("type")
    if expected and declared != expected:
        return expected, None
    return expected, declared if declared in interface.types else None


def lint_vault(vault: Path, interface: Interface, scan: VaultScan | None = None) -> list[Finding]:
    scan = scan or scan_vault(vault)
    findings: list[Finding] = []
    inbound = _inbound_links(scan)

    for rel, note in scan.notes.items():
        if not is_linted(rel, interface):
            continue
        expected, effective = note_type(note, interface)
        findings += _frontmatter(note, interface, expected, effective)
        findings += _touched_by(note, interface)
        if effective in interface.types:
            findings += _sections(note, interface, effective)
        if effective == "daily" or interface.daily_date(rel) is not None:
            findings += _log_lines(note, interface)
            findings += _pending_lines(note, interface)
        findings += _links(note, scan.resolver)
        if effective == "resource" and not inbound.get(rel):
            findings.append(Finding("warn", rel, "L8", "no note links to this resource"))
        findings += _now_items(note)

    findings += size_findings(scan, interface)
    findings += _duplicate_names(scan, interface)
    findings += _attachments(scan, interface, inbound)
    findings += _memory(scan, interface)
    findings += _project_folders(scan, interface)
    return sorted(findings, key=lambda f: (f.path, f.rule, f.message))


def _undeclared(interface: Interface, account: str) -> bool:
    return interface.accounts is not None and account not in interface.accounts


def _touched_by(note: Note, interface: Interface) -> list[Finding]:
    value = note.frontmatter.get("touched_by")
    names = value if isinstance(value, list) else [value] if isinstance(value, str) and value else []
    return [
        Finding("error", note.rel, "L15", f"touched_by names {name!r}, an account the manifest doesn't declare")
        for name in names
        if _undeclared(interface, name)
    ]


def _frontmatter(note: Note, interface: Interface, expected: str | None, effective: str | None) -> list[Finding]:
    out = []
    declared = note.frontmatter.get("type")
    if expected and declared != expected:
        what = f"type is {declared!r}" if declared else "no type"
        out.append(Finding("warn", note.rel, "L1", f"{what}; this location holds {expected!r} notes"))
    spec = interface.types.get(effective) if effective else None
    if spec is None:
        return out
    for name in spec.required:
        if name not in note.frontmatter:
            out.append(Finding("error", note.rel, "L1", f"frontmatter has no {name!r} ({spec.name})"))
    for name, allowed in spec.enums.items():
        value = note.frontmatter.get(name)
        if name in note.frontmatter and value not in allowed:
            out.append(
                Finding("error", note.rel, "L1", f"{name} is {value!r}; expected one of {', '.join(allowed)}")
            )
    repo = note.frontmatter.get("repo")
    if isinstance(repo, str) and _ABSOLUTE_RE.match(repo) and "://" not in repo:
        out.append(Finding("warn", note.rel, "L1", f"repo is an absolute path ({repo}); use the folder name"))
    return out


def _sections(note: Note, interface: Interface, type_name: str) -> list[Finding]:
    spec = interface.types[type_name]
    if not spec.sections:
        return []
    actual = [title for _, level, title in note.headings if level == 2]
    required = [t for t in actual if t in spec.sections]
    out = []
    missing = [t for t in spec.sections if t not in actual]
    if missing:
        out.append(Finding("warn", note.rel, "L2", f"missing section(s): {', '.join(missing)}"))
    present = [t for t in spec.sections if t in actual]
    if required != present:
        out.append(
            Finding("warn", note.rel, "L2", f"sections out of order: {', '.join(required)} (expected {', '.join(present)})")
        )
    if present:
        last_required = max(i for i, t in enumerate(actual) if t in spec.sections)
        extras = [
            t
            for t in actual[:last_required]
            if t not in spec.sections and t not in spec.optional_sections
        ]
        if extras:
            out.append(
                Finding("warn", note.rel, "L2", f"unexpected section(s) before {actual[last_required]}: {', '.join(extras)}")
            )
    return out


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
    _, effective = note_type(note, interface)
    return effective if effective in interface.types else None


def size_findings(scan: VaultScan, interface: Interface) -> list[Finding]:
    """L3 for every measured file."""
    out = []
    for note in scan.notes.values():
        kind = size_kind(note, interface)
        if kind:
            out += _size(note, interface.tier_for(kind), kind)
    return out


def _size(note: Note, tier, kind: str) -> list[Finding]:
    if tier is None:
        return []
    kb = note.size / 1024
    if kb > tier.action:
        return [Finding("error", note.rel, "L3", f"{kb:.1f} KB is past the {kind} action size ({tier.action:g} KB)", ident="action")]
    if kb > tier.caution:
        return [Finding("warn", note.rel, "L3", f"{kb:.1f} KB is past the {kind} caution size ({tier.caution:g} KB)", ident="caution")]
    return []


def _log_lines(note: Note, interface: Interface) -> list[Finding]:
    out = []
    for index, line in note.section("Log"):
        if not line.strip() or line[0] in " \t" or line.strip() == "-":
            continue
        raw = note.lines[index].rstrip()
        short = raw if len(raw) <= 60 else raw[:57] + "..."
        if not raw.startswith("- [["):
            out.append(Finding("warn", note.rel, "L4", f"Log line doesn't start with '- [[': {short}"))
        match = _SOURCE_RE.search(raw)
        if not match or not interface.log.allows(match.group("source").strip()):
            out.append(Finding("warn", note.rel, "L5", f"Log line has no source tag: {short}"))
        else:
            if match.group("source").startswith("auto:") and not match.group("id"):
                out.append(Finding("warn", note.rel, "L5", f"automated Log line has no ^id: {short}"))
            out += _tag_account(note, interface, match.group("source"), short)
    return out


def _tag_account(note: Note, interface: Interface, tag: str, short: str) -> list[Finding]:
    """L15 for a source tag the interface allows: its account, when it has
    one in the account-ID shape, must be declared."""
    account = split_source(tag)[1]
    if not account or not _ACCOUNT_RE.fullmatch(account) or not _undeclared(interface, account):
        return []
    return [Finding("error", note.rel, "L15", f"Log tag names {account!r}, an account the manifest doesn't declare: {short}")]


def _pending_lines(note: Note, interface: Interface) -> list[Finding]:
    out = []
    for index, _prose in note.section(pending.PENDING):
        raw = note.lines[index].strip()
        match = _SOURCE_RE.search(raw)
        if raw and match and interface.log.allows(match.group("source").strip()):
            out += _tag_account(note, interface, match.group("source"), raw if len(raw) <= 60 else raw[:57] + "...")
        if not raw or pending.pending_id(raw):
            continue
        short = raw if len(raw) <= 60 else raw[:57] + "..."
        out.append(Finding("warn", note.rel, "L14", f"pending line list_pending can't see (no ^id): {short}"))
    return out


def _links(note: Note, resolver: Resolver) -> list[Finding]:
    out, seen = [], set()
    for embed, raw in note.links:
        target = link_target(raw)
        if not target or target in seen:
            continue
        seen.add(target)
        if resolver.resolve(target) is None:
            kind = "embed" if embed else "link"
            out.append(Finding("warn", note.rel, "L7", f"{kind} [[{target}]] points at no note"))
    return out


def _now_items(note: Note) -> list[Finding]:
    objectives = note.section("Objectives")
    if not objectives:
        return []
    headings = [(i, lvl, t) for i, lvl, t in note.headings]
    now = section_lines(objectives, headings, "Now", level=3)
    count = sum(1 for _, line in now if _OPEN_TASK_RE.match(line))
    if count > 5:
        return [Finding("warn", note.rel, "L12", f"### Now has {count} open items (keep it to about 5)")]
    return []


def _inbound_links(scan: VaultScan) -> dict[str, set[str]]:
    """Resolved target -> the notes that link or embed it."""
    inbound: dict[str, set[str]] = {}
    for rel, note in scan.notes.items():
        for _, raw in note.links:
            target = scan.resolver.resolve(link_target(raw))
            if target and target != rel:
                inbound.setdefault(target, set()).add(rel)
        for raw in note.md_embeds:
            target = scan.resolver.resolve(raw) or scan.resolver.resolve(raw.rsplit("/", 1)[-1])
            if target and target != rel:
                inbound.setdefault(target, set()).add(rel)
    return inbound


def _duplicate_names(scan: VaultScan, interface: Interface) -> list[Finding]:
    by_name: dict[str, list[str]] = {}
    for rel in scan.notes:
        name = rel.rsplit("/", 1)[-1].lower()
        if name == "readme.md" or not is_linted(rel, interface):
            continue
        by_name.setdefault(name, []).append(rel)
    out = []
    for paths in by_name.values():
        if len(paths) < 2:
            continue
        for rel in paths:
            others = ", ".join(p for p in paths if p != rel)
            out.append(Finding("error", rel, "L6", f"shares its name with {others}"))
    return out


def _attachments(scan: VaultScan, interface: Interface, inbound: dict[str, set[str]]) -> list[Finding]:
    folder = interface.folders.attachments
    out = []
    for rel in scan.files:
        if not _under(rel, folder) or not is_linted(rel, interface):
            continue
        suffix = PurePosixPath(rel).suffix.lower()
        if suffix not in _IMAGE_SUFFIXES:
            out.append(Finding("warn", rel, "L9", f"not an image; {folder}/ holds images only"))
        elif not inbound.get(rel):
            out.append(Finding("warn", rel, "L9", "no note embeds this image"))
    return out


def _memory(scan: VaultScan, interface: Interface) -> list[Finding]:
    folder = interface.folders.memory
    threads = interface.folders.threads
    index = f"{folder.strip('/')}/MEMORY.md"
    out = []
    for rel, note in scan.notes.items():
        if not _under(rel, folder) and rel != threads:
            continue
        body = [line for line in note.lines[parse_frontmatter(note.text)[1]:] if line.strip()]
        if rel == threads:
            if len(body) > 5:
                out.append(Finding("warn", rel, "L11", f"{len(body)} lines; keep open threads to 5"))
            continue
        if rel == index:
            if len(body) > 8:
                out.append(Finding("warn", rel, "L10", f"{len(body)} lines; keep the memory index to 8"))
            continue
        body_text = "\n".join(body)
        if interface.memory.require_provenance and not _PROVENANCE_RE.search(body_text):
            out.append(Finding("warn", rel, "L10", "no rule carries a (stated YYYY-MM-DD) or (adopted YYYY-MM-DD) tag"))
        if interface.memory.types:
            meta = note.frontmatter.get("metadata")
            value = note.frontmatter.get("type") or (meta.get("type") if isinstance(meta, dict) else None)
            if value not in interface.memory.types:
                out.append(
                    Finding("warn", rel, "L10", f"memory type is {value!r}; expected one of {', '.join(interface.memory.types)}")
                )
    return out


def _project_folders(scan: VaultScan, interface: Interface) -> list[Finding]:
    root = interface.folders.projects.strip("/")
    folders = {
        rel[len(root) + 1:].split("/", 1)[0]
        for rel in scan.files
        if rel.startswith(root + "/") and rel.count("/") > root.count("/") + 1
    }
    out = []
    for name in sorted(folders):
        folder = f"{root}/{name}"
        if f"{folder}/{name}.md" not in scan.notes and is_linted(folder, interface):
            out.append(Finding("warn", folder + "/", "L13", f"project folder has no {name}.md"))
    return out




def counts(findings: list[Finding]) -> tuple[int, int]:
    errors = sum(1 for f in findings if f.level == "error")
    return errors, len(findings) - errors


def _state_path(vault: Path, state_name: str | None) -> Path:
    return Path(vault) / (STATE_FILE if state_name is None else f".erudition/{state_name}.json")


def read_state(vault: Path, state_name: str | None = None) -> dict | None:
    try:
        data = json.loads(_state_path(vault, state_name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("version") != _STATE_VERSION:
        return None
    return data


def write_state(
    vault: Path, findings: list[Finding], mtimes: dict[str, float], state_name: str | None = None
) -> None:
    errors, warnings = counts(findings)
    path = _state_path(vault, state_name)
    ensure_workdir(path.parent)
    data = {
        "version": _STATE_VERSION,
        "errors": errors,
        "warnings": warnings,
        "findings": [
            {"level": f.level, "path": f.path, "rule": f.rule, "message": f.message, "ident": f.ident}
            for f in findings
        ],
        "mtimes": mtimes,
    }
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def stop_check(
    vault: Path, interface: Interface, only: tuple[str, ...] | None = None, state_name: str | None = None,
    visible: Callable[[str], bool] | None = None,
) -> str | None:
    """Lint when something changed since the last run; return a message
    naming findings that are new in changed files, else None. The first run
    is a silent baseline.

    `only` (vault-relative folders) limits the changes watched, the findings
    kept and the state to those folders; `state_name` keeps that state in
    its own `.erudition/<state_name>.json`, apart from the vault's;
    `visible` (a vault-relative path test) drops the rest, such as paths an
    account is denied inside those folders."""

    def kept(rel: str) -> bool:
        if visible is not None and not visible(rel.rstrip("/")):
            return False
        return only is None or any(path_under(rel.rstrip("/"), folder.strip("/")) for folder in only)

    previous = read_state(vault, state_name)
    if previous is not None and previous.get("mtimes") == {k: v for k, v in file_mtimes(vault).items() if kept(k)}:
        return None
    scan = scan_vault(vault)
    findings = [f for f in lint_vault(vault, interface, scan) if kept(f.path)]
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

    from erudition.config import EruditionConfigError, load_config
    from erudition.interface import InterfaceError, load_interface
    from erudition.manifest import ManifestError, load_manifest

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
            config = load_config()
            vault, manifest_path = config.vault_path, config.manifest_path
        manifest = load_manifest(vault, manifest_path) if manifest_path else load_manifest(vault)
        interface = load_interface(vault, manifest)
    except (EruditionConfigError, ManifestError, InterfaceError) as exc:
        print(f"⚠️ {exc}", file=sys.stderr)
        return 2
    if interface is None:
        print("Lint is off: the vault declares no note interface ([notes] interface in its manifest).")
        return 0

    findings = lint_vault(vault, interface)
    wanted = [_vault_relative(vault, p) for p in args.paths]
    if wanted:
        findings = [f for f in findings if any(f.path.rstrip("/") == w or _under(f.path, w) for w in wanted)]
    for finding in findings:
        print(finding)
    errors, warnings = counts(findings)
    print(f"{errors} error{'s' if errors != 1 else ''}, {warnings} warning{'s' if warnings != 1 else ''}")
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
