"""Draft Log lines: a Daily note's `## Log (pending)` section.

The digest writes each session's line here, never straight into `## Log`:
a session line is a model's summary, so the user approves, edits or
discards it first. Lines have the normal Log-line shape, so approving one is
a move. The section sits right after `## Log` and disappears once empty.

Writes share `append_log_line`'s per-machine lock, its checks and its `^id`
dedup (an id anywhere in the note counts). A pending line whose id comes
again is replaced, which is how a resumed session updates its draft.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from erudition import dailynote, logline, state
from erudition.interface import Interface
from erudition.logline import Draft, LogResult

PENDING = "Log (pending)"
_LINE_RE = re.compile(
    r"^- \[\[(?P<project>[^\]]+)\]\] (?P<body>.*?) \((?P<source>[^()\s]+)\)(?: \^(?P<id>[A-Za-z0-9-]+))?\s*$"
)
_HEADING_RE = re.compile(r"^#{1,2}\s")


@dataclass(frozen=True)
class Pending:
    date: str
    id: str
    line: str
    path: str


@dataclass
class ResolveReport:
    approved: list[str] = field(default_factory=list)
    discarded: list[str] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)
    paths: list[str] = field(default_factory=list)
    contents: dict[str, str] = field(default_factory=dict)
    unreadable: list[str] = field(default_factory=list)

    def message(self) -> str:
        parts = []
        if self.unreadable:
            parts.append(f"⚠️ Could not read, nothing changed there: {', '.join(self.unreadable)}")
        if self.approved:
            parts.append(f"Approved {len(self.approved)}: {', '.join(self.approved)}")
        if self.discarded:
            parts.append(f"Discarded {len(self.discarded)}: {', '.join(self.discarded)}")
        if self.unknown:
            parts.append(f"⚠️ No pending line with id: {', '.join(self.unknown)}")
        return "\n".join(parts) or "Nothing to do."


def _section(lines: list[str], name: str) -> tuple[int, int] | None:
    """(heading index, index of the next heading or len) for `## name`."""
    start = logline._find_heading(lines, name)
    if start is None:
        return None
    end = start + 1
    while end < len(lines) and not _HEADING_RE.match(lines[end]):
        end += 1
    return start, end


def _has_id(lines: list[str], bounds: tuple[int, int] | None, id: str) -> int | None:
    if bounds is None:
        return None
    pattern = re.compile(rf"\^{re.escape(id)}(?=\s|$)")
    for i in range(bounds[0] + 1, bounds[1]):
        if pattern.search(lines[i]):
            return i
    return None


def _insert_pending(lines: list[str], line: str) -> list[str]:
    pending = _section(lines, PENDING)
    if pending:
        body = [i for i in range(pending[0] + 1, pending[1]) if lines[i].strip()]
        at = (body[-1] + 1) if body else pending[0] + 1
        lines.insert(at, line)
        return lines
    log = _section(lines, "Log")
    if log is None:
        lines = logline.insert_log_line("\n".join(lines), "-").split("\n")
        log = _section(lines, "Log")
    if log is None:
        raise RuntimeError("insert_log_line did not create a ## Log section")
    start, end = log
    last = max([i for i in range(start, end) if lines[i].strip()] or [start])
    block = ["", f"## {PENDING}", line]
    if last + 1 < len(lines) and _HEADING_RE.match(lines[last + 1]):
        block.append("")
    lines[last + 1:last + 1] = block
    return lines


def _drop_empty_pending(lines: list[str]) -> list[str]:
    """`lines` without an empty `## Log (pending)` section; the blank lines
    left at the join collapse into one (none at the end)."""
    bounds = _section(lines, PENDING)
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


def _read(target: Path) -> tuple[str, str]:
    return dailynote.read(target)


def _write(vault: Path, target: Path, text: str, newline: str) -> None:
    dailynote.write_atomic(vault, target, text.replace("\n", newline), newline="")


def add_pending(vault: Path, interface: Interface, draft: Draft) -> LogResult:
    """Write `draft` into its Daily's pending section. Status "written",
    "updated" (same id was pending, replaced), "duplicate" (already in the
    Log) or "refused"."""
    project, what, outcome = (" ".join(x.split()) for x in (draft.project, draft.what, draft.outcome))
    refusal = logline._check(interface, project, what, draft.source, draft.id)
    if refusal:
        return LogResult("refused", f"Refused: {refusal}. Nothing written.")
    try:
        day = dt.date.fromisoformat(draft.date) if draft.date else dt.date.today()
    except ValueError:
        return LogResult("refused", f"Refused: date {draft.date!r} is not YYYY-MM-DD. Nothing written.")
    rel = interface.daily_path(day)
    target = Path(vault) / rel
    line = logline.format_line(project, what, outcome, draft.source, draft.id)

    with logline.vault_lock(vault):
        if target.is_file():
            text, newline = _read(target)
        else:
            text, newline = logline._from_template(Path(vault), interface, day, target.stem), "\n"
        lines = text.split("\n")
        if draft.id:
            pending_at = _has_id(lines, _section(lines, PENDING), draft.id)
            if pending_at is not None:
                if lines[pending_at] == line:
                    return LogResult("duplicate", f"Unchanged: ^{draft.id} is already pending in {rel}.", rel)
                lines[pending_at] = line
                updated = "\n".join(lines)
                _write(vault, target, updated, newline)
                return LogResult("updated", f"Updated pending line in {rel}: {line}", rel, updated)
            if re.search(rf"\^{re.escape(draft.id)}(?=\s|$)", text, re.MULTILINE):
                return LogResult("duplicate", f"Already logged: ^{draft.id} is in {rel}. Nothing written.", rel)
        updated = "\n".join(_insert_pending(lines, line))
        _write(vault, target, updated, newline)
    return LogResult("written", f"Pending in {rel}: {line}", rel, updated)


def _recent_dailies(vault: Path, interface: Interface, days: int, today: dt.date | None) -> list[tuple[dt.date, str]]:
    today = today or dt.date.today()
    out = []
    for back in range(days + 1):
        day = today - dt.timedelta(days=back)
        rel = interface.daily_path(day)
        if (Path(vault) / rel).is_file():
            out.append((day, rel))
    return out


def list_pending(
    vault: Path, interface: Interface, days: int = 14, today: dt.date | None = None
) -> tuple[list[Pending], list[str]]:
    """Pending lines in the last `days` days' Dailies, newest first, plus a
    warning per Daily that couldn't be read."""
    found: list[Pending] = []
    errors: list[str] = []
    for day, rel in _recent_dailies(vault, interface, days, today):
        try:
            text, _ = _read(Path(vault) / rel)
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"⚠️ {rel}: {exc}")
            continue
        lines = text.split("\n")
        bounds = _section(lines, PENDING)
        if bounds is None:
            continue
        for i in range(bounds[0] + 1, bounds[1]):
            m = _LINE_RE.match(lines[i].strip())
            if m and m.group("id"):
                found.append(Pending(day.isoformat(), m.group("id"), lines[i].strip(), rel))
    return found, errors


def format_list(items: list[Pending], errors: list[str], limit: int = 50) -> str:
    if not items and not errors:
        return "No pending Log lines."
    out = []
    current = None
    for item in items[:limit]:
        if item.date != current:
            current = item.date
            out.append(f"{item.date} ({item.path}):")
        out.append(f"  {item.line}")
    if len(items) > limit:
        out.append(f"… and {len(items) - limit} more")
    return "\n".join(out + errors)


def _edited(original: str, edit: str) -> str | None:
    m = _LINE_RE.match(original)
    if not m:
        return None
    project = m.group("project")
    edit = " ".join(edit.split())
    lead = re.match(r"^\[\[([^\]]+)\]\]\s+(.*)$", edit)
    if lead:
        project, edit = lead.group(1), lead.group(2)
    what, _, outcome = edit.partition("→")
    what, outcome = logline.neutralise(what), logline.neutralise(outcome)
    project = project.replace("[", "").replace("]", "").replace("|", "").strip()
    if not what or not project:
        return None
    return logline.format_line(project, what, outcome, m.group("source"), m.group("id") or "")


def resolve_pending(
    vault: Path,
    interface: Interface,
    approve: Sequence[str] = (),
    discard: Sequence[str] = (),
    edits: dict[str, str] | None = None,
    days: int = 60,
    today: dt.date | None = None,
) -> ResolveReport:
    """Approve (move to `## Log`, edited text if given) or discard pending
    lines by id. `approve=["all"]` / `discard=["all"]` take every pending line.
    An edit for an id implies approving it."""
    edits = dict(edits or {})
    report = ResolveReport()
    items, _ = list_pending(vault, interface, days, today)
    by_id = {item.id: item for item in items}
    want_approve = list(by_id) if list(approve) == ["all"] else list(approve)
    want_discard = list(by_id) if list(discard) == ["all"] else list(discard)
    want_approve += [i for i in edits if i not in want_approve]
    want_discard = [i for i in want_discard if i not in want_approve]
    for id in want_approve + want_discard:
        if id not in by_id:
            report.unknown.append(id)

    paths = sorted({by_id[i].path for i in want_approve + want_discard if i in by_id})
    with logline.vault_lock(vault):
        for rel in paths:
            target = Path(vault) / rel
            try:
                text, newline = _read(target)
            except (OSError, ValueError) as exc:
                report.unreadable.append(f"{rel} ({exc.__class__.__name__})")
                continue
            lines = text.split("\n")
            approved_before, discarded_before = len(report.approved), len(report.discarded)
            for id in [i for i in want_approve if i in by_id and by_id[i].path == rel]:
                at = _has_id(lines, _section(lines, PENDING), id)
                if at is None:
                    report.unknown.append(id)
                    continue
                line = lines.pop(at).strip()
                if id in edits:
                    line = _edited(line, edits[id]) or line
                lines = logline.insert_log_line("\n".join(lines), line).split("\n")
                report.approved.append(id)
            for id in [i for i in want_discard if i in by_id and by_id[i].path == rel]:
                at = _has_id(lines, _section(lines, PENDING), id)
                if at is None:
                    report.unknown.append(id)
                    continue
                lines.pop(at)
                report.discarded.append(id)
            lines = _drop_empty_pending(lines)
            updated = "\n".join(lines)
            file_approved = report.approved[approved_before:]
            file_discarded = report.discarded[discarded_before:]
            try:
                _write(vault, target, updated, newline)
            except OSError as exc:
                report.unreadable.append(f"{rel} ({exc.__class__.__name__}: not written)")
                del report.approved[approved_before:]
                del report.discarded[discarded_before:]
                continue
            report.paths.append(rel)
            report.contents[rel] = updated
            for id in file_discarded:
                state.mark(vault, id, "discarded")
            for id in file_approved:
                state.mark(vault, id, "approved")
    return report


_USAGE = "usage: erudition pending [list [DAYS] | approve (--all | ID...) | discard (--all | ID...)]"


def run(args: list[str]) -> int:
    from erudition.config import EruditionConfigError, load_config
    from erudition.interface import InterfaceError, load_interface
    from erudition.manifest import ManifestError, load_manifest

    action = args[0] if args else "list"
    rest = args[1:]
    if action in ("-h", "--help"):
        print(_USAGE)
        return 0
    bad_days = action == "list" and rest and not rest[0].isdecimal()  # platform: int() rejects "²", which isdigit accepts
    if action not in ("list", "approve", "discard") or (action != "list" and not rest) or bad_days:
        print(_USAGE)
        return 2
    try:
        config = load_config()
        manifest = load_manifest(config.vault_path, config.manifest_path)
        interface = load_interface(config.vault_path, manifest)
    except (EruditionConfigError, ManifestError, InterfaceError) as exc:
        print(f"⚠️ {exc}")
        return 1
    if interface is None:
        print("pending is off: the vault declares no note interface ([notes] interface in its manifest)")
        return 1
    if action == "list":
        days = int(rest[0]) if rest else 14
        print(format_list(*list_pending(config.vault_path, interface, days)))
        return 0
    ids = ["all"] if rest == ["--all"] else rest
    if action == "approve":
        report = resolve_pending(config.vault_path, interface, approve=ids)
    else:
        report = resolve_pending(config.vault_path, interface, discard=ids)
    print(report.message())
    return 0
