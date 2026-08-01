"""Optional Claude Code hook integration.

MCP itself has no session-lifecycle hooks: its "lifecycle" is only the
client-server connection handshake, nothing for "a session started" or "the
user submitted a prompt." What competitors like ncz-os/mnemos actually ship
under that name is Claude Code's own separate hook system (SessionStart,
Stop), wired up as a companion to their MCP server, not a capability of MCP
itself. This module is Erudition's equivalent: two pure payload builders
(easy to unit test without a running hook), plus a small CLI dispatcher
wired into `erudition hook <subcommand>` via server.py's main(). Stop was
chosen over SessionEnd because Stop fires after every turn, keeping a
configured local memory mirror current promptly rather than only at clean
session termination.

This is deliberately Claude-Code-specific and optional, layered on top of
the core MCP server, not a change to the client-agnostic MCP surface. See
the README's "Optional: Claude Code hook integration" section for the
ready-to-copy settings.json snippet.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Callable


def session_start_payload(vault_path: Path, session_start_note: str) -> dict:
    """Build the SessionStart hook envelope: injects session_start_note's
    content as additionalContext so an agent doesn't have to manually read
    it (e.g. Memory/CURRENT.md) at the start of every session.

    A missing note returns an empty envelope rather than an error — a
    session should never fail to start because a checkpoint note doesn't
    exist yet (e.g. a brand-new vault).
    """
    note_path = vault_path / session_start_note
    try:
        content = note_path.read_text(encoding="utf-8")
    except OSError:
        return {}
    return {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": content,
        }
    }


def stop_payload(sync_memory_fn: Callable[[], str]) -> dict:
    """Run sync_memory as a side effect of every turn ending, best-effort.

    Stop fires after every turn, not just at clean session end, so this
    keeps a configured local memory mirror current without anyone having to
    remember to call sync_memory manually. Deliberately never raises or
    blocks: a sync failure (e.g. local_memory_dir not configured) should
    never be disruptive, matching the same best-effort philosophy as the
    auto_commit git durability toggle.
    """
    try:
        sync_memory_fn()
    except Exception:
        pass
    return {}


def run_hook_cli(argv: list[str]) -> int:
    """Dispatch `erudition hook <subcommand>`, print the resulting JSON
    envelope to stdout, and always return 0 — a hook that fails to run
    should never block a session or a turn.

    argv is the subcommand tail, e.g. ["hook", "session-start"].
    """
    subcommand = argv[1] if len(argv) > 1 else None

    try:
        from erudition import server

        if subcommand == "session-start":
            payload = session_start_payload(server.VAULT_PATH, server._config.session_start_note)
        elif subcommand == "stop":
            payload = stop_payload(server.sync_memory)
        else:
            payload = {}
    except Exception:
        payload = {}

    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(run_hook_cli(sys.argv[1:]))
