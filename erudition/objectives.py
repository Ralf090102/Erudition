"""Read and change one objective of a project or area note.

An objective is a checkbox item under the note's `## Objectives`, grouped by
its `###` headings. `read` lists them; `change` ticks, unticks, rewords, adds
or moves one. A change names the item by its exact line, so a line someone
else edited first is never overwritten: the answer says `changed` and carries
the items as they are now.

Headings and fences are found by lint's parser, the one the Dashboard counts
with. Everything outside the lines meant keeps its bytes, newlines included.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import re
import sqlite3
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Literal, NamedTuple

from erudition import access, dailynote, lint, logline, notewrite
from erudition.access import AccountView
from erudition.config import EruditionConfig
from erudition.git_utils import commit_write
from erudition.interface import InterfaceError
from erudition.manifest import ManifestError
from erudition.vault import Vault
from erudition.vaultscan import Scan

OBJECTIVES = "Objectives"
State = Literal["done", "changed", "refused", "busy"]

_ITEM_RE = re.compile(r"(?P<lead>\s*[-*+]\s+\[)(?P<mark>.)\](?P<rest>(?:\s.*)?)")
# platform: Obsidian reads a block id only at the very end of a line, so a stamp goes before it.
_BLOCK_ID_RE = re.compile(r"\s\^[A-Za-z0-9-]+\Z")
_STAMP_RE = re.compile(r"\s?✅\s*\d{4}-\d{2}-\d{2}")
_BREAK_RE = re.compile(r" {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*")
_NEWLINES_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+")


class NoNote(Exception):
    """No such note, or none this account may read: the two look the same."""

    def __init__(self) -> None:
        super().__init__("note not found")


class _Stop(Exception):
    """The change can't be made: its state and what to tell the user."""

    def __init__(self, state: State, *warnings: str) -> None:
        super().__init__(state)
        self.state = state
        self.warnings = list(warnings)


class _Line(NamedTuple):
    """One line and the newline it ends with ("" only for the last)."""

    text: str
    end: str


@dataclasses.dataclass
class _Item:
    """A checkbox line taken apart: `lead` up to the mark, `body` from the
    `]` to `tail`, which is the block id and the trailing spaces."""

    index: int
    line: str
    lead: str
    mark: str
    body: str
    tail: str
    depth: int = 0

    @property
    def text(self) -> str:
        return _STAMP_RE.sub("", self.body).strip()

    @property
    def done(self) -> bool:
        return self.mark in "xX"

    def with_(self, mark: str, body: str) -> str:
        return f"{self.lead}{mark}]{body}{self.tail}"


@dataclasses.dataclass
class _Section:
    """The items under one heading: lines `start` (the heading) to `end`."""

    name: str | None
    start: int
    end: int
    items: list[_Item] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class _Page:
    """A note's lines and the objectives found in them. `bom` is held apart,
    so the frontmatter is found behind it. `bounds` is None without an
    `## Objectives`."""

    bom: str
    lines: list[_Line]

    def __post_init__(self) -> None:
        self.note = lint.parse_note("", self.text, 0)
        self.prose = {index for index, _ in self.note.prose}
        self.bounds = self._bounds()
        self.sections = self._sections() if self.bounds else []

    @classmethod
    def of(cls, raw: str) -> _Page:
        bom = "\ufeff" if raw.startswith("\ufeff") else ""
        pieces = raw[len(bom):].split("\n")
        return cls(bom, [
            _Line(piece.removesuffix("\r"), "\r\n" if piece.endswith("\r") else "\n") for piece in pieces[:-1]
        ] + [_Line(pieces[-1], "")])

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)

    @property
    def raw(self) -> str:
        return self.bom + "".join(line.text + line.end for line in self.lines)

    @property
    def items(self) -> list[_Item]:
        return [item for section in self.sections for item in section.items]

    def _bounds(self) -> tuple[int, int] | None:
        tops = [(index, level, title) for index, level, title in self.note.headings if level <= 2]
        for place, (index, level, title) in enumerate(tops):
            if level == 2 and title == OBJECTIVES:
                return index, tops[place + 1][0] if place + 1 < len(tops) else len(self.lines)
        return None

    def _sections(self) -> list[_Section]:
        assert self.bounds
        start, end = self.bounds
        starts = [(start, None)] + [
            (index, self._title(index, title)) for index, level, title in self.note.headings
            if level == 3 and start < index < end
        ]
        ends = [index for index, _ in starts[1:]] + [end]
        found = [_Section(name, at, stop) for (at, name), stop in zip(starts, ends, strict=True)]
        for section in found:
            section.items = self._items(section.start + 1, section.end)
        return found

    def _title(self, index: int, title: str) -> str:
        """The heading as written: lint blanks inline code in `title`."""
        match = lint._HEADING_LINE_RE.match(self.lines[index].text)
        return match[2].rstrip().rstrip("#").rstrip() if match else title

    def _items(self, start: int, end: int) -> list[_Item]:
        found: list[_Item] = []
        parents: list[int] = []
        for index in range(start, end):
            item = _item(index, self.lines[index].text) if index in self.prose else None
            if item is None:
                continue
            width = _indent(item.line)
            while parents and parents[-1] >= width:
                parents.pop()
            item.depth = len(parents)
            parents.append(width)
            found.append(item)
        return found

    def section(self, name: str | None) -> _Section | None:
        return next((section for section in self.sections if section.name == name), None)

    def named(self, line: object) -> tuple[_Item, _Section]:
        """The one item whose line is exactly `line`, and its section."""
        found = [(item, section) for section in self.sections for item in section.items if item.line == line]
        if len(found) != 1:
            raise _Stop("changed")
        return found[0]

    def last_content(self, start: int, end: int) -> int:
        """The line after which something goes at the end of `start`..`end`:
        its last one that holds text, else `start`. A rule (`---`) that closes
        the section stays below."""
        filled = [index for index in range(start + 1, end) if self.lines[index].text.strip()]
        while filled and _BREAK_RE.fullmatch(self.lines[filled[-1]].text) and not self.lines[filled[-1] - 1].text.strip():
            filled.pop()
        return filled[-1] if filled else start

    def spliced(self, start: int, end: int, texts: list[str]) -> _Page:
        """The page with lines `start`..`end` replaced by `texts`. The note
        ends with a newline only if it did before."""
        newline = "\r\n" if any(line.end == "\r\n" for line in self.lines) else "\n"
        lines = self.lines[:start] + [_Line(text, newline) for text in texts] + self.lines[end:]
        return _Page(self.bom, [_Line(text, stop or newline) for text, stop in lines[:-1]] + [_Line(lines[-1].text, "")])

    def replaced(self, index: int, text: str) -> _Page:
        lines = list(self.lines)
        lines[index] = lines[index]._replace(text=text)
        return _Page(self.bom, lines)


def _item(index: int, line: str) -> _Item | None:
    match = _ITEM_RE.fullmatch(line)
    if not match:
        return None
    rest = match["rest"]
    words = rest.rstrip()
    block_id = _BLOCK_ID_RE.search(words)
    cut = len(words[: block_id.start()].rstrip() if block_id else words)
    return _Item(index, line, match["lead"], match["mark"], rest[:cut], rest[cut:])


def _indent(line: str) -> int:
    return len(line[: len(line) - len(line.lstrip())].expandtabs(4))


def read(vault: Path, rel: str, view: AccountView | None = None, scan: Scan | None = None) -> dict:
    """The note's objectives as {"sections": [{"name", "items": [{"line",
    "text", "done", "depth"}]}], "writable"}. Items before the first `###`
    come under the name None. Raises NoNote. `scan`: the vault's notes when
    the caller has them read."""
    clean = _readable(vault, rel, view)
    try:
        page = _load(vault / clean) if scan is None else _parsed(scan.raw(clean))
    except FileNotFoundError:
        raise NoNote from None
    return _listed(*page, _may_write(clean, view))


def around(item: dict) -> dict[str, str]:
    """What the item's line holds `before` and `after` its text, so that the
    text is sent once: the line, which a change names, is the three in a row.
    Where a stamp stands in the middle of the text it is the `line` whole."""
    line, text = item["line"], item["text"]
    before, found, after = line.partition(text) if text else (line, "", "")
    return {"before": before, "after": after} if found == text else {"line": line}


def change(
    config: EruditionConfig, rel: str, request: dict, view: AccountView | None = None, today: dt.date | None = None
) -> dict:
    """Make one change and answer {"state", "warnings", "line"} with `read`'s
    result after it. `line` is the item's line as it is now, None when nothing
    was changed. Nothing is written unless the state is "done": "changed" when
    the request's `line` isn't there exactly once, "refused" when the account
    or the request doesn't allow it, "busy" when the note can't be written
    now. Raises NoNote."""
    vault = config.vault_path
    clean = _readable(vault, rel, view)
    writable = _may_write(clean, view)
    if not writable:
        return _unmade("refused", ["This account can't change this note."], read(vault, clean, view))

    try:
        with logline.vault_lock(vault):
            page, utf8 = _load(vault / clean)
            try:
                if not utf8:
                    raise _Stop("refused", "The note isn't UTF-8 text.")
                after, line = _edited(page, request, today or dt.date.today(), lambda: _later_sections(config, clean, page))
            except _Stop as stop:
                return _unmade(stop.state, stop.warnings, _listed(page, utf8, writable))
            written = after.raw != page.raw
            if written:
                after = _stamped(vault, page, after, view, clean)
                dailynote.write_atomic(vault, vault / clean, after.raw, newline="")
    except TimeoutError:
        return _unmade("busy", ["Another Erudition writer holds the vault. Try again."], read(vault, clean, view))
    except OSError as exc:
        return _unmade("busy", [f"Nothing written: {exc.strerror}"], read(vault, clean, view))
    return {"state": "done", "warnings": _recorded(config, clean) if written else [], "line": line,
            **_listed(after, True, writable)}


def _unmade(state: State, warnings: list[str], listed: dict) -> dict:
    return {"state": state, "warnings": warnings, "line": None, **listed}


def _readable(vault: Path, rel: str, view: AccountView | None) -> str:
    """`rel` normalised, when it is a note of the vault the account may read."""
    clean = access.normalise(rel)
    if not clean or not clean.endswith(".md") or (view is not None and not view.may(clean, "read")):
        raise NoNote
    try:
        target = (vault / clean).resolve()
        inside = target.is_relative_to(vault.resolve()) and target.is_file()
    except (OSError, RuntimeError, ValueError):
        inside = False
    if not inside:
        raise NoNote
    return clean


def _may_write(clean: str, view: AccountView | None) -> bool:
    return view is None or view.may(clean, "write")


def _load(target: Path) -> tuple[_Page, bool]:
    """(the note, whether it is UTF-8). One that isn't can be shown, never
    written back."""
    try:
        data = dailynote._retrying(target.read_bytes, target)
    except FileNotFoundError:
        raise NoNote from None
    return _parsed(data)


def _parsed(data: bytes) -> tuple[_Page, bool]:
    try:
        return _Page.of(data.decode("utf-8")), True
    except UnicodeDecodeError:
        return _Page.of(data.decode("utf-8", errors="replace")), False


def _listed(page: _Page, utf8: bool, writable: bool) -> dict:
    sections = [
        {"name": section.name, "items": [
            {"line": item.line, "text": item.text, "done": item.done, "depth": item.depth} for item in section.items
        ]}
        for section in page.sections if section.name is not None or section.items
    ]
    return {"sections": sections, "writable": writable and utf8}


def _edited(page: _Page, request: dict, today: dt.date, later_sections: Callable[[], set[str]]) -> tuple[_Page, str]:
    """(the page with the change made, the item's line in it), or _Stop."""
    after, line = _made(page, request, today, later_sections)
    _refuse_twins(page, after)
    return after, line


def _made(page: _Page, request: dict, today: dt.date, later_sections: Callable[[], set[str]]) -> tuple[_Page, str]:
    match request.get("do"):
        case "tick":
            return _ticked(page, request.get("line"), today)
        case "untick":
            return _unticked(page, request.get("line"))
        case "reword":
            return _reworded(page, request.get("line"), _one_line(request.get("text")))
        case "add":
            line = f"- [ ] {_one_line(request.get('text'))}"
            name = _section_name(request)
            return _checked(page, _put(page, name, [line], later_sections), name, line, added=1), line
        case "move":
            return _moved(page, request.get("line"), _section_name(request), request.get("before"), later_sections)
    raise _Stop("refused", "Unknown change.")


def _ticked(page: _Page, line: object, today: dt.date) -> tuple[_Page, str]:
    item, _ = page.named(line)
    if item.done:
        return page, item.line
    return _rewritten(page, item, item.with_("x", f"{_STAMP_RE.sub('', item.body)} ✅ {today.isoformat()}"))


def _unticked(page: _Page, line: object) -> tuple[_Page, str]:
    item, _ = page.named(line)
    if not item.done:
        return page, item.line
    return _rewritten(page, item, item.with_(" ", _STAMP_RE.sub("", item.body)))


def _reworded(page: _Page, line: object, text: str) -> tuple[_Page, str]:
    item, _ = page.named(line)
    if item.text == text:
        return page, item.line
    gap = item.body[: len(item.body) - len(item.body.lstrip())] or " "
    stamps = _STAMP_RE.findall(item.body)
    return _rewritten(page, item, item.with_(item.mark, gap + text + (stamps[-1] if stamps else "")))


def _rewritten(page: _Page, item: _Item, line: str) -> tuple[_Page, str]:
    return page.replaced(item.index, line), line


def _refuse_twins(before: _Page, after: _Page) -> None:
    """Two equal lines could never be changed again: neither names one item.
    Twins that were there before the change are no reason to refuse it."""
    had, has = (Counter(item.line for item in page.items) for page in (before, after))
    if any(count > max(1, had[line]) for line, count in has.items()):
        raise _Stop("refused", "That objective is already there.")


def _moved(
    page: _Page, line: object, name: str | None, before: object, later_sections: Callable[[], set[str]]
) -> tuple[_Page, str]:
    """The item and its nested lines in section `name`: over the item whose
    line is `before` and as deep as it, else last."""
    item, section = page.named(line)
    if section.name == name:
        return page, item.line
    end = _block_end(page, item.index, section.end)
    margin = _margin(item.line)
    block = [entry.text.removeprefix(margin) for entry in page.lines[item.index:end]]
    without = page.spliced(item.index, end, [])
    target = without.section(name)
    nexts = [other for other in target.items if other.line == before] if target else []
    if len(nexts) == 1:
        block = [_margin(nexts[0].line) + text if text.strip() else text for text in block]
        after = without.spliced(nexts[0].index, nexts[0].index, block)
    else:
        after = _put(without, name, block, later_sections)
    return _checked(page, after, name, block[0], added=0), block[0]


def _margin(line: str) -> str:
    return line[: len(line) - len(line.lstrip())]


def _block_end(page: _Page, start: int, section_end: int) -> int:
    """The line past an item and its deeper-indented lines. Blank lines count
    only between them; a fence that opens inside the item belongs to it
    whole, however its content is indented."""
    width = _indent(page.lines[start].text)
    end = index = start + 1
    while index < section_end:
        text = page.lines[index].text
        if text.strip() and _indent(text) <= width:
            break
        fence = lint._FENCE_RE.match(text) if index not in page.prose else None
        if fence:
            index = _fence_close(page, index, fence[1])
        index += 1
        if text.strip():
            end = min(index, section_end)
    return end


def _fence_close(page: _Page, start: int, marker: str) -> int:
    for index in range(start + 1, len(page.lines)):
        fence = lint._FENCE_RE.match(page.lines[index].text)
        if fence and fence[1] == marker:
            return index
    return len(page.lines)


def _put(page: _Page, name: str | None, block: list[str], later_sections: Callable[[], set[str]]) -> _Page:
    """`page` with `block` at the end of section `name`, made when missing
    (and `## Objectives` with it)."""
    section = page.section(name)
    heading = [] if name is None else ["", f"### {name}"]
    if section:
        at, texts = page.last_content(section.start, section.end) + 1, block
    elif page.bounds:
        at, texts = page.last_content(*page.bounds) + 1, heading + block
    else:
        at, texts = _objectives_place(page, later_sections()), ["", f"## {OBJECTIVES}", *heading, *block]
    return page.spliced(at, at, texts if at else texts[1:])


def _checked(before: _Page, after: _Page, name: str | None, line: str, added: int) -> _Page:
    """`after`, refused unless `line` reads as an item of section `name`,
    there are `added` more items than `before`, and every heading is still
    one: an unclosed fence could hide any of them."""
    landed = after.section(name)
    headings_lost = Counter(_titles(before)) - Counter(_titles(after))
    if (
        landed is None
        or line not in [item.line for item in landed.items]
        or len(after.items) != len(before.items) + added
        or headings_lost
    ):
        raise _Stop("refused", "The objective can't be put there: check the note's code blocks and headings.")
    return after


def _titles(page: _Page) -> list[tuple[int, str]]:
    return [(level, title) for _, level, title in page.note.headings]


def _objectives_place(page: _Page, later: set[str]) -> int:
    """Where a missing `## Objectives` goes: before the first section the
    note's type wants after it, else at the end."""
    body = lint.parse_frontmatter(page.text)[1]
    end = next((i for i, level, title in page.note.headings if level == 2 and title in later), len(page.lines))
    return page.last_content(body - 1, end) + 1


def _later_sections(config: EruditionConfig, rel: str, page: _Page) -> set[str]:
    """The sections the vault's interface lists after Objectives for a note
    of this type; none when it has no interface or says nothing about it."""
    try:
        interface = Vault.of(config).interface
    except (ManifestError, InterfaceError):
        return set()
    if interface is None:
        return set()
    kind = lint.note_type(dataclasses.replace(page.note, rel=rel), interface)[1]
    names = interface.types[kind].sections if kind else ()
    return set(names[names.index(OBJECTIVES) + 1:]) if OBJECTIVES in names else set()


def _one_line(text: object) -> str:
    """User text as an objective's: newlines become spaces, a `✅` stamp in it
    is dropped (only ticking stamps). Refused when nothing readable is left."""
    if not isinstance(text, str) or not _encodable(text):
        raise _Stop("refused", "The objective's text is missing or unreadable.")
    clean = _STAMP_RE.sub("", _NEWLINES_RE.sub(" ", text)).strip()
    item = _item(0, f"- [ ] {clean}")
    if item is None or not item.text:
        raise _Stop("refused", "An objective needs a text.")
    return clean


def _section_name(request: dict) -> str | None:
    name = request.get("section")
    if name is None:
        return None
    if not isinstance(name, str) or not _encodable(name) or not (clean := _NEWLINES_RE.sub(" ", name).strip()):
        raise _Stop("refused", "The section's name is missing or unreadable.")
    return clean


def _encodable(text: str) -> bool:
    """False for a lone surrogate, which JSON can carry and UTF-8 can't."""
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _stamped(vault: Path, before: _Page, after: _Page, view: AccountView | None, rel: str) -> _Page:
    """`after` with its `touched_by` as every other writer keeps it, changing
    only those lines."""
    old, new = after.text.split("\n"), notewrite.provenance(vault, before.text, after.text, view, rel).split("\n")
    if old == new:
        return after
    shortest = min(len(old), len(new))
    head = next((i for i in range(shortest) if old[i] != new[i]), shortest)
    tail = next((i for i in range(shortest - head) if old[-1 - i] != new[-1 - i]), shortest - head)
    return after.spliced(head, len(old) - tail, new[head:len(new) - tail])


def _recorded(config: EruditionConfig, rel: str) -> list[str]:
    """Index and (with auto_commit) commit the note just written; what
    failed, as warnings: the change itself is made."""
    try:
        index = notewrite.index_written(config.vault_path, rel)
    except (OSError, sqlite3.Error) as exc:
        index = f"search index update skipped: {exc}"
    commit = commit_write(config.vault_path, rel, "edit") if config.auto_commit else None
    return [warning for warning in (index, commit) if warning]
