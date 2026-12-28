"""How a speed test (the marker `speed`) holds what it measured to its limit. A miss is read far from the machine it
happened on, so it says both in seconds, and in passes (`pace`) as well where the limit is told in those. What each took
is noted in the test's report, where `scripts/speed_run.py` finds it for every try."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TypeVar

import pace

Answer = TypeVar("Answer")

TOOK, MISSED = "took", "missed"


def in_short(text: str, kept: int = 1_000) -> str:
    """The beginning and the end of a text whose length only served its time."""
    return text if len(text) <= 2 * kept else text[:kept] + text[-kept:]


class Within:
    def __init__(self, note: Callable[[str, object], None]) -> None:
        self._note = note

    def __call__(self, took: float, limit: float, what: str = "it") -> None:
        """`took` is less than `limit`, both in seconds."""
        self._holds([(what, took)], limit, "")

    def passes(self, work: Callable[[], Answer], limit: float, what: str = "it") -> Answer:
        """`work` takes less than `limit` passes of this machine over a megabyte of text. Gives back what it answered: one
        that gives up early is quick too, so the test says what the answer to all of the text is."""
        last: list[Answer] = []

        def answered() -> None:
            last[:] = [work()]

        took, a_pass = pace.seconds(answered), pace.a_pass()
        self._holds([(what, took)], limit * a_pass, f" ({took / a_pass:.3g} passes of {limit:g})")
        return last[0]

    def each(self, took: Iterable[tuple[str, float]], limit: float) -> None:
        """Every time is less than `limit`. A miss names all that aren't, the note the slowest. In pairs: of two with one
        name in a dict, one time would be lost."""
        self._holds(list(took), limit, "")

    def _holds(self, took: list[tuple[str, float]], limit: float, passes: str) -> None:
        def said(what: str, seconds: float) -> str:
            return f"{what if what == 'it' else repr(what)} took {seconds:.3f} s, the limit on this machine is {limit:.3f} s{passes}"

        self._note(TOOK, said(*max(took, key=lambda one: one[1])))
        slow = "; ".join(said(what, seconds) for what, seconds in took if not seconds < limit)
        if slow:
            self._note(MISSED, slow)
        assert not slow, slow
