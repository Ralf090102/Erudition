"""`erudition digest`: work sessions and commits into Daily Log lines.

    erudition digest --session ID [--transcript PATH] [--then-backfill]
    erudition digest --backfill
    (either) [--dry-run] [--json]

A session in an allowlisted repo becomes one draft line in its Daily's
`## Log (pending)`: its transcript is parsed, redacted, summarised (see
erudition.summarise) and written by erudition.pending. Commits in allowlisted
repos become `auto:git` lines straight in `## Log`. The backfill digests
every transcript changed since the last run (skipping ones still being
written) plus the commits since then, which is how sessions whose SessionEnd
never fired get logged.

Nothing runs unless the manifest's `[automation] enabled = true`, and an
`ERU_AUTOMATION=1` environment (the summariser's own child) makes it a
silent no-op. Config always comes from the user-level file or env, never
from $CLAUDE_PROJECT_DIR: SessionEnd fires in other repos.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import secrets
import subprocess
import sys
import time
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterator

from erudition import dailynote, git_utils, gitsource, logline, pending, state, verdicts
from erudition.config import from_working_folder
from erudition.interface import Interface, InterfaceError
from erudition.logline import Draft
from erudition.manifest import AutomationSpec, ManifestError, machine_name, path_under
from erudition.redact import redact
from erudition.summarise import Summary, SummaryRefused, summarise
from erudition.transcript import Session, list_transcripts, logged_itself, parse, project_for, record_for_llm
from erudition.dailynote import Held, ensure_workdir
from erudition.vault import Vault

if TYPE_CHECKING:
    from erudition.access import AccountView

LOCK_NAME = "digest.lock"
WAITS_FOR_GIT = "waiting for git"
# platform: one `claude -p` summary can take a minute; a live run touches its lock before each session.
_STALE_LOCK_SECONDS = 600
_LOOKS_EVERY = 0.05


def os_tag() -> str:
    return {"win32": "win", "darwin": "mac"}.get(sys.platform, "linux")


@dataclass
class Report:
    pending: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    skipped: dict[str, int] = field(default_factory=dict)
    refused: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    git_written: int = 0
    git_duplicate: int = 0
    git_kept: int = 0
    git_skipped: dict[str, str] = field(default_factory=dict)
    llm: int = 0
    fallback: dict[str, int] = field(default_factory=dict)
    would_write: list[str] = field(default_factory=list)
    since: str = ""

    def skip(self, reason: str) -> None:
        self.skipped[reason] = self.skipped.get(reason, 0) + 1

    def text(self) -> str:
        sessions = sum(len(x) for x in (self.pending, self.updated, self.refused)) + sum(self.skipped.values())
        if not sessions and not (self.git_written or self.git_duplicate or self.git_kept or self.would_write or self.errors or WAITS_FOR_GIT in self.git_skipped.values()):
            return f"Nothing to digest since {self.since or 'the last run'}."
        skipped = ", ".join(f"{n} {why}" for why, n in sorted(self.skipped.items()))
        fallback = ", ".join(f"{n} {why}" for why, n in sorted(self.fallback.items()))
        lines = [
            f"sessions: {len(self.pending)} pending, {len(self.updated)} updated, "
            f"{sum(self.skipped.values())} skipped{f' ({skipped})' if skipped else ''}, {len(self.refused)} refused",
            f"git: {self.git_written} written, {self.git_duplicate} duplicate, {self.git_kept} kept",
            f"summariser: {self.llm} llm, {sum(self.fallback.values())} fallback{f' ({fallback})' if fallback else ''}",
        ]
        if self.git_skipped:
            lines.append("git repos skipped: " + ", ".join(f"{k} ({v})" for k, v in sorted(self.git_skipped.items())))
        lines += [f"would write: {line}" for line in self.would_write]
        lines += [f"⚠️ {e}" for e in self.errors]
        return "\n".join(lines)


@dataclass
class Context:
    """One digest run's inputs. `lock_path` is the run lock, touched before
    each session to show the run is alive."""

    vault: Path
    interface: Interface
    spec: AutomationSpec
    projects_root: Path
    transcripts_dir: Path
    dry_run: bool = False
    now: dt.datetime = field(default_factory=lambda: dt.datetime.now(dt.timezone.utc))
    lock_path: Path | None = None
    scope: AccountView | None = None
    _git: tuple[bool, Path | None] | None = None
    _has_waited: float = 0

    @property
    def last_run_key(self) -> str:
        """The backfill watermark: one per run kind, so a scope's backfill
        never moves the personal one."""
        return "last_run" if self.scope is None else f"last_run_{self.scope.name}"

    def git_at_rest(self) -> tuple | None:
        """What the index of the vault's git is now: another one later means
        that git wrote meanwhile. None while a merge or anything else of
        git's is under way in the vault, or was cut off there, and when git
        gives no answer, which each run asks once. A vault without git is at rest."""
        if self._git is None:
            try:
                self._git = True, git_utils._git_folder(self.vault)
            except FileNotFoundError:
                self._git = True, None
            except (OSError, subprocess.SubprocessError):
                self._git = False, None
        is_known, folder = self._git
        if not is_known or git_utils.cut_off_path(self.vault).exists():
            return None
        if folder is None:
            return ()
        if git_utils.operation_in_progress(self.vault, folder) is not None or (folder / "index.lock").exists():
            return None
        try:
            index = (folder / "index").stat()
        except OSError:
            return ()
        return index.st_ino, index.st_mtime_ns, index.st_size

    def may_begin(self, day: str) -> bool:
        """Whether a Daily that isn't there may be begun: git may have taken
        it away for a moment, and a new one would keep the undoing of a merge
        that was cut off from bringing back the day's Log."""
        while not (self.vault / self.interface.daily_path(dt.date.fromisoformat(day))).exists() and self.git_at_rest() is None:
            if not self.may_wait_for_git():
                return False
        return True

    def may_wait_for_git(self) -> bool:
        """Waits a moment, if this run has one left."""
        if self._git == (False, None) or self._has_waited >= PATIENCE_SECONDS:
            return False
        time.sleep(_LOOKS_EVERY)
        self._has_waited += _LOOKS_EVERY
        return True

    def heartbeat(self) -> None:
        if self.lock_path is not None:
            with suppress(OSError):
                os.utime(self.lock_path)


def _iso(stamp: dt.datetime) -> str:
    return stamp.astimezone(dt.timezone.utc).isoformat()


_CANT_BE_WRITTEN = (OSError, UnicodeError)


class NotKept(Exception):
    """The digest's state can't be written now, so a summary that is paid for would be lost."""


class Waits(Exception):
    """Nothing can be told from the Daily now. The text says for what the session waits."""


class WaitsForGit(Waits):
    """Git may have half written the Daily."""

    def __init__(self) -> None:
        super().__init__("git")


@dataclass(frozen=True)
class OwedDraft:
    """`line`: the sum of it, as `sum_of` makes it."""

    line: str
    day: str
    ended: str


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


PATIENCE_SECONDS = 2
"""How long a run waits for git altogether. A commit at a session's end takes a part of a second, and its digest runs beside it."""

MOST_WRITTEN = 200
"""How many lines of one draft the state knows as the digest's own. A merge
brings back a line that was there when the two machines last met, so this is
how often a session can go on and be digested between two syncs. 200 of them
are 4 KB."""


def sum_of(line: str) -> str:
    """Enough to know a line again that the digest wrote, without its text."""
    return hashlib.sha256(line.encode("utf-8", "replace")).hexdigest()[:16]


def _wrote(entry: dict, *more: str) -> list[str]:
    """The sums of the lines that the digest wrote for a draft, `more` the last of them."""
    before = entry.get("wrote")
    known = [one for one in before if isinstance(one, str)] if isinstance(before, list) else []
    return list(dict.fromkeys(one for one in reversed((*known, *more)) if one))[:MOST_WRITTEN][::-1]


class Owed:
    """What the runs until now couldn't do because a file couldn't be read or
    replaced, and which a later one tries again, however long ago it was: a
    session by the name of its transcript, with the summary that was paid for,
    a commit line by its id, and the commits of a project and day that
    couldn't be looked for (`look`). It is given up after the days that
    counted commits are kept, which is before a decided draft is forgotten.
    With a summary go the day of the Daily it is for and the sum of the line
    that it makes: a run that is killed between the note and the state leaves them,
    and the next one knows its own line by them."""

    def __init__(self, data: dict, now: dt.datetime) -> None:
        self._now, oldest = _iso(now), now - dt.timedelta(days=gitsource.RETENTION_DAYS)
        self._held: dict[str, Exception] = {}
        self.kept: dict[str, dict] = {}
        before = data.get("owed")
        for name, one in before.items() if isinstance(before, dict) else ():
            since = state._parse(one.get("since")) if isinstance(one, dict) else None
            if since and since >= oldest:
                self.kept[name] = one

    def __contains__(self, name: str) -> bool:
        return name in self.kept

    def add(self, name: str, **more: Any) -> None:
        self.kept.setdefault(name, {"since": self._now}).update(more)

    def done(self, name: str) -> None:
        self.kept.pop(name, None)

    def summary(self, name: str, ended: str) -> Summary | None:
        """What the summariser said of the session as it ended then."""
        match self.kept.get(name, {}).get("summary"):
            case [of, str(what), str(outcome)] if of == ended:
                return Summary(what, outcome, "llm")
        return None

    def draft(self, name: str) -> OwedDraft:
        """What a run was about to write of the session, as far as it is known."""
        one = self.kept.get(name, {})
        match one.get("summary"):
            case [str(ended), *_]:
                pass
            case _:
                ended = ""
        return OwedDraft(_text(one.get("line")), _text(one.get("day")), ended)

    @staticmethod
    def look(day: dt.date, project: str) -> str:
        return f"commits {gitsource.rollup_id(day, project)}"

    def first_day(self, project: str, today: dt.date, else_from: dt.date) -> dt.date:
        """The first of the days for which something of the project's commits is owed."""
        return next((day for day in _days(today - dt.timedelta(days=gitsource.RETENTION_DAYS), else_from)
                     if self.look(day, project) in self or gitsource.rollup_id(day, project) in self), else_from)

    @contextmanager
    def daily(self, day: str) -> Iterator[None]:
        """Around what reads or writes that day's Daily. One that failed isn't
        tried again in the same run: each try waits, and other writers with it."""
        if day in self._held:
            raise self._held[day]
        try:
            yield
        except (OSError, UnicodeDecodeError) as exc:
            self._held[day] = exc
            raise


def _days(first: dt.date, last: dt.date) -> list[dt.date]:
    return [first + dt.timedelta(days=n) for n in range((last - first).days + 1)]


class Book:
    """The digest's state in one run. What became of a session is on the disk
    before the next one is looked at, so a run that is ended has paid for what
    it asked. Each write changes only what this run did: what `resolve_pending`
    or a person decided meanwhile stays."""

    def __init__(self, ctx: Context, data: dict) -> None:
        self._vault, self._is_dry = ctx.vault, ctx.dry_run
        self.sessions: dict[str, dict] = data["sessions"]
        self.owed = Owed(data, ctx.now)
        self._changed: dict[str, tuple[dict, dict]] = {}
        self._was_written = False

    def entry(self, id: str) -> dict:
        entry = self.sessions.get(id)
        return entry if isinstance(entry, dict) else {}

    def is_judged(self, id: str) -> bool:
        """Whether somebody decided the draft on this machine, as far as it was written down."""
        return any(one.id == id for one in verdicts.read(self._vault)[0])

    def now(self, id: str) -> dict:
        """The session's entry as the file has it at this moment."""
        try:
            entry = state.load_to_write(self._vault)["sessions"].get(id)
        except OSError as exc:
            raise NotKept(str(exc)) from exc
        return entry if isinstance(entry, dict) else {}

    def keep(self, id: str, was: dict, entry: dict) -> None:
        """The session's entry, in the place of `was`. Raises NotKept."""
        self.sessions[id] = entry
        if entry != was:
            self._changed[id] = (was, entry)
            self._save()

    def before_asking(self, id: str, was: dict, entry: dict) -> None:
        """What was found is kept, and the state was written once in this run:
        where it can't be, as on a full disk, nobody is asked. Raises NotKept."""
        self.keep(id, was, entry)
        if not self._was_written:
            self._save()

    def pays(self, name: str, summary: Summary, ended: str, draft: Draft) -> None:
        """Before the line is written. Raises NotKept."""
        owed = {"summary": [ended, summary.what, summary.outcome], "day": draft.date, "line": sum_of(draft.line())}
        if not owed.items() <= self.owed.kept.get(name, {}).items():
            self.owed.add(name, **owed)
            self._save()

    def _save(self) -> None:
        if not self._is_dry:
            try:
                self.save()
            except OSError as exc:
                raise NotKept(str(exc)) from exc

    def save(self, **more: Any) -> None:
        """With `more` of the file's own fields. Raises OSError."""
        with state.editing(self._vault) as live:
            for id, (was, entry) in self._changed.items():
                if (live["sessions"].get(id) or {}) == was:
                    live["sessions"][id] = entry
            live["owed"] = self.owed.kept
            live.update(more)
        self._changed.clear()
        self._was_written = True


@dataclass(frozen=True)
class Found:
    """What the state has to say of a draft, by the note. `waiting`: the sums
    of its lines that wait. `is_a_persons`: a person changed one of them, so
    it isn't renewed."""

    entry: dict
    waiting: tuple[str, ...] = ()
    is_a_persons: bool = False


DECIDED = ("approved", "discarded")


def by_the_note(ctx: Context, id: str, day: str, entry: dict, owed: OwedDraft) -> Found:
    """The note decides what became of a draft, whoever decided it and
    whether the state was told or not. Nothing is concluded from a Daily that
    git may have been writing: it is asked before the reading and after it.
    Raises Waits, and what `pending.standing` raises."""
    while True:
        try:
            return _read_off(ctx, id, day, entry, owed)
        except WaitsForGit:
            if not ctx.may_wait_for_git():
                raise


def _read_off(ctx: Context, id: str, day: str, entry: dict, owed: OwedDraft) -> Found:
    before = ctx.git_at_rest()
    stands, status = pending.standing(ctx.vault, ctx.interface, day, id), entry.get("status")
    if status in DECIDED and not stands.waiting:
        return Found(entry)
    if before is None or ctx.git_at_rest() != before:
        raise WaitsForGit
    if stands.waiting:
        return _that_waits(tuple(map(sum_of, stands.waiting)), day, entry, owed)
    if stands.is_logged:
        return Found({"last_seen": owed.ended or _iso(ctx.now), **entry, "status": "approved", "date": day})
    was_written = status == "pending" or "wrote" in entry
    if not stands.is_daily_there or not (was_written or owed.line):
        return Found(entry)
    if stands.is_empty:
        raise Waits("its Daily, which is empty")
    return Found({**entry, "status": "discarded"} if was_written else entry)


def _that_waits(waiting: tuple[str, ...], day: str, entry: dict, owed: OwedDraft) -> Found:
    """A draft that a version before 0.31 wrote has no `wrote`: its line counts as the digest's own, as it did there."""
    is_of_before = entry.get("status") == "pending" and "wrote" not in entry
    entry = {**entry, "status": "pending", "date": day}
    if owed.line in waiting or owed.line and not is_of_before:
        entry["wrote"] = _wrote(entry, owed.line)
    if owed.line in waiting or owed.ended and "last_seen" not in entry:
        entry["last_seen"] = owed.ended
    return Found(entry, waiting, "wrote" in entry and not set(waiting) <= set(entry["wrote"]))


def digest_session(ctx: Context, path: Path, report: Report, book: Book) -> None:
    """One transcript into one pending line. A session keeps the Daily it was
    first drafted in: one resumed after midnight updates that line instead of
    starting a second one in the next Daily. What became of its draft is read
    in that Daily, before the summariser is asked, which costs money, and once
    more right before the draft is written, since somebody may decide while
    it thinks. Raises when the Daily can't be read or written."""
    session = parse(path)
    if session is None:
        report.skip("no prompts")
        return
    project = project_for(session, ctx.projects_root, ctx.spec, ctx.vault)
    if project is None and ctx.scope is not None:
        project = shared_repo_project(session.cwd, ctx)
    if project is None:
        report.skip("not allowlisted")
        return
    if not scope_session_filter(project, ctx.scope, ctx.interface.folders.projects):
        report.skip("outside the scope")
        return
    key, name = session.short_id, path.stem
    was, owed = book.entry(key), book.owed.draft(name)
    ended = _iso(session.ended) if session.ended else ""
    day = was.get("date") or owed.day or (session.ended or ctx.now).astimezone().date().isoformat()
    has_logged, found = logged_itself(session, project), Found(was)
    if not has_logged or owed.line or was.get("status") in ("pending", *DECIDED):
        try:
            found = _looked_up(ctx, key, day, was, owed, book)
        except _CANT_BE_WRITTEN:
            if was.get("status") not in DECIDED:
                raise
    if has_logged and found.entry.get("status") not in ("pending", *DECIDED):
        report.skip("logged in session")
        book.keep(key, was, {**was, "status": "logged", "last_seen": ended})
        return
    if why := _not_to_draft(found, session, book):
        report.skip(why)
        book.keep(key, was, found.entry)
        return
    summary: Summary | SummaryRefused | None = book.owed.summary(name, ended)
    if summary is None:
        entry = {**found.entry, "wrote": _wrote(found.entry, *found.waiting)} if found.waiting else found.entry
        book.before_asking(key, was, entry)
        was, summary = entry, _summary(ctx, session, project, report)
    if not isinstance(summary, Summary):
        report.refused.append(f"{key} ({', '.join(summary.rules)})")
        book.keep(key, was, {**was, "status": "refused", "last_seen": ended})
        return

    draft = Draft(project, summary.what, summary.outcome, f"auto:session@{os_tag()}", key, day,
                  account=ctx.scope.account if ctx.scope is not None else "")
    if ctx.dry_run:
        report.would_write.append(f"{day} pending: {draft.line()}")
        return
    book.pays(name, summary, ended, draft)
    with book.owed.daily(day), logline.vault_lock(ctx.vault):
        was = book.now(key)
        found = by_the_note(ctx, key, day, was, owed)
        if why := _stays(found, key, book):
            report.skip(why)
            book.keep(key, was, found.entry)
            return
        result = pending.add_pending(ctx.vault, ctx.interface, draft)
        if result.status == "refused":
            report.errors.append(f"{key}: {result.message}")
            return
        if result.status == "written":
            report.pending.append(key)
        elif result.status == "updated":
            report.updated.append(key)
        else:
            report.skip("unchanged")
        book.keep(key, was, {"status": "pending", "last_seen": ended, "date": day,
                             "wrote": _wrote(found.entry, *found.waiting, sum_of(draft.line()))})


def _looked_up(ctx: Context, key: str, day: str, was: dict, owed: OwedDraft, book: Book) -> Found:
    """That a draft was discarded is said only under the writers' lock: no
    merge of Erudition's writes the Daily meanwhile."""
    with book.owed.daily(day):
        found = by_the_note(ctx, key, day, was, owed)
        if found.entry.get("status") != "discarded" or found.entry == was or ctx.dry_run:
            return found
        with logline.vault_lock(ctx.vault):
            return by_the_note(ctx, key, day, was, owed)


def _stays(found: Found, id: str, book: Book) -> str | None:
    """Why what is in the note isn't the digest's to change any more."""
    status = found.entry.get("status")
    if status in DECIDED:
        return "gone from its note" if status == "discarded" and not book.is_judged(id) else "reviewed"
    return "changed by hand" if found.is_a_persons else None


def _not_to_draft(found: Found, session: Session, book: Book) -> str | None:
    """Why the session gets no new draft; None when it gets one."""
    if why := _stays(found, session.short_id, book):
        return why
    status, seen = found.entry.get("status"), state._parse(found.entry.get("last_seen"))
    if seen and session.ended and seen >= session.ended and status in ("pending", "refused"):
        return "unchanged"
    return None


def _summary(ctx: Context, session: Session, project: str, report: Report) -> Summary | SummaryRefused:
    deny = ctx.spec.deny_terms
    record = redact(record_for_llm(session, ctx.projects_root), deny).text
    summary = summarise(record, project, ctx.spec.summarizer, title=session.title, first_prompt=session.prompts[0], deny_terms=deny)
    if isinstance(summary, Summary):
        if summary.by == "llm":
            report.llm += 1
        else:
            report.fallback[summary.reason] = report.fallback.get(summary.reason, 0) + 1
    return summary


def shared_repo_project(cwd: str, ctx: Context) -> str | None:
    """For a non-personal run, the project of the repo `cwd` is in when a
    `shared/*` zone claims that repo and the account may log to the zone:
    the zone's project note named like the repo folder, else its only
    project note. None otherwise, and always for a cwd in the vault."""
    from erudition import access, denyrules
    from erudition.git_utils import in_projects_root

    scope = ctx.scope
    if scope is None or not cwd:
        return None
    root = ctx.projects_root
    judged = in_projects_root(cwd, root)[0]
    if access.inside(judged, ctx.vault):
        return None
    top = access._top_folder(judged, root)
    if top is None:
        return None
    table = scope.table
    folder = root / top
    zone = access.repo_zone(table, folder, denyrules.origin_of(folder), root, automation_projects=ctx.spec.projects,
                            vault=ctx.vault, projects_notes=ctx.interface.folders.projects)
    if zone is None or not zone.startswith("shared/") or not table.accounts[scope.account].allows(zone, "log"):
        return None
    notes = [Path(rel).stem for rel in access._project_notes(ctx.vault, ctx.interface.folders.projects)
             if any(path_under(rel, entry) for entry in table.zones[zone].notes)]
    named = [name for name in notes if name.casefold() == top.casefold()]
    if named:
        return named[0]
    return notes[0] if len(notes) == 1 else None


def scope_session_filter(project: str, scope: AccountView | None, projects_root: str) -> bool:
    """Whether a session mapped to `project` may be digested in this run:
    always for the personal account, only for projects the account may log
    to (under the note interface's `projects_root`) otherwise."""
    if scope is None:
        return True
    return scope.project_named(project, projects_root) is not None


def digest_git(ctx: Context, since: dt.datetime, report: Report, owed: Owed) -> None:
    """Commit lines for the window, and from before it those that are owed or
    whose commits were owed and are found now: any other older line may have
    been changed by a person. The day files are stored only after the Daily
    lines land, so a crash between the two recounts the same keys next run."""
    today = ctx.now.astimezone().date()
    begins = min((since - dt.timedelta(days=1)).astimezone().date(), today)
    window = _days(max(begins, today - dt.timedelta(days=gitsource.RETENTION_DAYS)), today)
    first = {project: owed.first_day(project, today, begins) for project in ctx.spec.projects.values()}
    try:
        found = gitsource.git_lines(ctx.projects_root, ctx.spec, dt.datetime.combine(begins, dt.time.min).astimezone(), ctx.vault,
                                    ctx.spec.deny_terms, today=today, earlier=first)
    except _CANT_BE_WRITTEN:
        owed.add(gitsource.COUNTED)
        for project in first:
            for day in window:
                owed.add(owed.look(day, project))
        raise
    owed.done(gitsource.COUNTED)
    report.git_skipped.update(found.skipped)
    for draft in found.drafts:
        if draft.date < begins.isoformat() and draft.id not in owed and draft.id not in found.new:
            continue
        ctx.heartbeat()
        if not ctx.may_begin(draft.date):
            owed.add(draft.id)
            report.git_skipped[draft.project] = WAITS_FOR_GIT
            continue
        try:
            with owed.daily(draft.date):
                _put_commits(ctx, draft, report)
            owed.done(draft.id)
        except _CANT_BE_WRITTEN as exc:
            owed.add(draft.id)
            said = f"git {draft.date}: {exc.__class__.__name__}: {exc}"
            report.errors += [said] if said not in report.errors else []
    is_stored = ctx.dry_run or _is_stored(ctx, found.counted, today, report)
    for project in first:
        if project in found.failed or not is_stored:
            for day in window:
                owed.add(owed.look(day, project))
        else:
            for day in _days(first[project], today):
                owed.done(owed.look(day, project))


def _is_stored(ctx: Context, counted: gitsource.Counted, today: dt.date, report: Report) -> bool:
    try:
        gitsource.store_counted(ctx.vault, counted, today)
    except OSError as exc:
        report.errors.append(f"git: counted commits not stored ({exc.__class__.__name__})")
        return False
    return True


def _put_commits(ctx: Context, draft: Draft, report: Report) -> None:
    """One commit line into its Daily. A line that is there with a higher
    count is kept (two machines, or the pre-v9 count)."""
    existing = logline.existing_line(ctx.vault, ctx.interface, draft.date, draft.id)
    have = logline.commit_count(existing)
    drafted = logline.commit_count(draft.line())
    if have is not None and drafted is not None and have > drafted:
        report.git_kept += 1
        return
    if ctx.dry_run:
        if existing == draft.line():
            report.git_duplicate += 1
        else:
            report.would_write.append(f"{draft.date} log: {draft.line()}")
        return
    result = logline.upsert_log_line(ctx.vault, ctx.interface, draft)
    if result.status in ("written", "updated"):
        report.git_written += 1
    elif result.status == "duplicate":
        report.git_duplicate += 1
    else:
        report.errors.append(f"git {draft.id}: {result.message}")


def backfill_candidates(ctx: Context, paths: list[Path], since: dt.datetime, report: Report, owed: Owed) -> list[Path]:
    """Transcripts quiet since before now - quiet_minutes that are `owed` or
    changed after `since` - quiet_minutes: one the last run skipped as not
    yet quiet is older than that run by up to the window (state skips
    repeats)."""
    window = dt.timedelta(minutes=ctx.spec.quiet_minutes)
    quiet = ctx.now - window
    since = since - window
    out = []
    for path in paths:
        try:
            mtime = dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc)
        except FileNotFoundError:
            continue
        except OSError as exc:
            report.errors.append(f"{path.name}: {exc.__class__.__name__}: {exc}")
            owed.add(path.stem)
            continue
        if (since < mtime or path.stem in owed) and mtime <= quiet:
            out.append(path)
    return out


def _first_unlisted(ctx: Context, since: dt.datetime, owed: Owed, is_listed: bool) -> dt.datetime:
    """From when on sessions may have ended that no run has seen: `since`, or
    that of the first run that couldn't list them, which is owed until one can."""
    name = "sessions" if ctx.scope is None else f"sessions of {ctx.scope.name}"
    before = state._parse(owed.kept.get(name, {}).get("from"))
    begins = min(since, before) if before else since
    if is_listed:
        owed.done(name)
    else:
        owed.add(name, **{"from": _iso(begins)})
    return begins


def run_digest(
    ctx: Context,
    session_id: str | None = None,
    transcript: Path | None = None,
    backfill: bool = False,
) -> Report:
    """Digest one session, or every quiet transcript since the last run, plus
    git."""
    report = Report()
    try:
        data = state.load_to_write(ctx.vault)
    except Held:
        report.errors.append(f"nothing was digested: {state.state_path(ctx.vault).name}, which knows the decided drafts, can't be read; another program may be using it")
        return report
    book = Book(ctx, data)
    owed = book.owed
    paths, unlisted = ([], []) if transcript and not backfill else list_transcripts(ctx.transcripts_dir)
    why = f"a folder of sessions can't be listed ({pending.why_failed(unlisted[0])}); its sessions wait for the next run" if unlisted else ""
    if session_id or transcript:
        path = transcript or next((p for p in paths if p.stem == session_id), None)
        if path is None or not path.is_file():
            report.errors.append(f"no transcript for session {session_id}" + (f": {why}" if why else ""))
            if session_id and why:
                owed.add(session_id)
        else:
            _digest_each(ctx, [path], report, book)
    if backfill:
        last = state._parse(data.get(ctx.last_run_key))
        since = last or (ctx.now - dt.timedelta(days=ctx.spec.backfill_days))
        report.since = _iso(since)
        if why:
            report.errors.append(why)
        from_then = _first_unlisted(ctx, since, owed, is_listed=not why)
        _digest_each(ctx, backfill_candidates(ctx, paths, from_then, report, owed), report, book)
        if ctx.scope is None:
            try:
                digest_git(ctx, since, report, owed)
            except Exception as exc:  # noqa: BLE001 - one bad repo must not lose the sessions
                report.errors.append(f"git: {exc}")
    if not ctx.dry_run:
        try:
            book.save(**({ctx.last_run_key: _iso(ctx.now)} if backfill else {}))
        except OSError as exc:
            report.errors.append(f"what this run did wasn't kept, so the next one looks at it again: {exc}")
    return report


def _digest_each(ctx: Context, paths: list[Path], report: Report, book: Book) -> None:
    """Until the state can't be written: each further summary would be paid
    for again, so what is left waits for the next run."""
    for at, path in enumerate(paths):
        ctx.heartbeat()
        try:
            digest_session(ctx, path, report, book)
            book.owed.done(path.stem)
        except NotKept as exc:
            for left in paths[at:]:
                book.owed.add(left.stem)
            report.errors.append(f"{path.name}: {exc}; {len(paths) - at} of the sessions wait for the next run")
            return
        except Waits as exc:
            report.skip(f"waiting for {exc}")
            book.owed.add(path.stem)
        except Exception as exc:  # noqa: BLE001
            report.errors.append(f"{path.name}: {exc.__class__.__name__}: {exc}")
            if isinstance(exc, _CANT_BE_WRITTEN):
                book.owed.add(path.stem)


@contextmanager
def _run_lock(vault: Path) -> Iterator[Path | None]:
    """Yields the lock this run got, else None. A lock past the stale age, or
    whose run died on this machine, is taken over the way the writer lock
    is. On exit it removes only its own lock: if another run took over a
    lock it thought stale, deleting theirs would let a third one start."""
    path = Path(vault) / ".erudition" / LOCK_NAME
    ensure_workdir(path.parent)
    mine = f"{os.getpid()} {machine_name()} {time.time_ns()}"
    if path.exists():
        logline._take_over(path, _STALE_LOCK_SECONDS)
    if not _is_made(path, mine):
        yield None
        return
    try:
        yield path
    finally:
        with suppress(OSError, UnicodeDecodeError):
            if dailynote.read_text(path, within=1) == mine:
                dailynote.delete(path, within=1)


def _is_made(path: Path, text: str) -> bool:
    """Whether `path` wasn't there and is now, with `text` in it from its
    first moment on: a run that is killed while it makes its lock leaves none
    without a name, which nobody could tell from one that is at work."""
    beside = path.with_name(f".write-{secrets.token_hex(16)}.erudition.tmp")
    try:
        beside.write_text(text, encoding="utf-8")
        return _has_taken_its_place(beside, path) or _is_made_in_two_steps(path, text)
    except FileExistsError:
        return False
    finally:
        with suppress(OSError):
            beside.unlink(missing_ok=True)


def _has_taken_its_place(beside: Path, path: Path) -> bool:
    """False on a disk that can't do that. Raises FileExistsError."""
    try:
        if sys.platform == "win32":
            # platform: a rename on Windows replaces nothing.
            dailynote._retrying(lambda: os.rename(beside, path), beside, within=1)
        else:
            os.link(beside, path)
    except FileExistsError:
        raise
    except OSError:
        return False
    return True


def _is_made_in_two_steps(path: Path, text: str) -> bool:
    # platform: a disk of another system, as exFAT, has no links.
    try:
        lock = open(path, "x", encoding="utf-8")
    except PermissionError:
        return False
    try:
        with lock:
            lock.write(text)
    except OSError:
        dailynote.delete(path, within=1)
        raise
    return True


def load_context(
    dry_run: bool = False, scope_name: str | None = None, transcript: str | None = None,
) -> tuple[Context | None, str]:
    """The digest's context from the user-level config, or (None, why not).
    The account is the one whose config folder holds `transcript` (else the
    one this process runs under), narrowed by `scope_name`; for a
    non-personal account the transcripts are its config folder's and only
    its projects are digested."""
    config = from_working_folder()
    declared = Vault.of(config)
    manifest = declared.manifest
    spec = manifest.automation
    if not spec.enabled:
        return None, "automation is off ([automation] enabled = true in the manifest turns it on)"
    interface = declared.interface
    if interface is None:
        return None, "the vault declares no note interface ([notes] interface in its manifest)"
    key, host = manifest.current_host()
    root = (host or {}).get("projects_root")
    if not root:
        return None, f"no projects_root for host {key} in the manifest"
    if not spec.projects:
        return None, "no allowlisted projects ([automation.projects])"
    scope = None
    transcripts_dir = spec.transcripts_path(host)
    from erudition import access

    lock = access.load_lock(config.vault_path)
    try:
        name = access.run_as(access.current_account(config.vault_path, transcript, lock=lock), scope_name, lock)
    except access.AccessRefused as exc:
        raise access.ScopeError(f"{exc} ({exc.detail})") from exc
    if name is not None:
        assert isinstance(lock, access.AccessTable)
        scope = access.AccountView(name, lock, config.vault_path)
        folder = access.account_config_dir(lock, name, key)
        if folder is None:
            return None, f"account {name} has no config_dir"
        transcripts_dir = folder / "projects"
    ctx = Context(config.vault_path, interface, spec, Path(root).expanduser(), transcripts_dir, dry_run, scope=scope)
    return ctx, ""


def _print_stats(days: int, args: list[str]) -> int:
    """`erudition digest --stats`: needs only the vault, not automation or
    the note interface. The records name personal projects, so only the
    personal account reads them."""
    from erudition import cli
    from erudition.config import EruditionConfigError

    refusal = cli.account_refusal("erudition digest --stats", args)
    if refusal:
        print(refusal)
        return 1
    try:
        vault = from_working_folder().vault_path
    except EruditionConfigError as exc:
        print(f"⚠️ digest: {exc}")
        return 1
    if why := cli.why_not_opened(vault):
        print(f"Refused: {why}.")
        return 1
    print(verdicts.stats(vault, days))
    return 0


def run(args: list[str]) -> int:
    if os.environ.get("ERU_AUTOMATION") == "1":
        return 0
    parser = argparse.ArgumentParser(prog="erudition digest", description="Digest Claude Code sessions and commits into Daily Log lines.")
    parser.add_argument("--session", help="session id to digest")
    parser.add_argument("--transcript", help="the session's transcript path (found by id when omitted)")
    parser.add_argument("--backfill", action="store_true", help="every session and commit since the last run")
    parser.add_argument("--then-backfill", action="store_true", help="after --session, run the backfill too")
    parser.add_argument("--dry-run", action="store_true", help="print what would be written; write nothing")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--scope", help="digest this scope's sessions (its config folder's transcripts, its projects only)")
    parser.add_argument("--stats", action="store_true", help="print discard and edit rates of reviewed drafts")
    parser.add_argument("--days", type=int, default=30, help="with --stats: the last N days (default 30)")
    opts = parser.parse_args(args)
    if opts.stats:
        return _print_stats(opts.days, args)
    if not (opts.session or opts.transcript or opts.backfill):
        parser.print_usage()
        return 2

    from erudition.access import ScopeError
    from erudition.config import EruditionConfigError

    try:
        ctx, why = load_context(opts.dry_run, opts.scope, opts.transcript)
        if ctx is None:
            print(f"digest: {why}")
            return 0
        with _run_lock(ctx.vault) as ctx.lock_path:
            if ctx.lock_path is None:
                print("digest: already running")
                return 0
            report = run_digest(
                ctx,
                session_id=opts.session,
                transcript=Path(opts.transcript) if opts.transcript else None,
                backfill=opts.backfill or opts.then_backfill,
            )
    except (EruditionConfigError, ManifestError, InterfaceError, ScopeError, OSError) as exc:
        print(f"⚠️ digest: {pending.why_failed(exc)}")
        return 1
    dropped = report.skipped.get("outside the scope", 0)
    if dropped:
        print(f"digest: {dropped} session(s) dropped: no log grant on their project", file=sys.stderr)
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    print(json.dumps(asdict(report)) if opts.json else f"[{stamp}] {report.text()}")
    return 0
