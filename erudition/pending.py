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
from typing import TYPE_CHECKING

from erudition import dailynote, logline, state, verdicts
from erudition.interface import Interface
from erudition.logline import Draft, LogResult

if TYPE_CHECKING:
    from erudition.scope import AccountView

PENDING = dailynote.PENDING
_LINE_RE = re.compile(
    r"^- \[\[(?P<project>[^\]]+)\]\] (?P<body>.*?) \((?P<source>[^()\s,]+(?:, [^()\s,]+)?)\)(?: \^(?P<id>[A-Za-z0-9-]+))?\s*$"
)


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
    unrecorded: str = ""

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
        if self.unrecorded:
            parts.append(f"⚠️ {self.unrecorded}")
        return "\n".join(parts) or "Nothing to do."


def _has_id(lines: list[str], bounds: tuple[int, int] | None, id: str) -> int | None:
    if bounds is None:
        return None
    pattern = re.compile(rf"\^{re.escape(id)}(?=\s|$)")
    for i in range(bounds[0] + 1, bounds[1]):
        if pattern.search(lines[i]):
            return i
    return None


def _copies(lines: list[str], id: str) -> list[int]:
    """Indexes of the pending lines that carry `id`, in file order. One id
    names one draft; any line after the first is a copy a merge left."""
    # platform: git's union merge (Daily/** merge=union) keeps both sides of a pending line one machine updated.
    bounds = dailynote.section(lines, PENDING)
    if bounds is None:
        return []
    pattern = re.compile(rf"\^{re.escape(id)}(?=\s|$)")
    return [i for i in range(bounds[0] + 1, bounds[1]) if pattern.search(lines[i])]


def _without(lines: list[str], drop: list[int]) -> list[str]:
    gone = set(drop)
    return [line for i, line in enumerate(lines) if i not in gone]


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
    line = logline.format_line(project, what, outcome, draft.source, draft.id, draft.account)

    with logline.vault_lock(vault):
        if target.is_file():
            text, newline = _read(target)
        else:
            text, newline = logline._from_template(Path(vault), interface, day, target.stem), "\n"
        lines = text.split("\n")
        if draft.id:
            pending_at = _has_id(lines, dailynote.section(lines, PENDING), draft.id)
            if pending_at is not None:
                extra = _copies(lines, draft.id)[1:]
                if lines[pending_at] == line and not extra:
                    return LogResult("duplicate", f"Unchanged: ^{draft.id} is already pending in {rel}.", rel)
                lines[pending_at] = line
                lines = _without(lines, extra)
                updated = "\n".join(lines)
                _write(vault, target, updated, newline)
                return LogResult("updated", f"Updated pending line in {rel}: {line}", rel, updated)
            if re.search(rf"\^{re.escape(draft.id)}(?=\s|$)", text, re.MULTILINE):
                return LogResult("duplicate", f"Already logged: ^{draft.id} is in {rel}. Nothing written.", rel)
        updated = "\n".join(dailynote.insert_pending(lines, line))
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
        bounds = dailynote.section(lines, PENDING)
        if bounds is None:
            continue
        seen: set[str] = set()
        for i in range(bounds[0] + 1, bounds[1]):
            id = pending_id(lines[i])
            if id and id not in seen:
                seen.add(id)
                found.append(Pending(day.isoformat(), id, lines[i].strip(), rel))
    return found, errors


def pending_id(line: str) -> str | None:
    """The `^id` of a line in `## Log (pending)`, or None for a line that
    `list_pending` and `resolve_pending` can't see (lint L14 flags those)."""
    m = _LINE_RE.match(line.strip())
    return m.group("id") if m and m.group("id") else None


def scope_lines(lines: list[Pending], view: AccountView, projects_root: str = "01-Projects") -> list[Pending]:
    """The pending lines whose `[[project]]` is one the account may log to."""
    projects = {p.casefold() for p in view.projects(projects_root)}
    kept = []
    for item in lines:
        match = _LINE_RE.match(item.line)
        if match and match.group("project").strip().casefold() in projects:
            kept.append(item)
    return kept


def unread_count(errors: list[str]) -> list[str]:
    """The scope-mode form of list_pending's warnings: a count, since each
    warning names a Daily (its date) and the error text."""
    if not errors:
        return []
    noun = "Daily note" if len(errors) == 1 else "Daily notes"
    return [f"⚠️ {len(errors)} {noun} couldn't be read; their pending lines aren't listed."]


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


def _edited(original: str, edit: str, account: str = "") -> str | None:
    """The pending line rewritten by `edit`. A non-personal `account`
    editing it puts its own tag on the line."""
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
    source = m.group("source")
    if account:
        source = logline.split_source(source)[0]
    return logline.format_line(project, what, outcome, source, m.group("id") or "", account)


def _untagged(line: str) -> str:
    """`line` without a non-personal account's tag, for telling an edit
    from an approve that only added the tag."""
    m = _LINE_RE.match(line)
    if not m:
        return line
    source = logline.split_source(m.group("source"))[0]
    return f"- [[{m.group('project')}]] {m.group('body')} ({source})" + (f" ^{m.group('id')}" if m.group("id") else "")


def _verdict(item: Pending, draft: str, final: str | None, when: str) -> verdicts.Verdict:
    m = _LINE_RE.match(draft)
    if final is None:
        kind = "discarded"
    else:
        kind = "approved" if _untagged(final) == _untagged(draft) else "edited"
    return verdicts.Verdict(item.id, m.group("project") if m else "", draft, final, kind, item.date, when)


def resolve_pending(
    vault: Path,
    interface: Interface,
    approve: Sequence[str] = (),
    discard: Sequence[str] = (),
    edits: dict[str, str] | None = None,
    days: int = 60,
    today: dt.date | None = None,
    account: str = "",
) -> ResolveReport:
    """Approve (move to `## Log`, edited text if given) or discard pending
    lines by id. `approve=["all"]` / `discard=["all"]` take every pending line.
    An edit for an id implies approving it; a non-personal `account`'s edit
    carries its tag."""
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
            resolved: list[tuple[str, str, str | None]] = []
            for id in [i for i in want_approve if i in by_id and by_id[i].path == rel]:
                at = _has_id(lines, dailynote.section(lines, PENDING), id)
                if at is None:
                    report.unknown.append(id)
                    continue
                line = draft = lines[at].strip()
                lines = _without(lines, _copies(lines, id))
                if id in edits:
                    line = _edited(line, edits[id], account) or line
                lines = dailynote.insert_log_line("\n".join(lines), line).split("\n")
                report.approved.append(id)
                resolved.append((id, draft, line))
            for id in [i for i in want_discard if i in by_id and by_id[i].path == rel]:
                at = _has_id(lines, dailynote.section(lines, PENDING), id)
                if at is None:
                    report.unknown.append(id)
                    continue
                resolved.append((id, lines[at].strip(), None))
                lines = _without(lines, _copies(lines, id))
                report.discarded.append(id)
            lines = dailynote.drop_empty_pending(lines)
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
            when = dt.datetime.now().astimezone().isoformat(timespec="seconds")
            records = [_verdict(by_id[id], draft, final, when) for id, draft, final in resolved]
            try:
                verdicts.append(vault, records)
            except OSError as exc:
                ids = ", ".join(r.id for r in records)
                note = f"Verdict not recorded for {ids} ({exc.__class__.__name__})"
                report.unrecorded = f"{report.unrecorded}; {note}" if report.unrecorded else note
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
