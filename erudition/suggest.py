"""Grant suggestions: the vault files that granted notes link to.

When a grant widens, the notes it newly reaches (source notes, in a source
zone) may link to files its readers still can't read (targets). `scan`
reads every source note once, with `lint.parse_note`, and resolves its wiki
links and embeds with `lint.Resolver` over the vault's file set. Heading and
block links count as their note; code, markdown links, `aliases` and URLs
don't. One hop: a target is never scanned for links of its own.

`classify` then sorts each target against an access table:

| Target | Kind | Offered as |
|---|---|---|
| no zone claims it | `personal` | the path joins the source zone's `notes` |
| in a `shared/*` zone Z | `zone Z` | `read` on Z for each reader without `read` on Z |
| in Z, blocked only by a reader's own `deny` | `denied` | reported: grant by hand |
| in a `professional/*` zone | `another org's zone` | reported: grant by hand |
| matches no file, or only inside a dot folder | `unresolved` | reported |
| a basename matching several files | `ambiguous` | reported: grant by hand |
| under `access.HARD_DENY` | `never grantable` | reported |

A target in the source zone itself, or one every reader may read
(`access.decide`, so per-account `deny` applies), is skipped. Readers are
the non-personal accounts holding `read` on the source zone. Nothing here
writes: `erudition access` prompts and applies.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from erudition import access, lint
from erudition.access import PERSONAL, AccessTable
from erudition.manifest import path_under

UNRESOLVED = "unresolved"
AMBIGUOUS = "ambiguous"
NEVER_GRANTABLE = "never grantable"
OTHER_ORG = "another org's zone"
DENIED = "denied"
PERSONAL_KIND = "personal"

REPORT_LABELS = {
    UNRESOLVED: "unresolved",
    AMBIGUOUS: "ambiguous: grant by hand",
    NEVER_GRANTABLE: "never grantable",
    OTHER_ORG: "another org's zone: grant by hand",
    DENIED: "denied by an account's deny list: grant by hand",
}

_URL_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")
_ALIASES_RE = re.compile(r"^aliases\s*:")

Readers = Callable[[AccessTable, str], tuple[str, ...]]


@dataclass(frozen=True)
class Link:
    """A resolved, grantable target and the source notes in `source_zone`
    that link it."""

    source_zone: str
    target: str
    sources: tuple[str, ...]


@dataclass(frozen=True)
class Report:
    """A target that is never offered, with the source notes linking it.
    `target` is the vault path, or the link text when it didn't resolve to
    one file."""

    kind: str
    target: str
    sources: tuple[str, ...]

    def line(self) -> str:
        return f"{self.target}: {REPORT_LABELS[self.kind]} (linked from {', '.join(self.sources)})"


@dataclass(frozen=True)
class Scan:
    links: tuple[Link, ...]
    reports: tuple[Report, ...]


@dataclass(frozen=True)
class ZoneOffer:
    """`read` on shared zone `zone` for `readers`, because source notes link
    `targets` in it."""

    zone: str
    targets: tuple[str, ...]
    readers: tuple[str, ...]
    sources: tuple[str, ...]


@dataclass(frozen=True)
class PersonalOffer:
    """Personal file `target` joining `source_zone`'s notes."""

    source_zone: str
    target: str
    sources: tuple[str, ...]


Offer = ZoneOffer | PersonalOffer


@dataclass(frozen=True)
class Findings:
    zone_offers: tuple[ZoneOffer, ...]
    personal_offers: tuple[PersonalOffer, ...]
    reports: tuple[Report, ...]

    def offers(self) -> list[Offer]:
        """Zone grants by zone ID, then personal targets by path: the prompt order."""
        return [*self.zone_offers, *self.personal_offers]

    def same(self, offer: Offer) -> Offer | None:
        """This run's current form of `offer`, or None once it is moot."""
        if isinstance(offer, ZoneOffer):
            return next((o for o in self.zone_offers if o.zone == offer.zone), None)
        return next((o for o in self.personal_offers
                     if (o.source_zone, o.target) == (offer.source_zone, offer.target)), None)

    def kinds(self) -> dict[str, str]:
        """Each target not skipped, with its kind (`personal`, `zone <Z>`, or a report kind)."""
        out = {r.target: r.kind for r in self.reports}
        out.update({t: f"zone {o.zone}" for o in self.zone_offers for t in o.targets})
        out.update({o.target: PERSONAL_KIND for o in self.personal_offers})
        return dict(sorted(out.items()))


def readers(table: AccessTable, zone_id: str) -> tuple[str, ...]:
    """The non-personal accounts holding `read` on `zone_id`."""
    return tuple(sorted(a.id for a in table.accounts.values() if a.id != PERSONAL and a.allows(zone_id, "read")))


def source_zones(old: AccessTable | None, new: AccessTable) -> list[str]:
    """The zones `new` widens over `old` (None: a first approval): a
    non-personal account newly holds `read` there, or its `notes` gained an
    entry."""
    found: set[str] = set()
    for zone_id, zone in new.zones.items():
        before = old.zones.get(zone_id) if old else None
        if set(zone.notes) - set(before.notes if before else ()):
            found.add(zone_id)
    for account in new.accounts.values():
        if account.id == PERSONAL:
            continue
        was = old.accounts.get(account.id) if old else None
        for grant in account.grants:
            if "read" in grant.allow and not (was and was.allows(grant.zone, "read")):
                found.add(grant.zone)
    return sorted(found)


def _without_aliases(text: str) -> str:
    """`text` with its frontmatter `aliases` property blanked, line count kept."""
    rows = text.replace("\r\n", "\n").split("\n")
    if not rows or rows[0].strip() != "---":
        return text
    end = next((i for i in range(1, len(rows)) if rows[i].strip() in ("---", "...")), None)
    if end is None:
        return text
    i = 1
    while i < end:
        if not _ALIASES_RE.match(rows[i]):
            i += 1
            continue
        rows[i] = ""
        i += 1
        while i < end and (rows[i][:1] in (" ", "\t") or rows[i].lstrip().startswith("-")):
            rows[i] = ""
            i += 1
    return "\n".join(rows)


def scan(vault: Path, table: AccessTable, zones: Iterable[str]) -> Scan:
    """Every link from the notes of `zones`, resolved once over the vault's
    file set (`lint.file_mtimes`, which skips dot folders)."""
    files = lint.file_mtimes(vault)
    resolver = lint.Resolver(files)
    links: dict[tuple[str, str], list[str]] = {}
    reports: dict[tuple[str, str], list[str]] = {}
    for zone_id in sorted(set(zones)):
        entries = table.zones[zone_id].notes
        for rel in sorted(f for f in files if f.endswith(".md") and any(path_under(f, e) for e in entries)):
            try:
                text = (vault / rel).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            note = lint.parse_note(rel, _without_aliases(text), len(text))
            for _embed, raw in note.links:
                target = lint.link_target(raw)
                if not target or _URL_RE.match(target):
                    continue
                found = resolver.matches(target)
                if not found:
                    key = (UNRESOLVED, target)
                elif len(found) > 1:
                    key = (AMBIGUOUS, target)
                elif any(path_under(found[0], entry) for entry in access.HARD_DENY):
                    key = (NEVER_GRANTABLE, found[0])
                else:
                    _add(links, (zone_id, found[0]), rel)
                    continue
                _add(reports, key, rel)
    return Scan(
        tuple(Link(zone, target, tuple(sources)) for (zone, target), sources in sorted(links.items())),
        tuple(Report(kind, target, tuple(sources)) for (kind, target), sources in sorted(reports.items(),
                                                                                         key=lambda kv: kv[0][1])),
    )


def _add(into: dict, key: tuple[str, str], source: str) -> None:
    sources = into.setdefault(key, [])
    if source not in sources:
        sources.append(source)


def classify(vault: Path, table: AccessTable, found: Scan, readers_of: Readers = readers) -> Findings:
    """`found`'s links sorted into offers and reports against `table`."""
    zones: dict[str, tuple[set[str], set[str], set[str]]] = {}
    personal: list[PersonalOffer] = []
    other: dict[str, set[str]] = {}
    denied: dict[str, set[str]] = {}
    for link in found.links:
        zone_id = access.zone_of(table, link.target)
        if zone_id == link.source_zone:
            continue
        blocked = [r for r in readers_of(table, link.source_zone)
                   if not access.decide(table, r, link.target, "read", vault).allowed]
        if not blocked:
            continue
        if zone_id == PERSONAL:
            personal.append(PersonalOffer(link.source_zone, link.target, link.sources))
        elif table.zones[zone_id].kind == "shared":
            lacking = [r for r in blocked if not table.accounts[r].allows(zone_id, "read")]
            if not lacking:
                denied.setdefault(link.target, set()).update(link.sources)
                continue
            targets, who, sources = zones.setdefault(zone_id, (set(), set(), set()))
            targets.add(link.target)
            who.update(lacking)
            sources.update(link.sources)
        else:
            other.setdefault(link.target, set()).update(link.sources)
    reports = [*found.reports, *(Report(OTHER_ORG, t, tuple(sorted(s))) for t, s in other.items()),
               *(Report(DENIED, t, tuple(sorted(s))) for t, s in denied.items())]
    return Findings(
        tuple(ZoneOffer(z, tuple(sorted(t)), tuple(sorted(w)), tuple(sorted(s))) for z, (t, w, s) in sorted(zones.items())),
        tuple(sorted(personal, key=lambda o: (o.target, o.source_zone))),
        tuple(sorted(reports, key=lambda r: (r.target, r.kind))),
    )


def find(vault: Path, table: AccessTable, zones: Iterable[str], readers_of: Readers = readers) -> Findings:
    return classify(vault, table, scan(vault, table, zones), readers_of)


__all__ = [
    "AMBIGUOUS", "DENIED", "NEVER_GRANTABLE", "OTHER_ORG", "PERSONAL_KIND", "UNRESOLVED", "Findings", "Link", "Offer",
    "PersonalOffer", "Report", "Scan", "ZoneOffer", "classify", "find", "readers", "scan", "source_zones",
]
