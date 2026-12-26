"""Settings' "Account and access" as documents for the page: who may do what in
each zone, what a change would open and close, and what became of it.

`ROUTES` is all there is of it on the server. `ui.py` lets a request through
to them in one place only, for the owner's own login on a server the owner
started (`Server.may_change_access`), before it looks at what was sent. The
page sends the actions it wants for accounts and zones of the manifest, the id
of a plan it was shown and the numbers of offers in it; never an account to act
as, a path or a text of the manifest.

`access_plan` makes the plan and applies it. What waited for an approval
already is part of every plan, and is named first. A plan is kept for the login
that asked, `lives` seconds, and one apply uses it up.

The sentences are for a person who knows neither the manifest nor the lock by
name. Every name in them went through `access.shown`.
"""

from __future__ import annotations

import dataclasses
import functools
import hashlib
import re
import secrets
import threading
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from erudition import access, access_plan, suggest
from erudition.access import ACTIONS, PERSONAL, AccessTable
from erudition.access_plan import NAMED, AccessCliError, Moves, Plan, Prescan, Reach
from erudition.changes import Sources
from erudition.interface import InterfaceError
from erudition.manifest import ManifestError, path_under
from erudition.vault import Vault
from erudition.vaultscan import Scan

PREFIX = "/api/access"
REFUSED = "Access can't be changed from here."
AGAIN = "Access changed since you looked. Look again."
OVER = "This is no longer good: it was applied already, another tab looked since, 10 minutes went by, or the page's server started again. Look again."
NOT_LISTED = "Send accounts and zones of the table, each once, with the actions read, write and log."
NOT_OFFERED = "offers are numbers of the files this plan offers."
MOST_ROWS = 2000

_BROKEN = (AccessCliError, ManifestError, InterfaceError, UnicodeError)


class Refusal(Exception):
    """A request that nothing came of: `status` is HTTP's, the text the page's."""

    def __init__(self, status: int, why: str) -> None:
        super().__init__(why)
        self.status = status


@dataclasses.dataclass(frozen=True, repr=False)
class _Kept:
    """A plan that `login` was shown, and may apply `until` then."""

    login: str
    until: float
    plan: Plan
    offers: Mapping[int, suggest.Offer]


class Desk:
    """The one of a server. `applied` is told what the two files are after an
    approval was written."""

    def __init__(self, vault: Path, lives: float, applied: Callable[[access_plan.Digests], None]) -> None:
        self.vault, self.lives, self.applied = vault, lives, applied
        self.lock = threading.Lock()
        self.plans: dict[str, _Kept] = {}

    def table(self, login: str, body: Mapping[str, Any]) -> dict[str, Any]:
        """Who may do what as the manifest has it, with what is in force, and
        what waits. A manifest that can't be used is told of with its reason."""
        try:
            plan = access_plan.plan_approve(self.vault)
        except _BROKEN as exc:
            return {"state": "error", "message": access.shown(str(exc.__cause__ or exc))}
        table, lock = plan.table, plan.lock if isinstance(plan.lock, AccessTable) else AccessTable()
        with_projects = _with_projects(self.vault, table)
        return {
            "state": "ok",
            "accounts": [{"account": spec.id, "allow": _grants(spec), "in_force": _grants(lock.accounts.get(spec.id))}
                         for spec in sorted(table.accounts.values(), key=lambda spec: spec.id) if spec.id != PERSONAL],
            "zones": [{"zone": zone.id, "holds": [access.shown(name) for name in (*zone.notes, *zone.repos, *zone.remotes)],
                       "has_project": zone.id in with_projects} for zone in sorted(table.zones.values(), key=lambda zone: zone.id)],
            "waiting": [in_words(line) for line in _waiting(plan)],
        }


    def plan(self, login: str, body: Mapping[str, Any]) -> dict[str, Any]:
        """What setting each of the body's `grants` to exactly its `allow`
        changes, on top of what waits already. With none it is the approval of
        what waits. The login's plan from before is gone."""
        wanted = _wanted(body)
        with self.lock:
            self.plans = {id: kept for id, kept in self.plans.items() if kept.login != login and kept.until > time.monotonic()}
        try:
            plan = self._planned(wanted)
            offers = _Offers(plan)
            document = {**_changes(plan), **offers.document(), "nothing": not (plan.lines or plan.rewrites)}
        except access_plan.Changed:
            raise Refusal(409, AGAIN) from None
        except _BROKEN as exc:
            raise Refusal(409, access.shown(str(exc))) from None
        id = secrets.token_urlsafe(16)
        with self.lock:
            self.plans[id] = _Kept(login, time.monotonic() + self.lives, plan, offers.taken)
        return {"plan": id, **document}

    def _planned(self, wanted: Mapping[tuple[str, str], list[str]]) -> Plan:
        """The plan, whose offers are the links of all it opens: what waits is
        approved with it, and wouldn't be offered again."""
        if not wanted:
            return access_plan.plan_approve(self.vault)
        plan = access_plan.plan_grants(self.vault, wanted)
        return dataclasses.replace(plan, linking=None)

    def apply(self, login: str, body: Mapping[str, Any]) -> dict[str, Any]:
        """Writes the plan that `login` was shown, with the offers whose
        numbers the body names, and approves it: this once."""
        id, numbers = body.get("plan"), body.get("offers")
        if not isinstance(id, str) or not isinstance(numbers, list) or not all(type(number) is int for number in numbers):
            raise Refusal(400, NOT_OFFERED)
        with self.lock:
            kept = self.plans.get(id)
            if kept is None or kept.login != login or kept.until <= time.monotonic():
                raise Refusal(409, OVER)
            del self.plans[id]
        if not set(numbers) <= set(kept.offers):
            raise Refusal(400, NOT_OFFERED)
        try:
            plan = access_plan.with_offers(kept.plan, [kept.offers[number] for number in numbers])
            outcome = access_plan.apply(plan, approve=True)
        except access_plan.Changed:
            raise Refusal(409, AGAIN) from None
        except _BROKEN as exc:
            raise Refusal(409, access.shown(str(exc))) from None
        self.applied(outcome.after)
        return {"failed": [_done_in_words(line) for line in outcome.failed],
                "lines": [_done_in_words(line) for line in outcome.lines if line not in outcome.failed], "approved": bool(plan.lines)}


def _wanted(body: Mapping[str, Any]) -> dict[tuple[str, str], list[str]]:
    """The body's rows. Whether the manifest has an account or a zone of that
    name, the plan finds out."""
    rows = body.get("grants")
    if not isinstance(rows, list) or len(rows) > MOST_ROWS:
        raise Refusal(400, NOT_LISTED)
    wanted: dict[tuple[str, str], list[str]] = {}
    for row in rows:
        account, zone, allow = (row.get(name) for name in ("account", "zone", "allow")) if isinstance(row, dict) else (None,) * 3
        if not (isinstance(account, str) and isinstance(zone, str) and isinstance(allow, list)
                and all(action in ACTIONS for action in allow) and (account, zone) not in wanted):
            raise Refusal(400, NOT_LISTED)
        wanted[account, zone] = [action for action in ACTIONS if action in allow]
    return wanted


def mark(vault: Path, manifest_path: str, sources: Sources) -> str:
    """Another word once `Desk.table` may say something else, for a page that
    shows the table: made of the manifest, the lock and the projects' notes."""
    files = {path: sources.stamp(path) for path in (vault / manifest_path, vault / access.LOCK_PATH)}
    try:
        texts = sources.made("access is made of", files, lambda: [path.read_bytes() if stamp else b"" for path, stamp in files.items()])
        notes = _projects(sources.scan.setup.declared, sources.scan) if sources.scan else []
    except (OSError, *_BROKEN) as exc:
        sources.part_failed(exc)
        return ""
    return hashlib.sha256(repr((texts, notes)).encode()).hexdigest()[:16]


def _projects(vault: Vault, scan: Scan | None = None) -> list[str]:
    interface = vault.interface
    return access._project_notes(vault.path, interface.folders.projects if interface else access.DEFAULT_PROJECTS_NOTES, scan)


def _with_projects(vault: Path, table: AccessTable) -> set[str]:
    """The zones that hold a project's note: a right to log does something
    there alone. Each zone, when that can't be told."""
    try:
        return {access.zone_of(table, note) for note in _projects(Vault(vault))}
    except (OSError, *_BROKEN):
        return set(table.zones)


def _grants(account: access.AccountSpec | None) -> dict[str, list[str]]:
    return {grant.zone: [action for action in ACTIONS if action in grant.allow] for grant in account.grants} if account else {}


def _waiting(plan: Plan) -> tuple[str, ...]:
    """What the manifest holds unapproved. A vault that says nothing of
    access and has no lock waits for nothing."""
    return () if plan.waiting == ("first approval",) else plan.waiting


def _list(says: str, names: Iterable[str], count: int | None = None) -> dict[str, Any]:
    """A sentence with what it counts, of which at most `NAMED` are named."""
    all_of = [access.shown(name) for name in names]
    return {"says": says, "names": all_of[:NAMED], "count": len(all_of) if count is None else count}


def _changes(plan: Plan) -> dict[str, Any]:
    """What approving `plan` does, in the order it is to be read."""
    waited, all_of = _waiting(plan), plan.lines
    return {
        "waiting": [in_words(line) for line in waited if line in all_of],
        "yours": [in_words(line) for line in all_of if line not in waited],
        "dropped": [in_words(line) for line in waited if line not in all_of],
        "found": _found(plan.hits),
        "opens": list(plan.opens),
        "gains": _moves(plan.gains, "can", " more"),
        "losses": _moves(plan.losses, "can no longer", ""),
        "closed": list(plan.closed_by_map),
    }


def _found(scan: Prescan) -> list[dict[str, Any]]:
    """What the content scan has to say, and what it couldn't look into."""
    hits, unread = len(scan.hits), len(scan.unread)
    return [_list(says, lines) for says, lines in (
        (f"Look at {_counted(hits, 'place')} that may be private:", scan.hits),
        (f"{_counted(unread, 'file or folder', 'files or folders')} couldn't be searched for private things:", scan.unread)) if lines]


def _counted(count: int, one: str, many: str = "") -> str:
    return f"{count} {one if count == 1 else many or f'{one}s'}"


_NOTES = {"read": "read {}", "write": "change {}", "log": "add Log lines about {}"}
_REPOS = {"read": "open {}", "write": "change files in {}"}


def _moves(moves: Moves, can: str, more: str) -> list[dict[str, Any]]:
    """A sentence for each account and action, notes and repos apart."""
    said = []
    for account, by_action in moves.items():
        for action, reach in by_action.items():
            for what, one, count, names in ((_NOTES, "note", reach.count, reach.paths), (_REPOS, "repo", len(reach.repos), reach.repos)):
                if count:
                    counted = f"{count}{more} {one}{'' if count == 1 else 's'}"
                    said.append(_list(f"{account} {can} {what[action].format(counted)}", names, count))
    return said


class _Offers:
    """The linked files a plan offers, each with what taking it opens. Those
    that can be `taken` have a number; the others say why not."""

    def __init__(self, plan: Plan) -> None:
        self.plan, self.taken = plan, dict(enumerate(plan.offers.offers()))

    def document(self) -> dict[str, Any]:
        """Also drops from `taken` what the manifest leaves no room for."""
        others = [report.line() for report in self.plan.offers.reports]
        for number, why in self._without_room().items():
            others.append(f"{', '.join(_targets(self.taken.pop(number)))}: {why}")
        return {"offers": [{"number": number, "from": _list("Linked from", offer.sources), **self._told(offer)} for number, offer in self.taken.items()],
                "others": [_list(f"{_counted(len(others), 'linked file')} can't be added here:", others)] if others else []}

    def _without_room(self) -> dict[int, str]:
        """Why, for each offer that can't be taken. Room is a matter of how
        the manifest spells the zone, so those of one zone are tried at once
        first: there can be hundreds."""
        by_zone: dict[str, list[int]] = {}
        for number, offer in self.taken.items():
            by_zone.setdefault(offer.zone if isinstance(offer, suggest.ZoneOffer) else offer.source_zone, []).append(number)
        return {number: why for numbers in by_zone.values() if self._refused(numbers) for number in numbers if (why := self._refused([number]))}

    def _refused(self, numbers: Iterable[int]) -> str:
        try:
            access_plan.with_offers(self.plan, [self.taken[number] for number in numbers])
        except access_plan.NotOneTable as exc:
            return str(exc)
        return ""

    def _told(self, offer: suggest.Offer) -> dict[str, Any]:
        return self._zone(offer) if isinstance(offer, suggest.ZoneOffer) else self._file(offer)

    @functools.cached_property
    def _notes(self) -> list[str]:
        return access_plan._every_note(self.plan.vault)

    @functools.cached_property
    def _deny_terms(self) -> Sequence[str]:
        return Vault(self.plan.vault).manifest.automation.deny_terms

    def _zone(self, offer: suggest.ZoneOffer) -> dict[str, Any]:
        wider = access_plan.with_offers(self.plan, [offer]).table
        return {"says": f"Let {' and '.join(offer.readers)} read all of {offer.zone}", "holds": _list("Linked files in it", offer.targets),
                "gains": _moves(self._opened(offer, wider), "can then", " more"),
                "found": _found(access_plan.prescan(self.plan.vault, wider, offer.zone, self._deny_terms))}

    def _opened(self, offer: suggest.ZoneOffer, table: AccessTable) -> Moves:
        """What `table`, with the offer taken, opens to the offer's readers,
        who read nothing in its zone yet. `Plan.gains` would judge every note
        of the vault for that."""
        inside = [note for note in self._notes if any(path_under(note, entry) for entry in table.zones[offer.zone].notes)]
        repos = tuple(sorted(name for name, repo in self.plan._repos.items() if repo.after == offer.zone))
        opened = {reader: [note for note in inside if access.decide(table, reader, note, "read", self.plan.vault).allowed] for reader in offer.readers}
        return {reader: {"read": Reach(len(notes), tuple(notes[:NAMED]), repos)} for reader, notes in opened.items()}

    def _file(self, offer: suggest.PersonalOffer) -> dict[str, Any]:
        by = [f"{account.id} ({_named(','.join(grant.allow))})" for account in self.plan.table.accounts.values()
              for grant in account.grants if grant.zone == offer.source_zone]
        let_in = [reader for other in self.taken.values() if isinstance(other, suggest.ZoneOffer) and other.zone == offer.source_zone
                  for reader in other.readers]
        with_them = f", and {' and '.join(let_in)} (read) if you let {'it' if len(let_in) == 1 else 'them'} read {offer.source_zone}" if let_in else ""
        return {"says": f"Add {access.shown(offer.target)} to {offer.source_zone}", "holds": None,
                "gains": [_list(f"Everyone with access to {offer.source_zone} then has it to this file too: {', '.join(by)}{with_them}", ())],
                "found": _found(self.plan.hits_in(offer))}


def _targets(offer: suggest.Offer) -> tuple[str, ...]:
    return offer.targets if isinstance(offer, suggest.ZoneOffer) else (offer.target,)


_ACTION = {"read": "read", "write": "write", "log": "add Log lines"}
_SAYS_OF_ITSELF = {
    "notes": "its notes", "repos": "its repos", "remotes": "its remotes", "label": "its name", "config_dir": "its Claude folder",
    "host_config_dirs": "its Claude folder on one machine", "deny": "what stays closed to it", "github": "its GitHub logins",
    "skills": "its skills", "claude_md": "the template of its CLAUDE.md"}
_NOT_YET = "Nothing was approved yet, so this lists all the access there would be."
_UNREADABLE = "What was approved before can't be read, so this lists all the access there would be."


def _named(actions: str) -> str:
    return ", ".join(_ACTION.get(action, action) for action in actions.split(","))


def in_words(line: str) -> str:
    """A line of `access_plan.diff_lines` as a sentence. One it doesn't know
    stays as it is, so that no change is ever left out."""
    if line.startswith("first approval"):
        return _NOT_YET if line == "first approval" else _UNREADABLE
    if said := re.fullmatch(r"([+~-]) grant (\S+) (\S+) (\S+)(?: -> (\S+))?", line):
        sign, account, zone, was, now = said.groups()
        if sign == "~":
            return f"{account}'s access to {zone} changes to: {_named(now or '')} (before: {_named(was)})"
        return f"{account} {'gets' if sign == '+' else 'loses its'} access to {zone}: {_named(was)}"
    if said := re.fullmatch(r"([+-]) (zone|account) (\S+)", line):
        return f"New {said[2]}: {said[3]}" if said[1] == "+" else f"The {said[2]} {said[3]} goes"
    if said := re.fullmatch(r"~ projects_root (\S+) (.*)", line):
        return f"The projects folder on {said[1]}: {said[2]}"
    if (said := re.fullmatch(r"([+~-]) (\w+) (\S+) (.*)", line)) and said[2] in _SAYS_OF_ITSELF:
        return f"{said[3]}, {_SAYS_OF_ITSELF[said[2]]}{' until now' if said[1] == '-' else ''}: {said[4]}"
    return line


_RULES = r"Rules changed that keep each account out of what isn't its own: \1."
_DONE = tuple((re.compile(form), said) for form, said in (
    (r"Approved: wrote (\S+) \(sha256 \w+\)\.", r"What you approved is kept in \1."),
    (r"The live access table is already approved; nothing changed\.", "There was nothing to approve."),
    (r"The live access table is already approved; nothing changed\. Deny rules: (\d+) change\(s\)\.",
     f"There was nothing to approve. {_RULES}"),
    (r"Deny rules: (\d+) change\(s\)\.", _RULES),
    (r"Deny rules: (\S+) not updated: (.*)", r"The rules that keep \1 out of what isn't its own weren't updated: \2"),
    (r"CLAUDE\.md: re-rendered for (\S+)", r"\1's CLAUDE.md now says what it may do."),
    (r"CLAUDE\.md: (\S+) not re-rendered: (.*)", r"\1's CLAUDE.md wasn't updated: \2"),
    (r"CLAUDE\.md: (\S+) (has no template at .*)", r"\1's CLAUDE.md wasn't updated: \1 \2"),
    (r"Other machines pick it up on their next git pull\.", "Your other machines follow once this has reached them.")))


def _done_in_words(line: str) -> str:
    """A line of an `Outcome` as a sentence; one it doesn't know
    stays as it is."""
    return next((found.expand(said) for form, said in _DONE if (found := form.fullmatch(line))), line)


ROUTES: dict[str, Callable[[Desk, str, dict[str, Any]], dict[str, Any]]] = {
    PREFIX: Desk.table, f"{PREFIX}/plan": Desk.plan, f"{PREFIX}/apply": Desk.apply,
}
