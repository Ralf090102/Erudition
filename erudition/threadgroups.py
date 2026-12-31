"""The groups that T3 Code's threads are in, and the one row that Home and a
project's page show for each (v22/07). Nothing here runs a program, reads a
file or knows an account.

`Groups` keeps what T3 Code said of each thread. It says it in two answers,
`t3 thread show` for a thread and `t3 thread list` for a project, and the one
that was asked for later counts. `known` gives of that only the threads which
the caller names, which are those of `Threads.bound_to(view)` alone: a viewer
learns of a group by the threads it may see, and by nothing else.

`shown` makes the viewer's rows of it: which threads of a group count, how
many, what the most urgent one does, and who else is open.
"""

from __future__ import annotations

import datetime as dt
import re
import threading
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, NamedTuple

NAME_CHARS = 1000
GROUP_ID = re.compile(r"[!-~]{1,128}")
"""What an id of a group can be; T3 Code's are UUIDs."""
_NEVER = dt.datetime.min.replace(tzinfo=dt.timezone.utc)

Row = dict[str, Any]


class Word(NamedTuple):
    """What T3 Code says of a thread: its project, its group with the name it
    has there, and whether it is open, so neither settled, snoozed nor
    archived."""

    project: str | None
    group: str | None
    name: str
    is_open: bool


def word_of(found: Mapping[str, Any]) -> Word | None:
    """The word in a thread as T3 Code shows or lists it; None from a T3 Code
    too old to know of groups."""
    # platform: both answers hold `projectId`, `settled` and `snoozed`, and `group` {id, name} for a thread that is in one; `archived` stands in `show` alone, as the list leaves those out (T3 Code 0.1.18, v22 07).
    if not isinstance(found.get("settled"), bool):
        return None
    given, project = found.get("group"), found.get("projectId")
    group = given if isinstance(given, dict) else {}
    id, name = group.get("id"), group.get("name")
    has_one = isinstance(id, str) and GROUP_ID.fullmatch(id) is not None
    return Word(project if isinstance(project, str) and project else None, id if has_one else None,
                name.strip()[:NAME_CHARS] if has_one and isinstance(name, str) else "",
                not any(found.get(over) is True for over in ("settled", "snoozed", "archived")))


class Known(NamedTuple):
    """A thread in a group, as T3 Code said it last. `is_told`: the list of its
    project is known, and with it who else of the group is open there;
    `is_open`: that list has the thread, and it is open."""

    thread: str
    group: str
    name: str
    is_open: bool
    is_told: bool


@dataclass(frozen=True)
class _Kept:
    word: Word
    at: float


class Groups:
    """T3 Code's words on its threads' groups. They stand while nobody asks for
    newer ones, and for `stands` seconds from the first list that it is asked for
    and gives nothing after; so does the list of a project. That it knows a
    thread no more is no silence. Every moment is one of `time.monotonic`, and
    `at` is when an answer was asked for."""

    def __init__(self, stands: float):
        self.stands = stands
        self._words: dict[str, _Kept] = {}
        self._lists: dict[str, frozenset[str]] = {}
        self._projects: dict[str, str] = {}
        self._silent_since: float | None = None
        self._not_given_since: dict[str, float] = {}
        self._lock = threading.Lock()

    def asked(self, at: float, project: str) -> bool:
        """T3 Code is asked for the list of `project`. Whether it gave
        nothing since it was asked for one before."""
        with self._lock:
            was_silent = self._silent_since is not None
            if not was_silent:
                self._silent_since = at
            self._not_given_since.setdefault(project, at)
            return was_silent

    def hear(self, thread: str, word: Word, at: float) -> None:
        with self._lock:
            self._is_heard(at)
            self._keep(thread, word, at)

    def hear_list(self, project: str, words: Mapping[str, Word], at: float) -> None:
        """Every thread that the list of `project` holds."""
        with self._lock:
            self._is_heard(at)
            self._lists[project] = frozenset(words)
            self._not_given_since.pop(project, None)
            for thread, word in words.items():
                self._keep(thread, word, at)

    def _is_heard(self, at: float) -> None:
        """After a silence in which every word fell, none of them comes back."""
        if self._is_over(self._silent_since, at):
            self._words.clear()
            self._lists.clear()
        self._silent_since = None

    def _is_over(self, since: float | None, now: float) -> bool:
        return since is not None and now - since > self.stands

    def _keep(self, thread: str, word: Word, at: float) -> None:
        kept = self._words.get(thread)
        if kept is None or at >= kept.at:
            self._words[thread] = _Kept(word, at)
        if word.project:
            self._projects[thread] = word.project

    def project_of(self, thread: str) -> str | None:
        """The id of the thread's project, once T3 Code said it."""
        return self._projects.get(thread)

    def known(self, threads: Iterable[str], now: float) -> tuple[Known, ...]:
        """Those of `threads` that are in a group, in their order."""
        found = []
        with self._lock:
            if self._is_over(self._silent_since, now):
                return ()
            for thread in threads:
                kept = self._words.get(thread)
                if kept is None or kept.word.group is None:
                    continue
                project = kept.word.project or ""
                listed = None if self._is_over(self._not_given_since.get(project), now) else self._lists.get(project)
                found.append(Known(thread, kept.word.group, kept.word.name, listed is not None and thread in listed and kept.word.is_open, listed is not None))
        return tuple(found)


def shown(rows: Sequence[Row], known: Iterable[Known], beside: Callable[[str], Row | None], opened: Collection[str],
          project: str | None = None) -> list[Row]:
    """The viewer's groups with a thread among `rows`, its threads on Home from
    the fullest on, each group where its first one stands. `known` holds no
    thread but the viewer's. Beside those on Home the group's open threads
    count, which `beside` describes, None for one that has no page. `opened`:
    the ids of the groups that the viewer has open. `project`: the path of the
    project's note on whose page this is; then only its own threads count, and
    `elsewhere` says how many others there are."""
    words = {one.thread: one for one in known}
    on_home: dict[str, list[Row]] = {}
    for row in rows:
        if row["thread"] in words:
            on_home.setdefault(words[row["thread"]].group, []).append(row)
    listed = {row["thread"] for row in rows}
    found = []
    for group, theirs in on_home.items():
        own = [row for row in theirs if _is_of(row, project)]
        if not own:
            continue
        is_told = all(words[row["thread"]].is_told for row in theirs)
        others = [beside(one.thread) for one in words.values() if one.group == group and one.is_open and one.thread not in listed] if is_told else []
        quiet = sorted((one for one in others if one is not None), key=_written, reverse=True)
        more = [one for one in quiet if _is_of(one, project)]
        elsewhere = len(theirs) + len(quiet) - len(own) - len(more)
        states = [row["state"] for row in own]
        found.append({
            "id": group,
            "name": words[max([*theirs, *quiet], key=_written)["thread"]].name,
            "threads": [row["thread"] for row in own],
            "total": len(own) + len(more),
            "working": states.count("working"),
            "waiting": states.count("waiting"),
            "state": next((state for state in ("waiting", "working") if state in states), "idle"),
            "since": max(own, key=_written)["since"],
            "projects": _projects([*own, *more]),
            "more": more if is_told else None,
            "elsewhere": elsewhere,
            "is_open": group in opened,
            "is_lone": len(own) + len(more) + elsewhere == 1,
        })
    return found


def _is_of(row: Row, project: str | None) -> bool:
    return project is None or (row["project"] or {}).get("path") == project


def _written(row: Row) -> dt.datetime:
    try:
        return dt.datetime.fromisoformat(str(row["since"]).replace("Z", "+00:00")).astimezone(dt.timezone.utc)
    except (ValueError, OverflowError):
        return _NEVER


def _projects(rows: list[Row]) -> list[dict[str, str]]:
    """Each project once, that of the fullest thread first."""
    return list({row["project"]["path"]: row["project"] for row in rows if row["project"]}.values())
