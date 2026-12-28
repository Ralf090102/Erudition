"""How a speed test (the marker `speed`) holds what it measured to its limit. A miss is read far from the machine it
happened on, so it says both in seconds, and in passes (`pace`) as well where the limit is told in those. What each took
is noted in the test's report, where `scripts/speed_run.py` finds it for every try."""

from __future__ import annotations

from collections.abc import Callable, Mapping

import pace

TOOK, MISSED = "took", "missed"


def in_short(text: str, kept: int = 1_000) -> str:
    """The beginning and the end of a text whose length only served its time."""
    return text if len(text) <= 2 * kept else text[:kept] + text[-kept:]


class Within:
    def __init__(self, note: Callable[[str, object], None]) -> None:
        self._note = note

    def __call__(self, took: float, limit: float, what: str = "it") -> None:
        """`took` is less than `limit`, both in seconds."""
        self._holds({what: took}, limit, "")

    def passes(self, work: Callable[[], object], limit: float, what: str = "it") -> None:
        """`work` takes less than `limit` passes of this machine over a megabyte of text."""
        took, a_pass = pace.seconds(work), pace.a_pass()
        self._holds({what: took}, limit * a_pass, f" ({took / a_pass:.3g} passes of {limit:g})")

    def each(self, took: Mapping[str, float], limit: float) -> None:
        """Every one of `took` is less than `limit`. A miss names all that aren't, the note the slowest."""
        self._holds(took, limit, "")

    def _holds(self, took: Mapping[str, float], limit: float, passes: str) -> None:
        def said(what: str) -> str:
            return f"{what if what == 'it' else repr(what)} took {took[what]:.3f} s, the limit on this machine is {limit:.3f} s{passes}"

        self._note(TOOK, said(max(took, key=lambda what: took[what])))
        slow = "; ".join(said(what) for what in took if not took[what] < limit)
        if slow:
            self._note(MISSED, slow)
        assert not slow, slow
