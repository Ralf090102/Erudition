"""The `erudition` command.

`erudition hook <name>` runs a Claude Code hook; anything else starts the MCP
server. Hooks are dispatched before erudition.server is imported, because
that module resolves its config at import time and can't see the hook's
project folder ($CLAUDE_PROJECT_DIR): importing it first would make a hook
fail on a machine where the vault comes only from that folder.
"""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] == "hook":
        from erudition.hooks import run_hook_cli

        raise SystemExit(run_hook_cli(args))

    from erudition import server

    server.mcp.run()
