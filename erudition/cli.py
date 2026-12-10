"""The `erudition` command.

Subcommands: `hook <name>` (a Claude Code hook), `bootstrap` (set up this
machine from a vault), `doctor` (check it), `lint` (check the vault's
notes), `digest` (transcripts and commits into Log lines), `pending` (review
draft Log lines), `access` (see, approve, migrate, export or purge access),
`zone` (add a zone, grant or revoke it), `scope` (v5 aliases), `upgrade`
(install the version the vault pins). `--version` (or `-V`) prints the
version. With no arguments it starts the MCP server; any other first
argument exits 2 naming the commands. Subcommands are dispatched before erudition.server is imported, because that module resolves
its config at import time and can't see the hook's project folder
($CLAUDE_PROJECT_DIR): importing it first would make a hook fail on a
machine where the vault comes only from that folder.
"""

from __future__ import annotations

import sys
from pathlib import Path


def _utf8_output() -> None:
    """Piped output defaults to the ANSI code page on Windows (cp1252), which
    can't encode the ✅/↷/⚠️ these commands print. Claude Code always reads
    hooks through a pipe, so without this a warning would crash the hook.
    """
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


PERSONAL_ONLY = ("bootstrap", "doctor", "lint", "pending", "upgrade")


def personal_only_refusal(command: str, rest: list[str]) -> str | None:
    """Why `erudition <command>` may not run here, else None. bootstrap,
    doctor, lint and pending read the whole vault and the live manifest, and
    upgrade replaces the install every account shares, so only the personal
    account runs them; a work shell reaches them through Bash."""
    from erudition import access

    if command not in PERSONAL_ONLY or access.env_config_dir() is None:
        return None
    vault: Path | None = None
    if "--vault" in rest and rest.index("--vault") + 1 < len(rest):
        vault = Path(rest[rest.index("--vault") + 1]).expanduser()
    else:
        try:
            from erudition.config import load_config

            vault = load_config().vault_path
        except Exception:  # noqa: BLE001
            vault = None
    account = access.current_account(vault or Path("."))
    if account.kind == "personal":
        return None
    return f"Refused: only the personal account can run erudition {command} (this is {account.id})."


COMMANDS = ("hook", "bootstrap", "doctor", "lint", "digest", "pending", "access", "zone", "scope", "upgrade")


def main(argv: list[str] | None = None) -> None:
    """With no arguments, start the MCP server (how MCP clients launch it).
    A known command runs; any other first argument exits 2 naming them."""
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] in ("--version", "-V"):
        import erudition

        print(f"erudition {erudition.__version__}")
        raise SystemExit(0)
    if args:
        _utf8_output()
    if args and args[0] not in COMMANDS:
        print(f"erudition: unknown command {args[0]}; known: {', '.join(COMMANDS)}, --version. "
              "With no arguments it starts the MCP server.", file=sys.stderr)
        raise SystemExit(2)
    refusal = personal_only_refusal(args[0], args[1:]) if args else None
    if refusal:
        print(refusal)
        raise SystemExit(1)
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

    if args and args[0] == "upgrade":
        from erudition import upgrade

        raise SystemExit(upgrade.run(args[1:]))

    from erudition import server

    server.mcp.run()
