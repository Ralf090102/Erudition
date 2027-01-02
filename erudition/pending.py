"""Draft Log lines: a Daily note's `## Log (pending)` section.

The digest writes each session's line here, never straight into `## Log`:
a session line is a model's summary, so the user approves, edits or
discards it first. Lines have the normal Log-line shape, so approving one is
a move. The section sits right after `## Log`. Its heading stays once it is
empty: it keeps the last draft and the Log's last line apart, so git merges
a note where one machine resolved the drafts and another logged a line.

Writes share `append_log_line`'s per-machine lock, its checks and its `^id`
dedup (an id anywhere in the note counts). A pending line whose id comes
again is replaced, which is how a resumed session updates its draft.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from erudition import dailynote, logline, state, verdicts
from erudition.interface import Interface, InterfaceError
from erudition.logline import Draft, LogResult

if TYPE_CHECKING:
    from erudition.access import AccountView
    from erudition.vaultscan import Scan

PENDING = dailynote.PENDING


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
    unread: list[str] = field(default_factory=list)
    paths: list[str] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)
    unrecorded: str = ""
    changed: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)

    def is_unrecorded(self, note: str) -> None:
        self.unrecorded = f"{self.unrecorded}; {note}" if self.unrecorded else note

    def hold_for_unread(self) -> None:
        """What wasn't found while a Daily couldn't be read may be in that one:
        it has failed, and isn't gone."""
        if self.unread:
            self.failed |= dict.fromkeys(self.unknown, self.unread[0].removeprefix("⚠️ "))
            self.unknown = []

    def message(self) -> str:
        parts = [
            (self.unreadable, f"⚠️ Could not read, nothing changed there: {', '.join(self.unreadable)}"),
            (self.approved, f"Approved {len(self.approved)}: {', '.join(self.approved)}"),
            (self.discarded, f"Discarded {len(self.discarded)}: {', '.join(self.discarded)}"),
            (self.changed, f"⚠️ Changed since it was read, left alone: {', '.join(self.changed)}"),
            (self.unknown and not self.unread, f"⚠️ No pending line with id: {', '.join(self.unknown)}"),
            (self.unknown and self.unread, f"⚠️ Not found: {', '.join(self.unknown)}. {_notes(len(self.unread))} couldn't be read, where it may be: try again"),
            (self.unrecorded, f"⚠️ {self.unrecorded}"),
        ]
        return "\n".join(text for wanted, text in parts if wanted) or "Nothing to do."


def _was_told(vault: Path, decided: dict[str, str]) -> bool:
    """Whether the digest's state has the decisions now. One that it misses it
    takes from the note, so nobody hears of it. After a failure it isn't tried
    for the next Daily: every other writer of the vault waits meanwhile."""
    try:
        state.mark(vault, decided)
    except OSError:
        return False
    return True


def _copies(lines: list[str], id: str) -> list[int]:
    """Indexes of the pending lines that carry `id`, in file order. One id
    names one draft; any line after the first is a copy a merge left."""
    # platform: git's union merge (Daily/** merge=union) keeps both sides of a pending line one machine updated.
    bounds = dailynote.section(lines, PENDING)
    if bounds is None:
        return []
    pattern = re.compile(rf"\^{re.escape(id)}(?=\s|$)")
    return [i for i in range(bounds[0] + 1, bounds[1]) if pattern.search(lines[i])]


@dataclass(frozen=True)
class Standing:
    """Where a draft is in its day's Daily, as the readers have it: its lines
    that wait (a merge can leave a second one), or else the Log, where its id
    may also be in a line that a person wrote. Neither, in a Daily that is
    there, is a draft that was discarded, if it was ever written. A Daily
    without any text was only just made, or cut off, and says nothing."""

    waiting: tuple[str, ...] = ()
    is_logged: bool = False
    is_daily_there: bool = True
    is_empty: bool = False


def standing(vault: Path, interface: Interface, date: str, id: str) -> Standing:
    """Raises OSError or UnicodeDecodeError for a Daily that can't be read."""
    try:
        text, _ = dailynote.read(Path(vault) / interface.daily_path(dt.date.fromisoformat(date)))
    except FileNotFoundError:
        if not Path(vault).is_dir():
            raise dailynote.VaultGone(Path(vault)) from None
        return Standing(is_daily_there=False)
    lines = logline.put_right(text, interface).split("\n")
    waiting = tuple(lines[i].strip() for i in _copies(lines, id))
    return Standing(waiting, not waiting and _has_id(text, id), is_empty=not text.strip())


def _has_id(text: str, id: str) -> bool:
    return re.search(rf"\^{re.escape(id)}(?=\s|$)", text, re.MULTILINE) is not None


def _without(lines: list[str], drop: list[int]) -> list[str]:
    gone = set(drop)
    return [line for i, line in enumerate(lines) if i not in gone]


def _write(vault: Path, target: Path, text: str, newline: str) -> None:
    dailynote.write_atomic(vault, target, text.replace("\n", newline), newline="")


def add_pending(vault: Path, interface: Interface, draft: Draft) -> LogResult:
    """Write `draft` into its Daily's pending section. Status "written",
    "updated" (same id was pending, replaced), "duplicate" (already in the
    Log) or "refused"."""
    prepared = logline._prepare(vault, interface, draft, draft.source, draft.id)
    if isinstance(prepared, LogResult):
        return prepared
    day, rel, target, line = prepared

    with logline.vault_lock(vault):
        if target.is_file():
            text, newline = dailynote.read(target)
        else:
            text, newline = logline._from_template(Path(vault), interface, day, target.stem), "\n"
        lines = logline.put_right(text, interface).split("\n")
        copies = _copies(lines, draft.id) if draft.id else []
        if copies:
            at, *extra = copies
            if lines[at] == line and not extra:
                return LogResult("duplicate", f"Unchanged: ^{draft.id} is already pending in {rel}.", rel)
            lines[at] = line
            updated = "\n".join(_without(lines, extra))
            _write(vault, target, updated, newline)
            return LogResult("updated", f"Updated pending line in {rel}: {line}", rel, updated)
        if draft.id and _has_id(text, draft.id):
            return LogResult("duplicate", f"Already logged: ^{draft.id} is in {rel}. Nothing written.", rel)
        updated = "\n".join(dailynote.insert_pending(lines, line))
        _write(vault, target, updated, newline)
    return LogResult("written", f"Pending in {rel}: {line}", rel, updated)


def list_pending(
    vault: Path, interface: Interface, days: int = 14, today: dt.date | None = None, scan: Scan | None = None
) -> tuple[list[Pending], list[str]]:
    """Pending lines in the last `days` days' Dailies, newest first, plus a
    warning per Daily that couldn't be read. `scan`: the vault's notes when
    the caller has them read."""
    found: list[Pending] = []
    errors: list[str] = []
    today = today or dt.date.today()
    for back in range(days + 1):
        day = today - dt.timedelta(days=back)
        rel = interface.daily_path(day)
        if not (scan.has(rel) if scan else (Path(vault) / rel).is_file()):
            continue
        try:
            text = scan.text(rel) if scan else dailynote.read(Path(vault) / rel)[0]
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"⚠️ {rel}: {exc}")
            continue
        lines = logline.put_right(text, interface).split("\n")
        start, end = dailynote.section(lines, PENDING) or (0, 0)
        drafts: dict[str, Pending] = {}
        for line in lines[start + 1 : end]:
            id = pending_id(line)
            if id:
                drafts.setdefault(id, Pending(day.isoformat(), id, line.strip(), rel))
        found += drafts.values()
    return found, errors


def pending_id(line: str) -> str | None:
    """The `^id` of a line in `## Log (pending)`, or None for a line that
    `list_pending` and `resolve_pending` can't see (lint L14 flags those)."""
    parsed = logline.parse_line(line.strip())
    return parsed.id or None if parsed else None


def scope_lines(lines: list[Pending], view: AccountView, projects_root: str = "01-Projects") -> list[Pending]:
    """The pending lines whose `[[project]]` is one the account may log to."""
    projects = {p.casefold() for p in view.projects(projects_root)}
    matches = ((item, logline.parse_line(item.line)) for item in lines)
    return [item for item, parsed in matches if parsed and parsed.project.strip().casefold() in projects]


NOT_LISTED = "pending id not among the account's lines"
"""The refusal log's rule for an id `scope_review` drops."""


@dataclass(frozen=True)
class RefusedReview:
    """An id the account may not touch or, with `project`, an edit that would
    move the line to a project it may not log to."""

    id: str
    project: str | None = None


@dataclass(frozen=True)
class ScopedReview:
    approve: list[str]
    discard: list[str]
    edits: dict[str, str]
    refused: list[RefusedReview]
    is_daily_unread: bool = False
    is_project_held: bool = False

    @property
    def is_unsure(self) -> bool:
        """Whether what was refused may be there, in a note that can't be
        read now."""
        return self.is_daily_unread or self.is_project_held


def scope_review(
    vault: Path, interface: Interface, view: AccountView, approve: Sequence[str], discard: Sequence[str],
    edits: dict[str, str], days: int = 60, today: dt.date | None = None,
) -> ScopedReview:
    """The account's share of a `resolve_pending` request. An id it can't
    log to and an id that doesn't exist are refused alike, after a wait for
    the notes that are held: a project whose note is counts as none."""
    share = _scope_review(vault, interface, view, approve, discard, edits, days, today)
    if not share.refused:
        return share
    if any(unread_projects(view, interface.folders.projects)):
        return dataclasses.replace(share, is_project_held=True)
    return _scope_review(vault, interface, view, approve, discard, edits, days, today)


def _scope_review(
    vault: Path, interface: Interface, view: AccountView, approve: Sequence[str], discard: Sequence[str],
    edits: dict[str, str], days: int, today: dt.date | None,
) -> ScopedReview:
    root = interface.folders.projects
    items, errors = list_pending(vault, interface, days, today)
    allowed = [item.id for item in scope_lines(items, view, root)]
    projects = {p.casefold() for p in view.projects(root)}
    refused: list[RefusedReview] = []

    def keep(ids: Sequence[str]) -> list[str]:
        if list(ids) == ["all"]:
            return list(allowed)
        refused.extend(RefusedReview(id) for id in ids if id not in allowed)
        return [id for id in ids if id in allowed]

    kept_approve, kept_discard = keep(approve), keep(discard)
    kept_edits = {}
    for id, text in edits.items():
        if id not in allowed:
            refused.append(RefusedReview(id))
            continue
        lead = re.match(r"^\[\[([^\]]+)\]\]\s", " ".join(text.split()) + " ")
        if lead:
            target = lead.group(1).replace("[", "").replace("|", "").strip()
            if target.casefold() not in projects:
                refused.append(RefusedReview(id, target))
                continue
        kept_edits[id] = text
    return ScopedReview(kept_approve, kept_discard, kept_edits, refused, bool(refused and errors))


def unread_projects(view: AccountView, projects_root: str) -> Iterator[str]:
    """The notes that can't be read now of those the account may log to, by
    where they are and their name: `view.projects` leaves such a project out,
    and what is in a folder that can't be listed. In the view's `scan`, or from
    disk, where each that is held is waited for."""
    vault, scan, root = Path(view.vault_path), view.scan, projects_root.strip("/")

    def folders(rel: str) -> list[str]:
        try:
            names = scan.folders_in(rel) if scan else [one.name for one in (vault / rel).iterdir() if one.is_dir()]
        except OSError:
            return []
        return [f"{rel}/{name}" for name in sorted(names)]

    if scan is None and not (vault / root).is_dir():
        return
    for first in folders(root):
        for folder in (first, *folders(first)):
            note = f"{folder}/{folder.rpartition('/')[2]}.md"
            if not (scan.has(note) if scan else (vault / note).is_file()) or not view.may(note, "log"):
                continue
            try:
                scan.raw(note) if scan else dailynote.bytes_in(vault / note)
            except OSError:
                yield note


def unread_count(errors: list[str]) -> list[str]:
    """The scope-mode form of list_pending's warnings: a count, since each
    warning names a Daily (its date) and the error text."""
    return [f"⚠️ {_notes(len(errors))} couldn't be read; their pending lines aren't listed."] if errors else []


def _notes(count: int) -> str:
    return f"{count} Daily note{'' if count == 1 else 's'}"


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
    parsed = logline.parse_line(original)
    if not parsed:
        return None
    project = parsed.project
    edit = " ".join(edit.split())
    lead = re.match(r"^\[\[([^\]]+)\]\]\s+(.*)$", edit)
    if lead:
        project, edit = lead.group(1), lead.group(2)
    what, _, outcome = edit.partition("→")
    what, outcome = logline.neutralise(what), logline.neutralise(outcome)
    project = project.partition("|")[0].replace("[", "").replace("]", "").strip()
    if not what or not project:
        return None
    return logline.format_line(project, what, outcome, parsed.source, parsed.id, account or parsed.account)


def _untagged(line: str) -> str:
    """`line` without a non-personal account's tag, for telling an edit
    from an approve that only added the tag."""
    parsed = logline.parse_line(line)
    return logline.format_line(parsed.project, parsed.body, "", parsed.source, parsed.id) if parsed else line


def _verdict(item: Pending, draft: str, final: str | None, when: str) -> verdicts.Verdict:
    parsed = logline.parse_line(draft)
    if final is None:
        kind = "discarded"
    else:
        kind = "approved" if _untagged(final) == _untagged(draft) else "edited"
    return verdicts.Verdict(item.id, parsed.project if parsed else "", draft, final, kind, item.date, when)


def resolve_pending(
    vault: Path,
    interface: Interface,
    approve: Sequence[str] = (),
    discard: Sequence[str] = (),
    edits: dict[str, str] | None = None,
    days: int = 60,
    today: dt.date | None = None,
    account: str = "",
    expected: dict[str, str] | None = None,
) -> ResolveReport:
    """Approve (move to `## Log`, edited text if given) or discard pending
    lines by id. `approve=["all"]` / `discard=["all"]` take every pending line.
    An edit for an id implies approving it; a non-personal `account`'s edit
    carries its tag. With `expected` (id to the line its reader saw), an id
    whose line differs by now is left alone and reported as `changed`."""
    edits = edits or {}
    report = ResolveReport()
    items, report.unread = list_pending(vault, interface, days, today)
    by_id = {item.id: item for item in items}
    want_approve = list(by_id) if list(approve) == ["all"] else list(approve)
    want_discard = list(by_id) if list(discard) == ["all"] else list(discard)
    want_approve += [i for i in edits if i not in want_approve]
    wanted = want_approve + [i for i in want_discard if i not in want_approve]
    report.unknown += [id for id in wanted if id not in by_id]
    is_told = True

    with logline.vault_lock(vault):
        for rel in sorted({by_id[i].path for i in wanted if i in by_id}):
            target = Path(vault) / rel
            try:
                text, newline = dailynote.read(target)
            except (OSError, ValueError) as exc:
                report.unreadable.append(f"{rel} ({exc.__class__.__name__})")
                report.failed |= {i: f"{rel} can't be read ({exc.__class__.__name__})"
                                  for i in wanted if i in by_id and by_id[i].path == rel}
                continue
            lines = logline.put_right(text, interface).split("\n")
            resolved: list[tuple[str, str, str | None]] = []
            for id in [i for i in wanted if i in by_id and by_id[i].path == rel]:
                copies = _copies(lines, id)
                if not copies:
                    report.unknown.append(id)
                    continue
                draft = lines[copies[0]].strip()
                if expected is not None and draft != expected.get(id):
                    report.changed.append(id)
                    continue
                lines = _without(lines, copies)
                final = None
                if id in want_approve:
                    final = (_edited(draft, edits[id], account) if id in edits else None) or draft
                    lines = dailynote.insert_log_line("\n".join(lines), final).split("\n")
                resolved.append((id, draft, final))
            if expected is not None and not resolved:
                continue
            updated = "\n".join(lines)
            try:
                _write(vault, target, updated, newline)
            except OSError as exc:
                report.unreadable.append(f"{rel} ({exc.__class__.__name__}: not written)")
                report.failed |= {id: f"{rel} can't be written ({exc.__class__.__name__})" for id, _, _ in resolved}
                continue
            report.paths.append(rel)
            for id, _, final in resolved:
                (report.discarded if final is None else report.approved).append(id)
            is_told = is_told and _was_told(vault, {id: "discarded" if final is None else "approved" for id, _, final in resolved})
            when = dt.datetime.now().astimezone().isoformat(timespec="seconds")
            records = [_verdict(by_id[id], draft, final, when) for id, draft, final in resolved]
            try:
                verdicts.append(vault, records)
            except OSError as exc:
                report.is_unrecorded(f"Verdict not recorded for {', '.join(r.id for r in records)} ({exc.__class__.__name__})")
    return report


def why_failed(exc: Exception) -> str:
    """For a person who typed a command: which file it was, without the folders above it."""
    if isinstance(exc, OSError) and exc.filename and exc.strerror:
        return f"{Path(str(exc.filename)).name}: {exc.strerror}"
    return str(exc)


_USAGE = "usage: erudition pending [list [DAYS] | approve (--all | ID...) | discard (--all | ID...)]"


def run(args: list[str]) -> int:
    from erudition import cli
    from erudition.config import EruditionConfigError, from_working_folder
    from erudition.manifest import ManifestError
    from erudition.vault import Vault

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
        config = from_working_folder()
        if why := cli.why_not_opened(config.vault_path):
            print(f"Refused: {why}.")
            return 1
        interface = Vault.of(config).interface
        if interface is None:
            print("pending is off: the vault declares no note interface ([notes] interface in its manifest)")
            return 1
        if action == "list":
            days = int(rest[0]) if rest else 14
            print(format_list(*list_pending(config.vault_path, interface, days)))
            return 0
        ids = ["all"] if rest == ["--all"] else rest
        approve, discard = (ids, []) if action == "approve" else ([], ids)
        print(resolve_pending(config.vault_path, interface, approve, discard).message())
    except (EruditionConfigError, ManifestError, InterfaceError, OSError) as exc:
        print(f"⚠️ {why_failed(exc)}")
        return 1
    return 0
