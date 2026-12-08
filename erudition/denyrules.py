"""Claude Code deny rules for non-personal accounts.

`regenerate` rewrites the `permissions.deny` entries Erudition owns in each
non-personal account's `settings.json` on this host, from the approved
access table, so a work account can't read the vault or a repo it has no
grant on with Claude Code's own tools. No other module defines deny rules.
Until v6 ticket 06 fills it in, it changes nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from erudition.access import AccessTable


@dataclass(frozen=True)
class Change:
    """One rule added to or removed from one account's settings."""

    account: str
    settings: Path
    rule: str
    added: bool


def regenerate(vault: Path, table: AccessTable, lock_sha: str, host: str | None) -> list[Change]:
    """Bring every local non-personal config folder's deny rules in line with
    `table` (approved as `lock_sha`); returns what changed."""
    return []


__all__ = ["Change", "regenerate"]
