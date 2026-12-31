"""One line under a project's Decisions, taken apart: `2026-03-08 (user): what
was decided. Why: the reason. Beat: the other option.`

This is the one place that knows the form. Home's list of what is new and the
project's page both read their lines here, so they say the same of each.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from functools import cached_property

from erudition import lint

ID_DIGITS = 16

_ITEM = re.compile(r"(?P<indent>\s*)[-*+]\s+(?!\[[ xX]\])(?P<text>\S.*)")
_DAY = re.compile(r"(?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2})(?=[\s:,;()/\u2013\u2014]|[.-]\s|\.\.)")
_ASIDE = re.compile(r"\s*\((?P<aside>[^()]*)\)(?=[\s:,;\u2013\u2014]|[.-]\s)")
_BETWEEN = re.compile(r"\s*(?:[:,;.)-]+(?=\s|$)|[\u2013\u2014])?[\s:,;]*")
"""What stands between the day and the words. A sign or a full stop that the
words begin with is theirs."""
_WHY, _BEAT = (re.compile(rf"(?<=\s){label}:") for label in ("Why", "Beat"))


class Decision:
    """The list item `line` of the note `rel`. A line that doesn't begin with
    a day, or says nothing after it, has no parts: `day` and all others are
    None. Its parts are found when they are asked for: Home reads every
    decision of the vault for its day and shows a few."""

    def __init__(self, rel: str, line: str, number: int = 1):
        self.rel, self.line, self.number = rel, line, number

    @cached_property
    def id(self) -> str:
        """The same wherever the line stands in its note. The second of two
        that are word for word the same has another."""
        named = f"{self.rel}\n{self.line}" + (f"\n{self.number}" if self.number > 1 else "")
        return hashlib.sha256(named.encode(errors="replace")).hexdigest()[:ID_DIGITS]

    @cached_property
    def day(self) -> str | None:
        """The day it was decided on, if there is such a day."""
        found = _DAY.match(self.line)
        return found["day"] if found and self._words_after(found.end()) is not None and is_a_day(found["day"]) else None

    @property
    def aside(self) -> str | None:
        """What stands in brackets right after the day, as in "(user)"."""
        return self._parts[0]

    @property
    def decided(self) -> str | None:
        return self._parts[1]

    @property
    def why(self) -> str | None:
        return self._parts[2]

    @property
    def beat(self) -> str | None:
        """The option it was chosen over."""
        return self._parts[3]

    def _words_after(self, end: int) -> int | None:
        """Where the words begin after what ended at `end`, if there are any."""
        between = _BETWEEN.match(self.line, end)
        return between.end() if between and between.end() < len(self.line) else None

    @cached_property
    def _parts(self) -> tuple[str | None, str | None, str | None, str | None]:
        """Each label counts once, where it stands first: what follows a
        second one belongs to the part it stands in."""
        if self.day is None:
            return None, None, None, None
        begins, aside = self._words_after(len(self.day)), None
        bracket = _ASIDE.match(self.line, len(self.day))
        if bracket and (after := self._words_after(bracket.end())) is not None:
            begins, aside = after, bracket["aside"].strip() or None
        said = self.line[begins:]
        labels = sorted((found.start(), found.end(), label) for label in (_WHY, _BEAT) if (found := label.search(said)))
        ends = [start for start, _, _ in labels] + [len(said)]
        parts = {label: said[begins:end].strip() or None for (_, begins, label), end in zip(labels, ends[1:], strict=True)}
        return aside, said[:ends[0]].rstrip(), parts.get(_WHY), parts.get(_BEAT)


def of_project(note: lint.Note, nested: bool = False) -> Iterator[Decision]:
    """The decisions under the `## Decisions` of a project's note."""
    written = note.lines
    return of_note(note.rel, [written[index] for index, _ in note.section("Decisions")], nested)


def of_note(rel: str, lines: Iterable[str], nested: bool = False) -> Iterator[Decision]:
    """The decisions among `lines` of the note `rel`: its list items that
    aren't checkboxes, those under another item only when `nested`."""
    seen: Counter[str] = Counter()
    for item in filter(None, map(_ITEM.fullmatch, lines)):
        line = item["text"].rstrip()
        seen[line] += 1
        if nested or not item["indent"]:
            yield Decision(rel, line, seen[line])


def is_a_day(text: str) -> bool:
    """Whether `text`, written as a date, names a day there is."""
    try:
        dt.date.fromisoformat(text)
    except ValueError:
        return False
    return True
