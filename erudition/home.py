"""Everything the home screen shows, as one JSON-ready document.

`build` reads the vault and the local `.erudition/` results and writes only
the seen store (`SeenStore`), which says what is new since the last visit.
Each panel is built on its own: a part that fails says so in its own panel.
Nothing here runs doctor or lint; both leave results this reads.

`_Home` is the personal account's page. `_AccountHome` is every other
account's: the same panels from the sources its `AccountView` lets through,
and fixed sentences where the personal page quotes an error.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import functools
import hashlib
import json
import re
from collections.abc import Callable, Collection, Iterator
from functools import cached_property
from pathlib import Path
from typing import Any

import erudition
from erudition import access, access_cli, accesspage, capture, changes, dailynote, decisionline, doctor, door, health, lint, logline, pending, pins, refusals, render, roadmap, updates
from erudition.changes import Sources, Stamp
from erudition.config import EruditionConfig
from erudition.interface import Interface
from erudition.manifest import Manifest, host_key
from erudition.vault import Vault
from erudition.vaultscan import Kept, Scan

SCHEMA = 2
_SEEN_SCHEMA = 1
SEEN_STORE = "ui-seen.json"
ACTIVITY_DAYS = 14
DRAFT_DAYS = 60
NEW_VISIT_AFTER = dt.timedelta(minutes=30)
NEXT_OBJECTIVES = 3
_NOT_NEXT = ("Later", "Someday")
APPROVE = "erudition access approve"
RUN_DOCTOR = "erudition doctor"
REPORTS_SINCE = "0.13.0"
_STATUS_ORDER = {"active": 0, "building": 0, "paused": 1, "done": 3}
_OWN_TIME = re.compile(r"\d{1,2}:\d\d\s+(?=\S)")
_COMMITS = re.compile(r"(\d+) commits?")
_LINE_TIME = re.compile(r"- (?:\[\[[^\]]+\]\] )?([01]?\d|2[0-3]):([0-5]\d)\b")
_COMMAND = re.compile(r"(?:erudition|git) [^();]+")
_BEFORE_ANY_RESULT = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
_AFTER = dt.timedelta(milliseconds=1)
_VERSION = "version"
"""Doctor's check of the installed version against the vault's."""


class PanelOff(Exception):
    """The vault doesn't set this panel up; the text names the setting."""


WAITING_KINDS = ("question", "error", "check", "access", "update", "blocked", "machine", "draft")
"""Waiting on you's order (the plan's R7)."""
WAITING_CAPPED = ("blocked", "machine", "draft")
WAITING_SHOWN = 5


@dataclasses.dataclass(frozen=True)
class Live:
    """What the page knows beside the vault, for the rail and Waiting on
    you: the viewer's listed threads (`threadpage.Threads.active`'s rows),
    the open question's text of each waiting one, the viewer's memories
    (`memories.Memories.listing`), the viewer's mark of what is new and the
    newest decision day it saw (`MarkStore`), and what couldn't be found for the rows (`problems`, as `/api/active`
    gives them)."""

    rows: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    questions: dict[str, str | None] = dataclasses.field(default_factory=dict)
    memories: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    marked: dt.datetime | None = None
    problems: list[dict[str, str]] = dataclasses.field(default_factory=list)
    decided: dt.date | None = None


def build(config: EruditionConfig, now: dt.datetime, seen: SeenStore, view: access.AccountView | None = None,
          live: Live | Callable[[], Live] | None = None, sources: Sources | None = None) -> dict[str, Any]:
    """The page's document: the personal account's, or with `view` that
    account's, which names it as `viewer`. `now` is this machine's local
    time, with its timezone. `live` may be how to get it: it is then got
    inside the panels that read it, so its failure is theirs. What it is
    made of, whoever gives it names on `sources`."""
    home = _page_of(config, now, seen, view, sources)
    kept: list[Live] = []

    def got() -> Live:
        if not kept:
            kept.append(live() if callable(live) else live or Live())
        return kept[0]

    waiting = home.panel(lambda: home.waiting(got()))
    return {
        "rail": home.panel(lambda: home.rail(got(), waiting)),
        "waiting": waiting,
        "update": home.panel(lambda: home.update),
        "about": {"version": erudition.__version__, "vault_pin": home.pin_if_other()},
        **({"viewer": view.account} if view else {}),
        "schema": SCHEMA,
        "generated_at": now.isoformat(timespec="seconds"),
        "day": now.date().isoformat(),
        "host": host_key(),
        "erudition": erudition.__version__,
        "needs_you": home.panel(home.needs_you),
        "activity": home.panel(home.activity),
        "health": home.panel(home.health_panel),
        "access": home.panel(home.access_panel),
        "projects": home.panel(home.projects),
    }


def drafts(config: EruditionConfig, now: dt.datetime, view: access.AccountView | None = None,
           sources: Sources | None = None) -> list[dict[str, Any]]:
    """The drafts that wait for the viewer, as `needs_you` lists them."""
    seen = SeenStore(config.vault_path, view.account if view else access.PERSONAL)
    return list(_page_of(config, now, seen, view, sources)._drafts())


def _page_of(config: EruditionConfig, now: dt.datetime, seen: SeenStore, view: access.AccountView | None,
             sources: Sources | None = None) -> _Home:
    return _AccountHome(config, now, seen, view, sources) if view else _Home(config, now, seen, sources)


def note_link(vault: Path, rel: str) -> dict[str, str]:
    """A note as the page names it: vault-relative to show it, absolute for
    Obsidian. Only for a note the viewer may read."""
    return {"path": rel, "open": str((vault / rel).absolute())}


def _run_there(host: str, version: str = "") -> str:
    return f"This is {host_key()}. Run it on {host}{version}; the result arrives with the vault's next sync."


class _Home:
    """One build: what several panels read is loaded once."""

    account: str = access.PERSONAL
    view: access.AccountView | None = None
    lint_state: str | None = None

    def __init__(self, config: EruditionConfig, now: dt.datetime, seen: SeenStore, sources: Sources | None = None):
        self.vault, self.manifest_path = config.vault_path, config.manifest_path
        self.sources = sources or Sources()
        self.declared = self.sources.scan.setup.declared if self.sources.scan else Vault.of(config)
        self.now, self.today, self.seen = now, now.date(), seen

    def panel(self, build_panel: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        try:
            return {"state": "ok", "message": None, "fix": None, **build_panel()}
        except PanelOff as exc:
            return {"state": "off", "message": self.off(exc), "fix": None}
        except Exception as exc:  # noqa: BLE001
            self.sources.part_failed(exc)
            return {"state": "error", "message": self.reason(exc), "fix": None}

    def off(self, exc: PanelOff) -> str:
        return str(exc)

    def reason(self, exc: Exception) -> str:
        return str(exc) or exc.__class__.__name__

    @property
    def manifest(self) -> Manifest:
        return self.declared.manifest

    @cached_property
    def pin(self) -> str | None:
        """The Erudition version the vault wants."""
        self.sources.file(self.vault / pins.PATH)
        return self.declared.pin.version

    @cached_property
    def update(self) -> dict[str, Any]:
        """What this machine's row in Health says of its version
        (`updates.row`), with a `state` of its own in place of a panel's."""
        return updates.row(self.vault, self.pin, self.view is None, self.sources)

    @cached_property
    def interface(self) -> Interface:
        interface = self.declared.interface
        if interface is None:
            raise PanelOff(f"the vault declares no note interface ([notes] interface in {self.manifest_path})")
        return interface

    @cached_property
    def scan(self) -> Scan:
        return self.sources.scan or Kept(self.vault, self.manifest_path).scan()

    @cached_property
    def lock(self) -> access.AccessTable | access.LockProblem:
        return self.sources.lock or access.load_lock(self.vault)

    @cached_property
    def model(self) -> render.VaultModel:
        """Of the projects folder alone: Home reads the model's projects."""
        def build() -> render.VaultModel:
            under, scan = f"{self.interface.folders.projects.strip('/')}/", self.scan
            files = {rel: at for rel, at in scan.files.items() if rel.startswith(under)}
            notes = {rel: note for rel, note in scan.notes.items() if rel in files}
            return render.build_model(self.vault, self.interface, self.manifest, lint.VaultScan(files, notes, scan.resolver))

        places, boards = self._boards()
        return self.sources.made("model", boards, build, (self.scan.version, places))

    def _boards(self) -> tuple[list[str], dict[Path, Stamp | None]]:
        """Where each project's repo really lies, and its `specs/board.md`,
        which the model reads."""
        code = (self.manifest.current_host()[1] or {}).get("projects_root")
        repos = {render._text(note.frontmatter.get("repo")) for note in self.scan.notes.values()
                 if note.frontmatter.get("type") == "project"}
        if not code:
            return [], {}
        named = sorted(repos - {""})
        places = [self.sources.place(Path(code).expanduser() / repo) for repo in named]
        boards = [folder / "specs/board.md" for repo in named if (folder := roadmap.repo_folder(repo, code))]
        return places, {board: self.sources.stamp(board) for board in boards}

    @cached_property
    def machines(self) -> list[health.MachineHealth]:
        return self.read_machines()

    def read_machines(self) -> list[health.MachineHealth]:
        """Empty for a vault with no manifest, which doctor doesn't check."""
        manifest = self.vault / self.manifest_path
        read = {path: self.sources.stamp(path)
                for path in (manifest, self.vault / pins.PATH, self.vault / access.LOCK_PATH)}
        if not self.has_manifest:
            return []
        accounts = self.lock.accounts if isinstance(self.lock, access.AccessTable) else ()
        for path in (doctor.cache_path(self.vault, name) for name in {access.PERSONAL: 0, **dict.fromkeys(accounts)}):
            read[path] = self.sources.file(path)
        read |= self.sources.stamps(manifest.parent / "health")
        found = self.sources.made("machines", read, lambda: health.read_all(
            self.declared, self.manifest_path, _BEFORE_ANY_RESULT), self.scan.version)
        return [dataclasses.replace(machine, state="silent") if self._is_silent(machine.accounts.values()) else machine
                for machine in map(self._with_the_version_in_use, found)]

    def _with_the_version_in_use(self, machine: health.MachineHealth) -> health.MachineHealth:
        """This machine without doctor's line on the version, once the one
        that the vault wants is in use: a run before that asked for it, and
        the next run can be hours away."""
        wanted, accounts = self.pin, dict(machine.accounts)
        if not machine.this_machine or not wanted or not any(_VERSION in (*entry.failed, *entry.warned) for entry in accounts.values()):
            return machine
        if pins.older(self.update["installed"], wanted):
            return machine
        for name, entry in accounts.items():
            doc = doctor.read_cached(self.vault, machine.host, name)
            is_from_before = isinstance(doc, dict) and pins.older(str(doc.get("erudition")), wanted)
            if _VERSION in entry.failed or is_from_before:
                accounts[name] = dataclasses.replace(entry, failed=[check for check in entry.failed if check != _VERSION],
                                                     warned=[check for check in entry.warned if check != _VERSION])
        return dataclasses.replace(machine, accounts=accounts, state=_state_of(accounts.values()))

    def _other_pages(self) -> tuple[Collection[str], Collection[str]]:
        """The machines whose page is open to their owner's others, and those
        that this one is paired with. No page is told an address."""
        self.sources.file(self.vault / dailynote.WORKDIR / door.PAIRED)
        if not self.has_manifest:
            return (), ()
        manifest = self.vault / self.manifest_path
        read = {manifest: self.sources.stamp(manifest), **self.sources.stamps(manifest.parent / "health")}
        pages = self.sources.made("pages", read, lambda: frozenset(health.pages(self.declared, self.manifest_path)), self.scan.version)
        try:
            return pages, door.paired_with(self.vault)
        except OSError as exc:
            self.sources.part_failed(exc)
            return pages, ()

    def _is_silent(self, results: Collection[health.AccountHealth]) -> bool:
        """Whether the newest of a machine's results is older than
        `health.SILENT_AFTER`, by this page's moment."""
        newest = max((_utc(entry.checked_at) for entry in results), default=None)
        if newest is None:
            return False
        self.sources.changes_at(newest + health.SILENT_AFTER + _AFTER)
        return self.now - newest > health.SILENT_AFTER

    @property
    def has_manifest(self) -> bool:
        return (self.vault / self.manifest_path).is_file()

    def note(self, rel: str) -> dict[str, str] | None:
        """The note a link leads to; None for no link."""
        return note_link(self.vault, rel)

    @cached_property
    def project_entries(self) -> list[render.Entry]:
        return self.model.projects

    @cached_property
    def log(self) -> list[logline.LogEntry]:
        return self.log_entries()

    def log_entries(self) -> list[logline.LogEntry]:
        return logline.read_log_lines(self.vault, self.interface, None, ACTIVITY_DAYS, today=self.today, scan=self.sources.scan)

    def waiting_drafts(self) -> tuple[list[pending.Pending], list[str]]:
        """The drafts, and a warning for what couldn't be read."""
        return pending.list_pending(self.vault, self.interface, DRAFT_DAYS, self.today, self.sources.scan)

    def need_sources(self) -> list[tuple[str, Callable[[], Iterator[dict[str, Any]]]]]:
        return [("doctor's results", self._failed_checks), ("the access change", self._access_change), ("this machine's version", self._update),
                ("blocked projects", self._blocked), ("other machines", self._quiet_machines), ("drafts", self._drafts)]

    def needs_you(self) -> dict[str, Any]:
        """What waits for the owner. A source that fails becomes an item, so
        a short list never hides a broken part."""
        _ = self.manifest
        items: list[dict[str, Any]] = []
        for name, source in self.need_sources():
            try:
                items += list(source())
            except PanelOff:
                continue
            except Exception as exc:  # noqa: BLE001
                self.sources.part_failed(exc)
                items.append(_item("error", f"Couldn't read {name}", self.reason(exc)))
        return {"items": items}

    def _failed_checks(self) -> Iterator[dict[str, Any]]:
        for machine in self.machines:
            if machine.this_machine:
                for problem in self._problems(machine, "fail"):
                    if self._waits_as_an_update(problem):
                        continue
                    fix = problem["fix"] or ""
                    yield _item("check", f"{problem['name']} failed on this machine", problem["detail"],
                                command=fix if _COMMAND.fullmatch(fix) else None, fix=fix or None,
                                host=machine.host, account=problem["account"], checked_at=problem["checked_at"])
                continue
            if machine.state == "silent":
                continue
            for account, entry in machine.accounts.items():
                for check in entry.failed:
                    yield _item("check", f"{_check_name(check)} failed on {machine.host}", _run_there(machine.host),
                                command=_doctor_command(account), fix=None, host=machine.host, account=account,
                                checked_at=entry.checked_at)

    def _problems(self, machine: health.MachineHealth, status: doctor.Status) -> Iterator[dict[str, Any]]:
        """This machine's checks with `status`, with the detail and fix the
        shared summary leaves out."""
        for account, entry in machine.accounts.items():
            doc = doctor.read_cached(self.vault, machine.host, account)
            if not isinstance(doc, dict):
                continue
            for check in doc["checks"]:
                if check["status"] == status and (check["id"] != _VERSION or _VERSION in (*entry.failed, *entry.warned)):
                    yield {"account": account, "name": _check_name(check["id"]), "status": status,
                           "detail": check.get("detail"), "fix": check.get("fix"), "checked_at": doc["generated_at"]}

    def _access_change(self) -> Iterator[dict[str, Any]]:
        line = access.approval_line(self.vault, self.manifest, self.lock)
        if line:
            said = map(accesspage.in_words, self._access_diff(self.lock)) if isinstance(self.lock, access.AccessTable) else [line]
            detail = "\n".join(said)
            yield _item("access", "An access change waits for your approval", detail)

    def _update(self) -> Iterator[dict[str, Any]]:
        if self.update["state"] in updates.WAIT:
            yield _item("update", self.update["line"], None, state=self.update["state"], button=self.update["button"])

    def _waits_as_an_update(self, problem: dict[str, Any]) -> bool:
        """Whether doctor's check says what `_update` says with a button."""
        return problem["name"] == _check_name(_VERSION) and self.update["state"] in updates.WAIT

    def _blocked(self) -> Iterator[dict[str, Any]]:
        for project in self.project_entries:
            if project.blocked:
                yield _item("blocked", f"{project.name} is blocked", project.blocked, note=self.note(project.rel),
                            project=project.name)

    def _quiet_machines(self) -> Iterator[dict[str, Any]]:
        """Never this machine: opening the page checks it."""
        for machine in self.machines:
            if machine.this_machine or machine.state not in ("silent", "never"):
                continue
            last = max((entry.checked_at for entry in machine.accounts.values()), default=None)
            title = f"{machine.host} has never reported" if last is None else f"{machine.host} has stopped reporting"
            yield _item("machine", title, self._report_again(machine.host), command=RUN_DOCTOR, host=machine.host,
                        checked_at=last)

    def _report_again(self, host: str) -> str:
        """A machine on an older version runs doctor and still reports
        nothing; a renamed one keeps its old entry in the manifest."""
        return (f"{_run_there(host, f', with Erudition {REPORTS_SINCE} or newer')}\n"
                f"If {host} was renamed or is gone, remove [hosts.{host}] from {self.manifest_path}.")

    def _drafts(self) -> Iterator[dict[str, Any]]:
        found, unread = self.waiting_drafts()
        for warning in unread:
            yield _item("error", "Couldn't read a Daily note that may hold drafts", warning.removeprefix("⚠️ "))
        for draft in sorted(found, key=lambda item: item.date):
            parsed = logline.parse_line(draft.line)
            if parsed is not None:
                yield _item("draft", parsed.what, parsed.outcome, note=self.note(draft.path), id=draft.id,
                            date=draft.date, project=_link_name(parsed.project), what=parsed.what,
                            outcome=parsed.outcome, account=parsed.account, line=draft.line)

    def activity(self) -> dict[str, Any]:
        """The Log by day and project: `auto:git` lines fold into a commit
        count, every other line is listed and never merged (D9)."""
        entries = self.log
        days: dict[dt.date, dict[str, dict[str, Any]]] = {}
        keys: dict[str, str] = {}
        listed: set[tuple[dt.date, str]] = set()
        for entry in entries:
            parsed = logline.parse_line(entry.line)
            name = _link_name(entry.project or "")
            rel = self.scan.resolver.resolve(entry.project) if entry.project else None
            group = days.setdefault(entry.date, {}).setdefault(name, {
                "name": name, "note": self.note(rel) if rel else None, "lines": [], "commits": 0})
            commits = _COMMITS.match(parsed.what) if parsed and parsed.source == "auto:git" else None
            if commits:
                group["commits"] += int(commits[1])
                continue
            key = parsed.id if parsed and parsed.id else _line_key(entry)
            if parsed and parsed.id and (entry.date, key) in listed:
                continue
            listed.add((entry.date, key))
            keys.setdefault(key, entry.date.isoformat())
            at, what = _time_in(entry), parsed.what if parsed else entry.line.removeprefix("- ")
            group["lines"].append({
                "key": key, "what": _OWN_TIME.sub("", what, count=1) if "T" in at and _OWN_TIME.match(what) else what,
                "outcome": parsed.outcome if parsed else "", "source": parsed.source if parsed else "",
                "account": parsed.account if parsed else "", "at": at})

        if not self.seen.record:
            self.sources.value(self.seen.source, self.seen.last_visit)
            self.sources.reads(self.seen.path)
        visit = self.seen.visit(keys, self.now)
        new_count = 0
        shown = [day for day in days if visit.since and day >= visit.since]
        for day, projects in days.items():
            for line in (line for group in projects.values() for line in group["lines"]):
                line["new"] = line["key"] in visit.new
                new_count += line["new"]
                if line["new"] and day not in shown:
                    shown.append(day)
        unread = self._unread_dailies()
        return {
            "message": self.unread_message(unread) if unread else None,
            "days": [{"date": day.isoformat(), "note": self.note(self.interface.daily_path(day)),
                      "projects": list(days[day].values())} for day in sorted(shown or list(days)[:1], reverse=True)],
            "new_count": new_count,
        }

    def unread_message(self, dailies: list[str]) -> str:
        return f"Couldn't read {', '.join(dailies)}"

    def _unread_dailies(self) -> list[str]:
        unread = []
        scan = self.sources.scan
        for back in range(ACTIVITY_DAYS + 1):
            rel = self.interface.daily_path(self.today - dt.timedelta(days=back))
            if scan.has(rel) if scan else (self.vault / rel).is_file():
                try:
                    _ = scan.text(rel) if scan else dailynote.read(self.vault / rel)
                except (OSError, UnicodeDecodeError):
                    unread.append(rel)
        return unread

    def health_panel(self) -> dict[str, Any]:
        _ = self.manifest
        if not self.has_manifest:
            raise PanelOff(f"the vault has no machine manifest ({self.manifest_path}), so doctor has nothing to check")
        here = self.machines[0]
        own = here.accounts.get(self.account)
        return {
            "machines": [self._machine(machine) for machine in self.machines],
            "problems": [*self._problems(here, "fail"), *self._problems(here, "warn")],
            "doctor_checked_at": own.checked_at if own else None,
            "lint": self._lint_counts(),
            "pin": self.pin,
            "installed": erudition.__version__,
        }

    def _machine(self, machine: health.MachineHealth) -> dict[str, Any]:
        doc = dataclasses.asdict(machine)
        for entry in doc["accounts"].values():
            for key in ("failed", "warned"):
                entry[key] = [_check_name(check) for check in entry[key]]
        return doc

    def _lint_counts(self) -> dict[str, Any] | None:
        """The last lint run's counts and its time; None when there was none."""
        path = lint._state_path(self.vault, self.lint_state)
        self.sources.file(path)
        state = lint.read_state(self.vault, self.lint_state)
        if state is None:
            return None
        written = dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc)
        return {"errors": state["errors"], "warnings": state["warnings"], "checked_at": written.strftime(doctor.CACHE_TIME)}

    def access_panel(self) -> dict[str, Any]:
        line, lock = access.approval_line(self.vault, self.manifest, self.lock), self.lock
        if isinstance(lock, access.LockProblem):
            if line is None:
                raise PanelOff("one account, nothing to show")
            return {"state": "error", "message": line, "fix": APPROVE}
        return {
            "in_force": [_in_force(spec) for spec in sorted(lock.accounts.values(),
                                                           key=lambda spec: spec.id != access.PERSONAL)],
            "pending_lines": self._access_diff(lock) if line else [],
        }

    def _access_diff(self, lock: access.AccessTable) -> list[str]:
        return access_cli.diff_lines(lock, self.manifest.access)

    def waiting(self, live: Live) -> dict[str, Any]:
        """Waiting on you, in `WAITING_KINDS` order: a thread that waits on
        an answer first, a source that couldn't be read next. Each of
        `WAITING_CAPPED` shows its first `WAITING_SHOWN`; `totals` counts
        every kind whole."""
        asked = [{"kind": "question", "title": f"{row['title']} is waiting on your answer",
                  "question": live.questions.get(row["thread"]), "thread": row["thread"], "link": row.get("link"),
                  "project": row["project"]["name"] if row.get("project") else None}
                 for row in live.rows if row["state"] == "waiting"]
        found = sorted([*asked, *self.needs_you()["items"]], key=lambda item: WAITING_KINDS.index(item["kind"]))
        totals = {kind: sum(item["kind"] == kind for item in found) for kind in WAITING_KINDS}
        shown = [item for kind in WAITING_KINDS for item in [one for one in found if one["kind"] == kind][
            :WAITING_SHOWN if kind in WAITING_CAPPED else None]]
        return {"items": shown, "totals": totals, "total": len(found)}

    def rail(self, live: Live, waiting: dict[str, Any]) -> dict[str, Any]:
        """The side rail: counts, the viewer's projects with their threads
        and objectives, its machines, whose page it is, and what couldn't
        be found for its threads. `opens_pages` stands there once a machine's
        page can be opened from another machine."""
        pages, paired = self._other_pages()
        return {
            "counts": {"memories": len(live.memories), "log_today": self._log_today(), "health_to_fix": self._to_fix(),
                       "new": len(self.new_items(live)), "waiting": waiting.get("total", 0),
                       "near": sum(1 for row in live.rows if row.get("near"))},
            "projects": [self._rail_project(entry, live.rows) for entry in self._rail_entries()],
            "machines": [{"name": machine.host, "this_machine": machine.this_machine, "state": machine.state,
                          "threads": sum(row["machine"] == machine.host for row in live.rows) if machine.this_machine else None,
                          "last_seen": max((entry.checked_at for entry in machine.accounts.values()), default=None),
                          **({} if machine.this_machine else {"has_page": machine.host in pages, "paired": machine.host in paired})}
                         for machine in self.machines],
            **({"opens_pages": True} if door.RELEASED else {}),
            "account": {"vault": self.vault.name, "name": self.account, "reads": self.reads()},
            "capture": self.sources.value("inbox", functools.partial(
                capture.has_inbox, self.vault, self.view and dataclasses.replace(self.view, scan=None))),
            "problems": live.problems,
        }

    def reads(self) -> int | None:
        """How many zones the viewer reads; None for the personal account, which reads everything."""
        return None

    def pin_if_other(self) -> str | None:
        """The Erudition version the vault expects, when it isn't this one."""
        try:
            pin = self.pin
        except Exception:  # noqa: BLE001
            return None
        return pin if pin and pin != erudition.__version__ else None

    def _to_fix(self) -> int:
        return sum(len(entry.failed) + len(entry.warned) for machine in self.machines for entry in machine.accounts.values())

    def _log_today(self) -> int | None:
        """Today's Log lines; None where the vault has no Log to count."""
        try:
            return sum(1 for entry in self.log if entry.date == self.today)
        except PanelOff:
            return None

    def _rail_entries(self) -> list[render.Entry]:
        try:
            return sorted(self.project_entries, key=lambda entry: entry.name.casefold())
        except PanelOff:
            return []

    def _rail_project(self, entry: render.Entry, rows: list[dict[str, Any]]) -> dict[str, Any]:
        states = [row["state"] for row in rows if (row.get("project") or {}).get("path") == entry.rel]
        state = next((one for one in ("waiting", "working", "idle") if one in states), None)
        count = states.count(state) if state else 0
        return {"letter": entry.name[:1].upper(), "name": entry.name, "path": entry.rel,
                "threads": f"{count} thread{'s' if count > 1 else ''} {state}" if state else None,
                "done": sum(task.done for task in entry.tasks), "total": len(entry.tasks)}

    def new_items(self, live: Live) -> list[dict[str, Any]]:
        """What came since the viewer's mark, newest first (`new_since`)."""
        since = live.marked or self.now - dt.timedelta(days=NEW_DAYS)
        day, decided = since.date().isoformat(), live.decided.isoformat() if live.decided else ""
        found = [item for item in (_new_memory(memory, self.now.tzinfo) for memory in live.memories) if _after(item["at"], since)]
        for item in found if live.marked is None else ():
            self.sources.changes_at(_moment(item["at"]) + dt.timedelta(days=NEW_DAYS))
        found += self._decisions(lambda at: at >= day and at > decided)
        return sorted(found, key=lambda item: (item["at"][:10], item["at"]), reverse=True)

    def _decisions(self, is_new: Callable[[str], bool]) -> Iterator[dict[str, Any]]:
        """The decisions of the readable project notes whose day `is_new`,
        and those of their spill notes: notes beside one whose name holds
        "Decisions". `side` marks one of the latter, which has no project's
        page."""
        spills = [rel for rel in self.scan.notes if "decisions" in rel.rpartition("/")[2][:-3].casefold()]

        def new(rel: str, lines: list[str], project: str) -> Iterator[dict[str, Any]]:
            for one in decisionline.of_note(rel, lines, nested=True):
                if one.day and is_new(one.day):
                    yield _new_decision(one, project)

        for entry in self._rail_entries():
            note = self.scan.notes.get(entry.rel)
            folder = entry.rel.rpartition("/")[0]
            for rel in spills:
                if rel.rpartition("/")[0] == folder and rel != entry.rel and self.note(rel) is not None:
                    yield from ({**item, "side": True} for item in new(rel, self.scan.notes[rel].lines, entry.name))
            yield from new(entry.rel, [note.lines[i] for i, _ in note.section("Decisions")] if note else [], entry.name)

    def projects(self) -> dict[str, Any]:
        entries = sorted(self.project_entries, key=lambda entry: _STATUS_ORDER.get(entry.status, 2))
        return {"projects": [{
            "name": entry.name, "note": self.note(entry.rel), "status": entry.status, "blocked": entry.blocked,
            "next": [task.text for task in entry.open_tasks[:NEXT_OBJECTIVES]], "open_count": len(entry.open_tasks),
            "next_count": sum(task.bucket not in _NOT_NEXT for task in entry.open_tasks),
            "board": dataclasses.asdict(entry.board) if entry.board else None,
        } for entry in entries]}


class _AccountHome(_Home):
    """The page of an account that isn't personal."""

    view: access.AccountView

    def __init__(self, config: EruditionConfig, now: dt.datetime, seen: SeenStore, view: access.AccountView,
                 sources: Sources | None = None):
        super().__init__(config, now, seen, sources)
        self.view, self.account = view, view.account
        self.lint_state = f"lint-{view.account}"
        self.advice = f"Run `{_doctor_command(view.account)}` from the personal account."

    def off(self, exc: PanelOff) -> str:
        return "This vault doesn't set this part up."

    def reason(self, exc: Exception) -> str:
        return scoped_error(self.vault, self.view.account, exc)

    def note(self, rel: str) -> dict[str, str] | None:
        return super().note(rel) if self.view.may(rel, "read") else None

    @cached_property
    def project_entries(self) -> list[render.Entry]:
        """Without boards: one is read from the project's repo, which has
        access rules of its own."""
        return [dataclasses.replace(entry, board=None) for entry in self.model.projects if self.view.may(entry.rel, "read")]

    def log_entries(self) -> list[logline.LogEntry]:
        """The lines `recent_log` shows the account."""
        projects = set(self.view.projects(self.interface.folders.projects))
        return logline.read_log_lines(self.vault, self.interface, projects, ACTIVITY_DAYS, today=self.today,
                                      scan=self.sources.scan)

    def waiting_drafts(self) -> tuple[list[pending.Pending], list[str]]:
        found, unread = super().waiting_drafts()
        return pending.scope_lines(found, self.view, self.interface.folders.projects), pending.unread_count(unread)

    def _drafts(self) -> Iterator[dict[str, Any]]:
        """A project whose note can't be read now counts as none."""
        for note in pending.unread_projects(self.view, self.interface.folders.projects):
            if self.view.may(note, "read"):
                yield _item("error", f"Couldn't read the note of {Path(note).stem}", "Its drafts aren't listed until it can be read.",
                            project=Path(note).stem)
            else:
                yield _item("error", "Couldn't read a project's note", "Its drafts aren't listed until it can be read.")
        yield from super()._drafts()

    def unread_message(self, dailies: list[str]) -> str:
        return "Some Daily notes couldn't be read; their lines aren't listed."

    def need_sources(self) -> list[tuple[str, Callable[[], Iterator[dict[str, Any]]]]]:
        return [("doctor's results", self._failed_checks), ("this machine's version", self._update), ("blocked projects", self._blocked),
                ("drafts", self._drafts)]

    def read_machines(self) -> list[health.MachineHealth]:
        """This machine, and each other one that reported on this account.
        The state is the account's own."""
        own = []
        for machine in super().read_machines():
            entry = machine.accounts.get(self.view.account)
            if entry is not None:
                own.append(dataclasses.replace(machine, state=self._state(entry), accounts={self.view.account: entry}))
            elif machine.this_machine:
                own.append(dataclasses.replace(machine, state="never", erudition=None, accounts={}))
        return own

    def _state(self, entry: health.AccountHealth) -> health.State:
        return "silent" if self._is_silent([entry]) else _state_of([entry])

    def _problems(self, machine: health.MachineHealth, status: doctor.Status) -> Iterator[dict[str, Any]]:
        """By name only: a check's detail and fix can quote the whole
        machine's setup."""
        for account, entry in machine.accounts.items():
            for check in entry.failed if status == "fail" else entry.warned:
                yield {"account": account, "name": _check_name(check), "status": status, "detail": self.advice,
                       "fix": None, "checked_at": entry.checked_at}

    def _failed_checks(self) -> Iterator[dict[str, Any]]:
        for machine in self.machines:
            if machine.state == "silent" and not machine.this_machine:
                continue
            where = "this machine" if machine.this_machine else machine.host
            for problem in self._problems(machine, "fail"):
                if machine.this_machine and self._waits_as_an_update(problem):
                    continue
                yield _item("check", f"{problem['name']} failed on {where}", self.advice, fix=None, host=machine.host,
                            account=problem["account"], checked_at=problem["checked_at"])

    def access_panel(self) -> dict[str, Any]:
        return {"in_force": [_in_force(self.view.table.accounts[self.view.account])], "pending_lines": []}

    def reads(self) -> int | None:
        return sum("read" in grant.allow for grant in self.view.table.accounts[self.view.account].grants)


NEW_DAYS = 7
NEW_LISTED = 200
NEW_BYTES = 99_000
"""What the listed ones take together at most, so that the part that holds
them stays under 100 KB: a line can be as long as its writer liked."""
MARK_STORE = "ui-marked.json"


def new_since(config: EruditionConfig, now: dt.datetime, view: access.AccountView | None, live: Live,
              sources: Sources | None = None) -> dict[str, Any]:
    """What is new since the viewer's mark (D17), or in the last `NEW_DAYS`
    without one: memories it may read whose `created` (else the file's time)
    is after the mark, and dated Decisions of project notes it may read on or
    after the mark's day. The newest ones (`_listed`), the total, the mark
    they are new since (None: the last `days`), and `days`, `NEW_DAYS`, with a
    panel's `state`: what can't be read leaves no items and says why."""
    seen = SeenStore(config.vault_path, view.account if view else access.PERSONAL)
    page = _page_of(config, now, seen, view, sources)

    def found() -> dict[str, Any]:
        items = page.new_items(live)
        return {"items": _listed(items), "total": len(items)}

    return {"items": [], "total": 0, **page.panel(found), "marked_at": live.marked.isoformat() if live.marked else None,
            "days": NEW_DAYS}


def _listed(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The first `NEW_LISTED`, or as many as `NEW_BYTES` hold, but one at
    least."""
    left = NEW_BYTES
    for place, item in enumerate(items[:NEW_LISTED]):
        left -= len(json.dumps(item, ensure_ascii=False).encode(errors="replace")) + len(", ")
        if left < 0 and place:
            return items[:place]
    return items[:NEW_LISTED]


def _new_memory(memory: dict[str, Any], zone: dt.tzinfo | None) -> dict[str, Any]:
    """A memory's moment is its `created`, else its file's time. A `created`
    with a day alone takes the earlier of the file's time and the end of
    that day in `zone`, the server's own (the day its user meant): the page
    and the mark need a moment, since a bare day is how a decision is told
    apart."""
    created = str(lint.parse_frontmatter(str(memory.get("text", "")).removeprefix("\ufeff"))[0].get("created"))
    at = (min(_day_end(created, zone), memory["modified"], key=dt.datetime.fromisoformat) if _is_day(created)
          else created if _is_time(created) else memory["modified"])
    return {"kind": "memory", "title": memory["title"], "path": None, "project": None, "at": at, "id": memory["id"]}


def _is_time(text: str) -> bool:
    try:
        dt.datetime.fromisoformat(text)
    except ValueError:
        return False
    return True


def _is_day(text: str) -> bool:
    return len(text) == 10 and _is_time(text)


def _day_end(day: str, zone: dt.tzinfo | None) -> str:
    return dt.datetime.combine(dt.date.fromisoformat(day), dt.time(23, 59, 59), zone or dt.timezone.utc).isoformat()


def _after(at: str, since: dt.datetime) -> bool:
    return _moment(at) > since


def _moment(at: str) -> dt.datetime:
    """A time without a zone is UTC."""
    when = dt.datetime.fromisoformat(at)
    return when if when.tzinfo else when.replace(tzinfo=dt.timezone.utc)


def _new_decision(one: decisionline.Decision, project: str) -> dict[str, Any]:
    """Its title is what was decided; with `aside`, `why` and `beat` it holds
    all that its line says."""
    return {"kind": "decision", "title": one.decided, "path": one.rel, "project": project, "at": one.day, "id": one.id,
            "aside": one.aside, "why": one.why, "beat": one.beat}


class MarkStore:
    """The moment this machine's viewer last marked what is new as seen, in
    `.erudition/ui-marked.json`, or `ui-marked-<account>.json` for an
    account that isn't personal (as `SeenStore` names its files), and the
    newest decision day the page showed then: a decision has a day and no
    time, so decisions through that day are seen. A file that can't be
    read is no mark."""

    def __init__(self, vault: Path, account: str = access.PERSONAL):
        self.vault = vault
        self.path = vault / dailynote.WORKDIR / (MARK_STORE if account == access.PERSONAL else f"ui-marked-{account}.json")

    def read(self) -> dt.datetime | None:
        return self._marked(dailynote.read_json(self.path))

    def decided(self) -> dt.date | None:
        return self._decided(dailynote.read_json(self.path))

    @staticmethod
    def _marked(record: dict[str, Any]) -> dt.datetime | None:
        try:
            marked = dt.datetime.fromisoformat(record["marked_at"])
        except (KeyError, TypeError, ValueError):
            return None
        return marked if marked.tzinfo else None

    @staticmethod
    def _decided(record: dict[str, Any]) -> dt.date | None:
        try:
            return dt.date.fromisoformat(record["decided"])
        except (KeyError, TypeError, ValueError):
            return None

    def mark(self, at: dt.datetime, now: dt.datetime, decided: dt.date | None = None) -> dt.datetime:
        """Mark `at`, the newest memory the page showed, never later than
        `now` and never before the mark already kept, with `decided`, the
        newest decision day it showed, never before the day kept; written in
        one rename, one mark at a time."""
        dailynote.ensure_workdir(self.vault / dailynote.WORKDIR)
        with logline.file_lock(self.path.with_suffix(".lock")):
            before = dailynote.json_to_change(self.path)
            kept, kept_day = self._marked(before), self._decided(before)
            marked = min(at, now) if kept is None else max(kept, min(at, now))
            day = max(filter(None, (kept_day, decided)), default=None)
            record = {"marked_at": marked.isoformat()} | ({"decided": day.isoformat()} if day else {})
            dailynote.write_atomic(self.vault, self.path, json.dumps(record) + "\n")
        return marked


def scoped_error(vault: Path, account: str, why: Exception | str) -> str:
    """The sentence a page that isn't personal shows for a failure. What
    failed goes to the refusal log: the text can quote a note, a path or
    another account."""
    rule = why if isinstance(why, str) else f"{type(why).__name__}: {why}"
    refusals.record(vault, account=account, action="ui", path="", zone=None, rule=rule, surface="ui")
    return where_the_error_is(account)


def where_the_error_is(account: str) -> str:
    return f"The full error is in `erudition access show {account}`, from the personal account."


def _in_force(spec: access.AccountSpec) -> dict[str, Any]:
    return {"account": spec.id, "everything": spec.id == access.PERSONAL,
            "zones": [{"zone": grant.zone, "allow": list(grant.allow)} for grant in spec.grants]}


def _item(kind: str, title: str, detail: str | None, note: dict[str, str] | None = None, command: str | None = None,
          **more: Any) -> dict[str, Any]:
    return {"kind": kind, "title": title, "detail": detail or None, "note": note, "command": command, **more}


def _link_name(target: str) -> str:
    """The note name a link shows: no folder, alias or heading."""
    return lint.link_target(target).rsplit("/", 1)[-1]


def _state_of(results: Collection[health.AccountHealth]) -> health.State:
    return "failed" if any(entry.failed for entry in results) else "warn" if any(entry.warned for entry in results) else "ok"


def _check_name(check: str) -> str:
    """A check's shown name; its ID for one only a newer version knows."""
    name = doctor.CHECK_IDS.get(check, check)
    return name[:1].upper() + name[1:]


def _doctor_command(account: str) -> str:
    return RUN_DOCTOR if account == access.PERSONAL else f"{RUN_DOCTOR} --scope {account}"


def _utc(stamp: str) -> dt.datetime:
    return dt.datetime.strptime(stamp, doctor.CACHE_TIME).replace(tzinfo=dt.timezone.utc)


def _time_in(entry: logline.LogEntry) -> str:
    """The line's day, with the time when the line starts with one."""
    found = _LINE_TIME.match(entry.line)
    return f"{entry.date}T{int(found[1]):02}:{found[2]}" if found else entry.date.isoformat()


def _line_key(entry: logline.LogEntry) -> str:
    return hashlib.sha256(f"{entry.date} {entry.line}".encode()).hexdigest()[:16]


@dataclasses.dataclass(frozen=True)
class Visit:
    """`new`: keys no earlier visit showed. `since`: the previous visit's day."""

    new: set[str]
    since: dt.date | None


class SeenStore:
    """Which Log lines this machine's page has shown, in
    `.erudition/ui-seen.json`, or `ui-seen-<account>.json` for an account
    that isn't personal. `baseline` holds what earlier visits showed,
    `shown` adds this one's. A store that can't be read or written makes
    nothing new. One that doesn't `record` answers as the last visit left
    it and writes nothing, whatever time has passed: a poll and a kept
    document are no visit. `shown` is then what it was asked about."""

    def __init__(self, vault: Path, account: str = access.PERSONAL, record: bool = True):
        self.vault, self.record = vault, record
        name = SEEN_STORE if account == access.PERSONAL else f"ui-seen-{account}.json"
        self.path = vault / dailynote.WORKDIR / name
        self.source = "seen", account
        """What a document's `Sources` calls `last_visit`."""
        self.shown: dict[str, str] | None = None
        self._left: tuple[Stamp | None, tuple[dict[str, str], str] | None] | None = None

    def visit(self, keys: dict[str, str], now: dt.datetime) -> Visit:
        """Record that the page shows `keys` (line key to its day, ISO)."""
        self.shown = keys
        try:
            if not self.record:
                known, since = self.last_visit() or (keys, now.date().isoformat())
                return Visit(keys.keys() - known.keys(), dt.date.fromisoformat(since))
            with logline.file_lock(self.path.with_suffix(".lock")):
                return self._visit(keys, now)
        except (OSError, ValueError):
            return Visit(set(), None)

    def last_visit(self) -> tuple[dict[str, str], str] | None:
        """What the visits before the last one had shown, and the day of the
        one before it; None before the first. The file is read when it
        changed."""
        found = changes.stamp(self.path)
        if self._left is None or self._left[0] != found:
            store = self._read(dailynote.read_json)
            self._left = found, (store["baseline"], store["previous_visit"]) if store else None
        return self._left[1]

    def _visit(self, keys: dict[str, str], now: dt.datetime) -> Visit:
        today = now.date().isoformat()
        store = self._read(dailynote.json_to_change) or {"baseline": keys, "shown": keys, "visit": today, "previous_visit": today,
                                 "last_build": now.isoformat()}
        if abs(now - dt.datetime.fromisoformat(store["last_build"])) > NEW_VISIT_AFTER:
            store |= {"baseline": store["shown"], "previous_visit": store["visit"], "visit": today}
        new = keys.keys() - store["baseline"].keys()
        oldest = (now.date() - dt.timedelta(days=ACTIVITY_DAYS)).isoformat()
        store |= {"schema": _SEEN_SCHEMA, "last_build": now.isoformat(),
                  "baseline": {key: day for key, day in store["baseline"].items() if day >= oldest},
                  "shown": {key: day for key, day in (store["shown"] | keys).items() if day >= oldest}}
        dailynote.write_atomic(self.vault, self.path, json.dumps(store, indent=1, sort_keys=True) + "\n")
        return Visit(new, dt.date.fromisoformat(store["previous_visit"]))

    def _read(self, by: Callable[[Path], dict[str, Any]]) -> dict[str, Any] | None:
        """None for a store that is missing or of another shape: this visit
        starts a fresh one."""
        store = by(self.path)
        try:
            dt.date.fromisoformat(store["previous_visit"])
            dt.date.fromisoformat(store["visit"])
            aware = dt.datetime.fromisoformat(store["last_build"]).tzinfo is not None
        except (KeyError, TypeError, ValueError):
            return None
        tables = (store.get("baseline"), store.get("shown"))
        if store.get("schema") != _SEEN_SCHEMA or not aware or not all(
                isinstance(table, dict) and all(isinstance(day, str) for day in table.values()) for table in tables):
            return None
        return store
