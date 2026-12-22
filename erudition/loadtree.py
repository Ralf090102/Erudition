"""How a thread's context came to hold what it holds (v20/03): its turns, and
in each what came in and what brought it. No HTTP here, and nothing is
stored."""

from __future__ import annotations

from typing import Any

from erudition.access import AccountView
from erudition.config import EruditionConfig
from erudition.threadpage import KeptSession


def document(config: EruditionConfig, session: KeptSession, view: AccountView | None) -> dict[str, Any] | None:
    """The turns of `session`, the newest first, as `view` may see them; None
    from a program that keeps no steps."""
    return None
