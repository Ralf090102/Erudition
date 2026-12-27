"""Files that another program holds, as a share lock does on Windows: nobody
can open, replace or delete them, and nothing of the file itself changes, not
when it is taken and not when it is let go. A `chmod` would move the file's
change time, by which the page's server sees that something happened.

Python tells a hook of each file before it is opened, in the server's process
and in the walk's own, where other programs are played. git isn't told of here."""

from __future__ import annotations

import os
import sys
import threading
from collections.abc import Callable, Collection
from typing import Any

TOUCH = {"open": 1, "os.rename": 2, "os.remove": 1, "os.truncate": 1}
"""What touches a file, and how many of its first words are places."""


def refuse(held: Callable[[], Collection[str]]) -> None:
    """From here on this process can't touch what is held at that moment."""
    asks = threading.local()

    def hook(event: str, given: tuple[Any, ...]) -> None:
        if event not in TOUCH or getattr(asks, "now", False):
            return
        asks.now = True
        try:
            them = held()
        finally:
            asks.now = False
        if not them:
            return
        for place in given[:TOUCH[event]]:
            if not isinstance(place, int) and place is not None and os.path.abspath(os.fsdecode(place)) in them:
                raise PermissionError(13, "It is being used by another process", os.fsdecode(place))

    sys.addaudithook(hook)


OWN: set[str] = set()
"""What is held in the world that this process walks through."""
_IS_TOLD = False


def in_this_process() -> None:
    global _IS_TOLD
    if not _IS_TOLD:
        refuse(lambda: OWN)
        _IS_TOLD = True
