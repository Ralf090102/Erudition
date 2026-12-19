"""One project as the page's project view reads it (v17 D9, T7): its facts,
its work, its activity and its links, in one document. No HTTP here.

`view` is the account that asks, None for the personal one. A project note
it may not read is answered as one that doesn't exist (`reader.NoNote`);
everything inside the document that names a note, a path or a line was
read through the same view, so a note the account may not read leaves no
trace in it, not even in a count.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from erudition import access, home, lint, logline, objectives, reader, render, search_index
from erudition.access import AccountView
from erudition.config import EruditionConfig
from erudition.interface import Interface, load_interface
from erudition.manifest import folded, load_manifest

DECISIONS_SHOWN = 3
IN_THREAD_FROM = 12
ACTIVITY_PAGE = 20

_DECISION = re.compile(r"(?P<date>\d{4}-\d\d-\d\d):\s*(?P<rest>.+)")
_REASON = re.compile(r"\s+Why:\s*")
_BEAT = re.compile(r"\s+Beat:\s*")
_DONE = re.compile(r"✅\s*(\d{4}-\d\d-\d\d)")
_BULLET = re.compile(r"\s*[-*+]\s+(?!\[[ xX]\])(?P<text>.*\S)")


class NotAProject(Exception):
    """A note the viewer may read that the note interface doesn't call a
    project; the text says why."""


def document(config: EruditionConfig, rel: str, view: AccountView | None, now: dt.datetime, live: home.Live,
             page: int = 0) -> dict[str, Any]:
    """The project note at `rel` as one document. Raises reader.NoNote for a
    note that isn't there or that the viewer may not read, NotAProject for
    one that isn't a project."""
    return _Project(config, rel, view, now, live).document(page)


class _Project:
    """One request's project: what several parts read is read once."""

    def __init__(self, config: EruditionConfig, rel: str, view: AccountView | None, now: dt.datetime, live: home.Live):
        self.config, self.view, self.now, self.live = config, view, now, live
        self.vault = Path(config.vault_path)
        self.files = reader._Files(self.vault, view)
        self.rel, path = self.files.locate(rel, (".md",))
        try:
            text = reader._read(path)
        except OSError:
            raise reader.NoNote from None
        self.note = lint.parse_note(self.rel, text, len(text))
        self.interface = load_interface(self.vault, load_manifest(self.vault, config.manifest_path))
        _refuse_other_types(self.rel, self.note, self.interface)
        self.name = search_index.stem(self.rel)

    def document(self, page: int) -> dict[str, Any]:
        decisions = self.decisions()
        return {
            "path": self.rel,
            "name": self.name,
            "title": search_index.page_title(self.rel, self.note),
            "letter": self.name[:1].upper(),
            "why": _paragraph(self.note, "Why"),
            "state": _paragraph(self.note, "State"),
            "decisions": None if decisions is None else {
                "items": decisions[:DECISIONS_SHOWN], "all": decisions, "total": len(decisions)},
            "objectives": self.objectives(),
            "threads": self.threads(),
            "waiting": self.waiting(),
            "activity": self.activity(page),
        }

    def activity(self, page: int) -> dict[str, Any]:
        """The project's Log lines, objective ticks and dated decisions,
        newest first, `ACTIVITY_PAGE` a `page`, and the total. Within a day
        the timed lines lead, newest first; then the untimed Log lines as
        Home lists them, the ticks and the decisions, each in its note's
        order. A tick is left out on a day a Log line holds its text."""
        logs = [_log_item(entry) for entry in self.log_entries()]
        said = {}
        for item in logs:
            said.setdefault(item["at"][:10], []).append(_plain(item["text"] + " " + (item["outcome"] or "")))
        goals = self.objectives() or {"items": []}
        ticks = [{"kind": "tick", "at": item["done_on"], "text": item["text"], "outcome": None}
                 for item in goals["items"] if item["done"] and item["done_on"]
                 and not any(_plain(item["text"]) in line for line in said.get(item["done_on"], []))]
        decided = [{"kind": "decision", "at": item["date"], "text": item["decision"], "outcome": None}
                   for item in self.decisions() or [] if item["date"]]
        merged = sorted([*logs, *ticks, *decided], key=_newest, reverse=True)
        return {"items": merged[page * ACTIVITY_PAGE:(page + 1) * ACTIVITY_PAGE], "total": len(merged), "page": page}

    def log_entries(self) -> list[logline.LogEntry]:
        """The project's Log lines of the last `LOG_DAYS` days, newest first:
        for an account only when it may log to the project, as `recent_log`
        has it."""
        if self.interface is None:
            return []
        name: str | None = self.name
        if self.view is not None:
            name = self.view.project_named(self.name, self.interface.folders.projects)
        return logline.read_log_lines(self.vault, self.interface, {name}, reader.LOG_DAYS, today=self.now.date()) if name else []

    def waiting(self) -> dict[str, Any]:
        """Waiting on you as Home gives it (`home._Home.waiting`: its order,
        its caps and the total), from this project's sources only: its
        threads that wait on an answer, the note's `blocked`, and its drafts
        with what couldn't be read of them."""
        seen = home.SeenStore(self.vault, self.view.account if self.view else access.PERSONAL, record=False)
        page = home._page_of(self.config, self.now, seen, self.view)
        own = folded(self.name)

        def blocked() -> Iterator[dict[str, Any]]:
            reason = render._text(self.note.frontmatter.get("blocked"))
            if reason:
                yield home._item("blocked", f"{self.name} is blocked", reason, note=page.note(self.rel), project=self.name)

        def drafts() -> Iterator[dict[str, Any]]:
            return (item for item in page._drafts() if item["kind"] == "error" or folded(item.get("project") or "") == own)

        page.need_sources = lambda: [("blocked projects", blocked), ("drafts", drafts)]  # type: ignore[method-assign]
        return page.waiting(home.Live(rows=self.threads(), questions=self.live.questions))

    def in_thread(self, objective: str) -> bool:
        """Whether a thread of this project works on the objective: its title
        holds the objective's whole text, case and runs of spaces aside.
        Shorter objectives match too many titles to tell."""
        wanted = _plain(objective)
        return len(wanted) >= IN_THREAD_FROM and any(wanted in _plain(row["title"]) for row in self.threads())

    def threads(self) -> list[dict[str, Any]]:
        """The listed threads (`/api/active`'s rows) whose project this is."""
        return [row for row in self.live.rows if (row.get("project") or {}).get("path") == self.rel]

    def decisions(self) -> list[dict[str, Any]] | None:
        """The Decisions' lines and those of the notes they spilled to (notes
        beside this one whose name holds "Decisions", as `home` reads them),
        newest first: dated ones by date, then the ones without a date in
        the order the notes have them. None without the section."""
        if not _has_section(self.note, "Decisions"):
            return None
        lines = [self.note.lines[index] for index, _ in self.note.section("Decisions")]
        for rel in self.spill_notes():
            try:
                lines += reader._read(self.vault / rel).split("\n")
            except OSError:
                continue
        found = [_decision(match["text"]) for match in _bullets(lines)]
        dated = sorted((item for item in found if item["date"]), key=lambda item: item["date"], reverse=True)
        return dated + [item for item in found if not item["date"]]

    def spill_notes(self) -> list[str]:
        folder = self.rel.rpartition("/")[0]
        return sorted(rel for rel in self.files.known if rel.rpartition("/")[0] == folder and rel != self.rel
                      and rel.lower().endswith(".md") and "decisions" in search_index.stem(rel).casefold()
                      and not self.files.hidden(rel))

    def objectives(self) -> dict[str, Any] | None:
        """Open ones in the note's order, then done ones newest first; None
        without the section."""
        if not _has_section(self.note, objectives.OBJECTIVES):
            return None
        listed = objectives.read(self.vault, self.rel, self.view)
        items = [{"text": item["text"], "line": item["line"], "done": item["done"], "done_on": _done_on(item["line"]),
                  "section": section["name"], "depth": item["depth"],
                  "in_thread": not item["done"] and self.in_thread(item["text"])}
                 for section in listed["sections"] for item in section["items"]]
        done = sorted((item for item in items if item["done"]), key=lambda item: item["done_on"] or "", reverse=True)
        return {"items": [item for item in items if not item["done"]] + done, "writable": listed["writable"],
                "done": len(done), "total": len(items)}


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
    lines = [line.strip() for _, line in note.section(title)]
    found: list[str] = []
    rest = iter(lines)
    for line in rest:
        if line and not line.startswith("#"):
            found.append(line)
        elif found:
            break
    return {"text": " ".join(found), "more": any(line for line in rest)}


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


def _done_on(line: str) -> str | None:
    found = _DONE.search(line)
    return found[1] if found else None


def _bullets(lines: Iterable[str]) -> Iterator[re.Match[str]]:
    """The list items of `lines` that aren't checkboxes or nested under
    another item."""
    for line in lines:
        match = _BULLET.fullmatch(line)
        if match and not line.startswith((" ", "\t")):
            yield match


def _decision(line: str) -> dict[str, Any]:
    """A line in the note interface's form, `date: decision. Why: reason.
    Beat: option.`, taken apart; any other line is given whole."""
    whole = {"date": None, "decision": None, "why": None, "beat": None, "line": line}
    match = _DECISION.fullmatch(line)
    if not match:
        return whole
    rest, beat = (_BEAT.split(match["rest"], maxsplit=1) + [None])[:2]
    decision, why = (_REASON.split(rest or "", maxsplit=1) + [None])[:2]
    return {**whole, "date": match["date"], "decision": decision, "why": why, "beat": beat}
