"""One project as the page's project view reads it (v17 D9, T7): its facts,
its work, its activity and its links, in one document. No HTTP here.

`view` is the account that asks, None for the personal one. A project note
it may not read is answered as one that doesn't exist (`reader.NoNote`);
everything inside the document that names a note, a path or a line was
read through the same view, so a note the account may not read leaves no
trace in it, not even in a count.
"""

from __future__ import annotations

import collections
import contextlib
import datetime as dt
import functools
import json
import re
import sqlite3
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from erudition import access, decisionline, git_utils, home, lint, logline, objectives, reader, render, search_index
from erudition.access import AccountView
from erudition.changes import Sources, tag_of
from erudition.config import EruditionConfig
from erudition.interface import Interface
from erudition.manifest import folded, path_under
from erudition.vault import Vault
from erudition.vaultscan import Scan

DECISIONS_SHOWN = 6
IN_THREAD_FROM = 12
ACTIVITY_PAGE = 20
ACTIVITY_DAYS = 28
LINKS_SHOWN = 40
BLAME_SECONDS = 5.0
STAMP_DIGITS = 12

_DONE = re.compile(r"✅\s*(\d{4}-\d\d-\d\d)")
_DUE = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2}):\s*(?=\S)")
_BLAME_LINE = re.compile(r"([0-9a-f]{40}) \d+ \d+(?: \d+)?")
_UNCOMMITTED = "0" * 40


class NotAProject(Exception):
    """A note the viewer may read that the note interface doesn't call a
    project; the text says why."""


def document(config: EruditionConfig, rel: str, view: AccountView | None, now: dt.datetime,
             live: home.Live | Callable[[], home.Live], page: int = 0, sources: Sources | None = None) -> dict[str, Any]:
    """The project note at `rel` as one document. Raises reader.NoNote for a
    note that isn't there or that the viewer may not read, `dailynote.Held`
    for one that can't be read now, NotAProject for one that isn't a project.
    `live` may be how to get it: it is then got
    for a project only."""
    return _Project(config, rel, view, now, live, sources or Sources()).document(page)


def all_objectives(config: EruditionConfig, view: AccountView | None, now: dt.datetime, sources: Sources) -> dict[str, Any]:
    """The objectives of each project the rail lists, in its order: what
    `objectives.read` gives, each item's text once, or an `error` for a note
    that can't be read."""
    page, scan = _waiting_page(config, now, view, sources), sources.scan

    def one(rel: str) -> dict[str, Any]:
        def read() -> dict[str, Any]:
            listed = objectives.read(config.vault_path, rel, view, scan)
            return {**listed, "sections": [{"name": section["name"], "items": [
                {"text": item["text"], **objectives.around(item), "done": item["done"], "depth": item["depth"]} for item in section["items"]]}
                for section in listed["sections"]]}

        try:
            return sources.parts.once(("objectives", rel), scan.raw(rel) if scan else None, read)
        except (OSError, objectives.NoNote) as exc:
            sources.part_failed(exc)
            return {"error": page.reason(exc)}

    return {"projects": [{"name": entry.name, "path": entry.rel, **one(entry.rel)} for entry in page._rail_entries()]}


def decisions(config: EruditionConfig, rel: str, view: AccountView | None, sources: Sources | None = None) -> dict[str, Any]:
    """All decisions of the project note at `rel`, of which `document` gives
    the newest. Raises as that does."""
    sources = sources or Sources()
    return {"items": _Project(config, rel, view, sources.now, home.Live(), sources).decisions or []}


class _Project:
    """One request's project: what several parts read is read once."""

    def __init__(self, config: EruditionConfig, rel: str, view: AccountView | None, now: dt.datetime,
                 live: home.Live | Callable[[], home.Live], sources: Sources):
        self.config, self.view, self.now, self.sources, self.scan = config, view, now, sources, sources.scan
        self.vault = Path(config.vault_path)
        self.files = _files(self.vault, view, self.scan)
        self.rel, _ = self.files.locate(rel, (".md",))
        try:
            text = self.files.text(self.rel)
        except OSError as exc:
            raise reader.unreadable(exc) from None
        self.note = lint.parse_note(self.rel, text, len(text))
        self.interface = (self.scan.setup.declared if self.scan else Vault.of(config)).interface
        _refuse_other_types(self.rel, self.note, self.interface)
        self.name = search_index.stem(self.rel)
        self.live = live() if callable(live) else live

    def document(self, page: int) -> dict[str, Any]:
        decisions, goals, threads = self.decisions, self.objectives, self.threads()
        waiting, activity = self.waiting(), self.activity(page)
        newest = self.activity(0)["items"][:1] if page else activity["items"][:1]
        self.sources.changes_at(dt.datetime.combine(self.now.date() + dt.timedelta(days=1), dt.time()).astimezone())
        return {
            "path": self.rel,
            "name": self.name,
            "title": search_index.page_title(self.rel, self.note),
            "letter": self.name[:1].upper(),
            "day": self.now.date().isoformat(),
            "counts": {"objectives_done": goals["done"] if goals else 0, "objectives_total": goals["total"] if goals else 0,
                       "waiting": waiting["total"], "threads": len(threads),
                       "last_touched": newest[0]["at"] if newest else None},
            "why": _paragraph(self.note, "Why"),
            "state": self.state(),
            "decisions": None if decisions is None else {"items": decisions[:DECISIONS_SHOWN], "total": len(decisions),
                                                         "stamp": _stamp_of(decisions)},
            "waiting": waiting,
            "objectives": goals,
            "threads": threads,
            "activity": activity,
            "links": self.links(),
        }

    def links(self) -> dict[str, Any]:
        """The notes linked from or to the project (`nodes`, the
        `LINKS_SHOWN` with most links of their own), the links between
        them (`edges`), and the notes one step further as bare `points`,
        each tied to the nodes it links with. Only notes the viewer may
        read, in every part and every count."""
        with _Links.of(self.vault, self.files, self.scan) as graph:
            first = graph.neighbours(self.rel) - {self.rel}
            around = {rel: graph.neighbours(rel) - {rel} for rel in first}
            found = graph.titles(first)
        titles = {rel: found.get(rel) or search_index.stem(rel) for rel in first}
        ranked = sorted(first, key=lambda rel: (-len(around[rel]), titles[rel].casefold(), rel))
        shown = ranked[:LINKS_SHOWN]
        kinds = _Kinds(self.vault, self.interface, self.scan)
        further: dict[str, list[str]] = {}
        for rel in shown:
            for other in sorted(around[rel] - first - {self.rel}):
                further.setdefault(other, []).append(rel)
        return {
            "nodes": [{"path": rel, "title": titles[rel], "kind": kinds.of(rel),
                       "links": len(around[rel])} for rel in shown],
            "edges": [list(edge) for edge in sorted({tuple(sorted((rel, other))) for rel in shown for other in around[rel]
                                                     if other in shown})],
            "points": [{"of": sorted(near)} for _, near in sorted(further.items())],
            "total": len(first),
            "more": len(first) - len(shown),
        }

    def activity(self, page: int) -> dict[str, Any]:
        """The project's Log lines, objective ticks and dated decisions,
        newest first, `ACTIVITY_PAGE` a `page`, the total, how many each of
        the last `ACTIVITY_DAYS` `days` has, today last, and the `stamp` of
        them all, which tells a page that has them that one changed. Within a day
        the timed lines lead, newest first; then the untimed Log lines as
        Home lists them, the ticks and the decisions, each in its note's
        order. A tick is left out on a day a Log line holds its text."""
        logs = [_log_item(entry) for entry in self.log_entries()]
        said: dict[str, list[str]] = {}
        for item in logs:
            said.setdefault(item["at"][:10], []).append(_plain(item["text"] + " " + (item["outcome"] or "")))
        goals = self.objectives or {"items": []}
        ticks = [{"kind": "tick", "at": item["done_on"], "text": item["text"], "outcome": None}
                 for item in goals["items"] if item["done"] and item["done_on"]
                 and not (len(_plain(item["text"])) >= IN_THREAD_FROM
                          and any(_plain(item["text"]) in line for line in said.get(item["done_on"], [])))]
        decided = [{"kind": "decision", "at": item["date"], "text": item["decision"], "outcome": None}
                   for item in self.decisions or [] if item["date"]]
        merged = sorted([*logs, *ticks, *decided], key=_newest, reverse=True)
        return {"items": merged[page * ACTIVITY_PAGE:(page + 1) * ACTIVITY_PAGE], "total": len(merged), "page": page,
                "days": self.by_day(merged), "stamp": _stamp_of(merged)}

    def by_day(self, items: list[dict[str, Any]]) -> list[int]:
        counted = collections.Counter(item["at"][:10] for item in items)
        today = self.now.date()
        return [counted[(today - dt.timedelta(days=ago)).isoformat()] for ago in reversed(range(ACTIVITY_DAYS))]

    def log_entries(self) -> list[logline.LogEntry]:
        if self.interface is None:
            return []
        return _log_entries(self.vault, self.interface, self.name, self.view, self.now.date(), self.scan)

    def waiting(self) -> dict[str, Any]:
        """Waiting on you as Home gives it (`home._Home.waiting`: its order,
        its caps and the total), from this project's sources only: its
        threads that wait on an answer, the note's `blocked`, and its drafts
        with what couldn't be read of them."""
        page = _waiting_page(self.config, self.now, self.view, self.sources)
        own = folded(self.name)

        def blocked() -> Iterator[dict[str, Any]]:
            reason = render._text(self.note.frontmatter.get("blocked"))
            if reason:
                yield home._item("blocked", f"{self.name} is blocked", reason, note=page.note(self.rel), project=self.name)

        def is_own(item: dict[str, Any]) -> bool:
            return folded(item["project"]) == own if item.get("project") else item["kind"] == "error"

        def drafts() -> Iterator[dict[str, Any]]:
            return filter(is_own, page._drafts())

        page.need_sources = lambda: [("blocked projects", blocked), ("drafts", drafts)]  # type: ignore[method-assign]
        return page.waiting(home.Live(rows=self.threads(), questions=self.live.questions))

    def in_thread(self, objective: str) -> bool:
        """Whether a thread of this project works on the objective: its title
        holds the objective's whole text, case and runs of spaces aside. The
        day at its start may be missing there, since it can have come after
        the thread. Shorter texts match too many titles to tell, but for one
        that stands there with its day and ends where a word does."""
        shown = _due(objective).get("shown")
        text, dated = _plain(shown or objective), re.compile(rf"{re.escape(_plain(objective))}(?!\w)") if shown else None
        titles = [_plain(row["title"]) for row in self.threads()]
        return any(len(text) >= IN_THREAD_FROM and text in title or dated and dated.search(title) for title in titles)

    def threads(self) -> list[dict[str, Any]]:
        """The listed threads (`/api/active`'s rows) whose project this is."""
        return [row for row in self.live.rows if (row.get("project") or {}).get("path") == self.rel]

    def state(self) -> dict[str, Any] | None:
        found = _paragraph(self.note, "State")
        return None if found is None else {**found, "changed": self.changed("State")}

    def changed(self, title: str) -> str | None:
        """The day the section's lines last changed, by git, in this page's
        time zone; a line not yet committed is the file's own time. None
        without git or a history."""
        start = next(index for index, level, heading in self.note.headings if level == 2 and heading == title)
        end = next((index for index, level, _ in self.note.headings if index > start and level <= 2), len(self.note.lines))
        if end - start < 2:
            return None
        self.sources.stamp(self.vault / ".git" / "index")
        newest = _last_change(self.vault, self.rel, start + 2, end)
        return None if newest is None else dt.datetime.fromtimestamp(newest, self.now.tzinfo).date().isoformat()

    @functools.cached_property
    def decisions(self) -> list[dict[str, Any]] | None:
        """The Decisions' lines and those of the notes they spilled to (notes
        beside this one whose name holds "Decisions", as `home` reads them),
        newest first: dated ones by date, then the ones without a date in
        the order the notes have them. Only one without a date, which has no
        parts, has its `line`. None without the section."""
        if not _has_section(self.note, "Decisions"):
            return None
        listed = [*decisionline.of_project(self.note)]
        for rel in self.spill_notes():
            try:
                text = self.files.text(rel)
            except OSError:
                continue
            listed += decisionline.of_note(rel, text.split("\n")[lint.parse_frontmatter(text)[1]:])
        listed.sort(key=lambda one: one.day or "", reverse=True)
        return [{"id": one.id, "date": one.day, "aside": one.aside, "decision": one.decided, "why": one.why, "beat": one.beat,
                 "line": None if one.day else one.line} for one in listed]

    def spill_notes(self) -> list[str]:
        folder = self.rel.rpartition("/")[0]
        return sorted(rel for rel in self.files.known if rel.rpartition("/")[0] == folder and rel != self.rel
                      and rel.lower().endswith(".md") and "decisions" in search_index.stem(rel).casefold()
                      and not self.files.hidden(rel))

    @functools.cached_property
    def objectives(self) -> dict[str, Any] | None:
        """Open ones by the note's sections, in each those with a day first
        (`_by_due`), then done ones newest first; None without the section.
        `next` is the place of the one that is next (`next_of`). Each has
        its text once: its line, which a tick names, is `before`, `text` and
        `after` in a row, or `line` where a stamp stands in the middle of the
        text. One with a day (`due`) has the text without it as `shown`, and
        one under a ticked one how many open ones it stands under (`inset`)."""
        if not _has_section(self.note, objectives.OBJECTIVES):
            return None
        listed = objectives.read(self.vault, self.rel, self.view, self.scan)
        sections = [[{"text": item["text"], **objectives.around(item), **_due(item["text"]), "done": item["done"],
                      "done_on": _done_on(item["line"]), "section": section["name"], "depth": item["depth"],
                      "in_thread": not item["done"] and self.in_thread(item["text"])} for item in section["items"]]
                    for section in listed["sections"]]
        done = sorted((item for items in sections for item in items if item["done"]), key=lambda item: item["done_on"] or "", reverse=True)
        for of_section in sections:
            _inset(of_section)
        items = [item for items in sections for item in _by_due(items)] + done
        return {"items": items, "next": self.next_of(items), "writable": listed["writable"],
                "sections": [section["name"] for section in listed["sections"]], "done": len(done), "total": len(items)}

    def next_of(self, items: list[dict[str, Any]]) -> int | None:
        """The place of the objective to do next: one whose day is today or
        past, the earliest first; then the first without a day; then the one
        whose day comes first. Never one that is done, in a thread, under
        another, or in a section that Home doesn't count as next."""
        today = self.now.date().isoformat()

        def order(place: int) -> tuple[int, str]:
            due = items[place]["due"]
            return (1, "") if due is None else (0 if due <= today else 2, due)

        return min((place for place, item in enumerate(items) if not (item["done"] or item["in_thread"] or item["depth"])
                    and item["section"] not in home._NOT_NEXT), key=order, default=None)


def _refuse_other_types(rel: str, note: lint.Note, interface: Interface | None) -> None:
    declared = note.frontmatter.get("type")
    kind = declared or (interface.type_for(rel) if interface else None)
    if kind != "project":
        said = f"its type is {kind}" if kind else "it has no type"
        raise NotAProject(f"{rel} isn't a project note: {said}.")


def _has_section(note: lint.Note, title: str) -> bool:
    return any(level == 2 and heading == title for _, level, heading in note.headings)


def _paragraph(note: lint.Note, title: str) -> dict[str, Any] | None:
    """The section's first paragraph as one line, and whether more follows;
    None without the section. A `###` heading ends a paragraph."""
    if not _has_section(note, title):
        return None
    written = note.lines
    lines = [written[index].strip() for index, _ in note.section(title)]
    found: list[str] = []
    rest = iter(lines)
    for line in rest:
        if line and not line.startswith("#"):
            found.append(line)
        elif found:
            break
    return {"text": " ".join(found), "more": any(line for line in rest)}


def _files(vault: Path, view: AccountView | None, scan: Scan | None = None) -> reader._Files:
    """The notes as the viewer knows them: the project note, the notes its
    decisions spilled to, and every note of its links are found here."""
    return reader._Files(vault, view, scan)


def _log_entries(vault: Path, interface: Interface, name: str, view: AccountView | None,
                 today: dt.date, scan: Scan | None = None) -> list[logline.LogEntry]:
    """The project's Log lines of the last `LOG_DAYS` days, newest first:
    for an account only when it may log to the project, as `recent_log`
    has it."""
    if view is not None:
        found = view.project_named(name, interface.folders.projects)
        if found is None:
            return []
        name = found
    return logline.read_log_lines(vault, interface, {name}, reader.LOG_DAYS, today=today, scan=scan)


def _waiting_page(config: EruditionConfig, now: dt.datetime, view: AccountView | None, sources: Sources | None = None) -> home._Home:
    """Home's build for the viewer, whose Waiting on you the project's is."""
    seen = home.SeenStore(config.vault_path, view.account if view else access.PERSONAL, record=False)
    return home._page_of(config, now, seen, view, sources)


_BLAMED: dict[tuple[object, ...], float | None] = {}
BLAMES_KEPT = 256


def _last_change(vault: Path, rel: str, first: int, last: int) -> float | None:
    """When lines `first` to `last` (counted from 1) of the note last
    changed, by `git blame`; a line not yet committed is the file's own
    time. None without git or a history. Kept while the note and the
    repo's index stay as they are: a commit or an edit asks git again."""
    try:
        status = (vault / rel).stat()
    except OSError:
        return None
    try:
        index: int | None = (vault / ".git" / "index").stat().st_mtime_ns
    except OSError:
        index = None
    key = (str(vault), rel, first, last, status.st_mtime_ns, status.st_size, index)
    with contextlib.suppress(KeyError):
        return _BLAMED[key]
    found = _blamed(vault, rel, first, last, status.st_mtime)
    if len(_BLAMED) >= BLAMES_KEPT:
        _BLAMED.clear()
    _BLAMED[key] = found
    return found


def _blamed(vault: Path, rel: str, first: int, last: int, written: float) -> float | None:
    found = git_utils.git_output(vault, "blame", "--porcelain", "-L", f"{first},{last}", "--", rel, timeout=BLAME_SECONDS)
    if found is None:
        tracked = git_utils.git_output(vault, "ls-files", "--", rel, timeout=BLAME_SECONDS)
        return written if tracked == "" else None
    times: dict[str, float] = {_UNCOMMITTED: written}
    shas: list[str] = []
    for line in found.splitlines():
        if head := _BLAME_LINE.match(line):
            shas.append(head[1])
        elif line.startswith("committer-time ") and shas and shas[-1] != _UNCOMMITTED:
            times[shas[-1]] = float(line.split()[1])
    return max((times.get(sha, 0.0) for sha in shas), default=None)


class _Kinds:
    """What a linked note is to the graph: a project note, a memory, a Daily
    note, or a note."""

    def __init__(self, vault: Path, interface: Interface | None, scan: Scan | None = None):
        self.interface = interface
        root = interface.folders.projects if interface else access.DEFAULT_PROJECTS_NOTES
        self.projects = set(access._project_notes(vault, root, scan))

    def of(self, rel: str) -> str:
        if rel in self.projects:
            return "project"
        if self.interface and path_under(rel, self.interface.folders.memory.strip("/")):
            return "memory"
        if self.interface and self.interface.daily_date(rel) is not None:
            return "daily"
        return "note"


_Named = tuple[search_index.Link, frozenset[str]]


def _links_in(note: lint.Note) -> tuple[str, list[_Named]]:
    """The note's title and its links, each with the names it may mean, as
    the search index has them: it leaves out what a very long line holds."""
    read = note if all(search_index._bounded_line(line) == line for line in note.lines) else search_index.parsed(note.rel, note.text)
    title = search_index.page_title(note.rel, read)
    return title, [(search_index.Link(note.rel, title, raw, wiki), frozenset(search_index.link_names(raw, wiki)))
                   for raw, wiki in search_index._links(read)]


def _by_name(pages: dict[str, tuple[str, list[_Named]]]) -> dict[str, list[search_index.Link]]:
    found: dict[str, list[search_index.Link]] = {}
    for _, links in pages.values():
        for link, names in links:
            for name in names:
                found.setdefault(name, []).append(link)
    return found


class _Links:
    """The vault's wikilinks and in-vault markdown links as one viewer may
    follow them: from the caller's `scan`; without one from the search index
    brought up to date once, else read from the notes. A note the viewer may
    not read neither links nor is linked."""

    def __init__(self, files: reader._Files, conn: sqlite3.Connection | None, scan: Scan | None = None):
        self.files, self.conn, self.scan = files, conn, scan
        self.scanned: list[tuple[search_index.Page, list[search_index.Link]]] = []
        if scan:
            self.pages = scan.each("links", _links_in)
            self.named = scan.derived.once("links by name", None, lambda: _by_name(self.pages))
        elif conn is None:
            self.scanned = list(search_index.read_pages(files.vault))

    @classmethod
    @contextlib.contextmanager
    def of(cls, vault: Path, files: reader._Files, scan: Scan | None = None) -> Iterator[_Links]:
        if scan:
            yield cls(files, None, scan)
            return
        with contextlib.ExitStack() as stack:
            try:
                conn: sqlite3.Connection | None = stack.enter_context(search_index.current_index(vault))
            except (search_index.SearchIndexUnavailable, *search_index.FAILED):
                conn = None
            yield cls(files, conn)

    def neighbours(self, rel: str) -> set[str]:
        """The readable notes `rel` links to or that link to it."""
        if self.files.hidden(rel):
            return set()
        out = {found[0] for target, wiki in self._targets(rel) if (found := self.files.note_for(target, wiki, rel))}
        into = {link.source for link in self._named(search_index.stem(rel).lower())
                if link.source != rel and link.source in self.files.known and not self.files.hidden(link.source)
                and (self.files.note_for(link.target, link.wiki, link.source) or ("",))[0] == rel}
        return out | into

    def titles(self, notes: Iterable[str]) -> dict[str, str]:
        wanted = set(notes)
        if self.scan:
            return {rel: self.pages[rel][0] for rel in wanted if rel in self.pages}
        if self.conn is None:
            return {page.path: page.title for page, _ in self.scanned if page.path in wanted}
        rows = self.conn.execute("SELECT pages.path, pages_fts.title FROM pages JOIN pages_fts ON pages_fts.rowid = pages.id")
        return {path: title for path, title in rows if path in wanted}

    def _targets(self, rel: str) -> set[tuple[str, bool]]:
        if self.scan:
            return {(link.target, link.wiki) for link, _ in self.pages[rel][1]} if rel in self.pages else set()
        if self.conn is None:
            return {(link.target, link.wiki) for page, links in self.scanned if page.path == rel for link in links}
        rows = self.conn.execute("SELECT page_links.target, page_links.wiki FROM page_links "
                                 "JOIN pages ON pages.id = page_links.page WHERE pages.path = ?", (rel,))
        return {(target, bool(wiki)) for target, wiki in rows}

    def _named(self, name: str) -> list[search_index.Link]:
        if self.scan:
            return self.named.get(name, [])
        if self.conn is None:
            return [link for _, links in self.scanned for link in links
                    if name in search_index.link_names(link.target, link.wiki)]
        return search_index.links_named(self.conn, name)


def _newest(item: dict[str, Any]) -> tuple[str, bool, str]:
    """An activity item's place, for a sort that keeps the order of equals:
    its day, then a time before none."""
    timed = len(item["at"]) > 10
    return item["at"][:10], timed, item["at"] if timed else ""


def _log_item(entry: logline.LogEntry) -> dict[str, Any]:
    """A Log line as Home shows it: its time when it starts with one, taken
    off its text."""
    parsed = logline.parse_line(entry.line)
    at = home._time_in(entry)
    what = parsed.what if parsed else entry.line.removeprefix("- ")
    if "T" in at and home._OWN_TIME.match(what):
        what = home._OWN_TIME.sub("", what, count=1)
    return {"kind": "log", "at": at, "text": what, "outcome": parsed.outcome if parsed else None}


def _plain(text: str) -> str:
    return " ".join(text.split()).casefold()


def _stamp_of(items: list[dict[str, Any]]) -> str:
    return tag_of(json.dumps(items, ensure_ascii=False))[:STAMP_DIGITS]


def _due(text: str) -> dict[str, str | None]:
    """The day an objective's text begins with, "2026-12-30: look at it", and
    the text without it; any other text has no day."""
    found = _DUE.match(text)
    return {"due": found[1], "shown": text[found.end():]} if found and decisionline.is_a_day(found[1]) else {"due": None}


def _by_due(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A section's open objectives, those with a day first, the earliest at
    the top, then the others as the note has them. One goes with those it
    stands under, whatever its own day, and also where they are done: so a
    tick moves no other one."""
    blocks: list[list[dict[str, Any]]] = []
    for item in items:
        if not blocks or item["depth"] <= blocks[-1][0]["depth"]:
            blocks.append([])
        blocks[-1].append(item)
    return [item for block in sorted(blocks, key=lambda block: block[0]["due"] or "9999-99-99") for item in block if not item["done"]]


def _inset(items: list[dict[str, Any]]) -> None:
    """Notes on each open one of a section, in the note's order, how many
    open ones it stands under, where that isn't its `depth`."""
    above: list[dict[str, Any]] = []
    for item in items:
        del above[item["depth"]:]
        inset = sum(not one["done"] for one in above)
        if not item["done"] and inset != item["depth"]:
            item["inset"] = inset
        above.append(item)


def _done_on(line: str) -> str | None:
    found = _DONE.search(line)
    return found[1] if found else None
