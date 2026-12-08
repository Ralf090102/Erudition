"""The `erudition` command.

Subcommands: `hook <name>` (a Claude Code hook), `bootstrap` (set up this
machine from a vault), `doctor` (check it), `lint` (check the vault's
notes), `digest` (transcripts and commits into Log lines), `pending` (review
draft Log lines), `access` (see, approve, migrate, export or purge access),
`zone` (add a zone, grant or revoke it), `scope` (v5 aliases). Anything else
starts the MCP server. Subcommands are dispatched before erudition.server is imported, because that module resolves
its config at import time and can't see the hook's project folder
($CLAUDE_PROJECT_DIR): importing it first would make a hook fail on a
machine where the vault comes only from that folder.
"""

from __future__ import annotations

import sys


def _utf8_output() -> None:
    """Piped output defaults to the ANSI code page on Windows (cp1252), which
    can't encode the ✅/↷/⚠️ these commands print. Claude Code always reads
    hooks through a pipe, so without this a warning would crash the hook.
    """
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] in ("hook", "bootstrap", "doctor", "lint", "digest", "pending", "scope", "access", "zone"):
        _utf8_output()
    if args and args[0] == "hook":
        from erudition.hooks import run_hook_cli

        raise SystemExit(run_hook_cli(args))
    if args and args[0] == "bootstrap":
        from erudition import bootstrap

        raise SystemExit(bootstrap.run(args[1:]))
    if args and args[0] == "doctor":
        from erudition import doctor

        raise SystemExit(doctor.run(args[1:]))

    if args and args[0] == "lint":
        from erudition import lint

        raise SystemExit(lint.run(args[1:]))

    if args and args[0] == "digest":
        from erudition import digest

        raise SystemExit(digest.run(args[1:]))

    if args and args[0] == "pending":
        from erudition import pending

        raise SystemExit(pending.run(args[1:]))

    if args and args[0] == "scope":
        from erudition import scope_cli

        raise SystemExit(scope_cli.run(args[1:]))

    if args and args[0] == "access":
        from erudition import access_cli

        raise SystemExit(access_cli.run(args[1:]))

    if args and args[0] == "zone":
        from erudition import access_cli

        raise SystemExit(access_cli.run_zone(args[1:]))

    from erudition import server

    server.mcp.run()
