"""A project's declared inputs against what its sessions read (v20/05). No
HTTP here, and nothing is written to disk."""

from __future__ import annotations

from typing import Any

from erudition.access import AccountView
from erudition.config import EruditionConfig


class Comparison:
    """What the project's sessions read, kept for as long as the page's
    process runs."""

    def __init__(self, config: EruditionConfig):
        self.config = config

    def document(self, path: str, view: AccountView | None) -> dict[str, Any] | None:
        """The inputs that the project note at `path` declares and how often
        each was read; None when it declares none."""
        return None

    def stop(self) -> None:
        """Read no further transcript: the server is ending."""
