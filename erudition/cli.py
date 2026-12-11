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

import importlib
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
    if command not in PERSONAL_ONLY:
        return None
    return account_refusal(f"erudition {command}", rest)


def account_refusal(what: str, rest: list[str]) -> str | None:
    """Why `what` may not run here, else None: it runs only for the
    personal account (a shell without CLAUDE_CONFIG_DIR, or one whose
    config folder resolves to it)."""
    from erudition import access

    if access.env_config_dir() is None:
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
    return f"Refused: only the personal account can run {what} (this is {account.id})."


RUNNERS: dict[str, tuple[str, str]] = {
    "hook": ("erudition.hooks", "run_hook_cli"),
    "bootstrap": ("erudition.bootstrap", "run"),
    "doctor": ("erudition.doctor", "run"),
    "lint": ("erudition.lint", "run"),
    "digest": ("erudition.digest", "run"),
    "pending": ("erudition.pending", "run"),
    "access": ("erudition.access_cli", "run"),
    "zone": ("erudition.access_cli", "run_zone"),
    "scope": ("erudition.scope_cli", "run"),
    "upgrade": ("erudition.upgrade", "run"),
}
COMMANDS = tuple(RUNNERS)


def usage() -> str:
    return (f"erudition commands: {', '.join(COMMANDS)}, --version, --help. "
            "With no arguments it starts the MCP server.")


def main(argv: list[str] | None = None) -> None:
    """With no arguments, start the MCP server (how MCP clients launch it).
    A known command runs; any other first argument exits 2 naming them."""
    args = sys.argv[1:] if argv is None else argv
    if not args:
        from erudition import server

        server.mcp.run()
        return
    command = args[0]
    if command in ("--version", "-V"):
        import erudition

        print(f"erudition {erudition.__version__}")
        raise SystemExit(0)
    _utf8_output()
    if command in ("--help", "-h"):
        print(usage())
        raise SystemExit(0)
    if command not in RUNNERS:
        print(f"erudition: unknown command {command}. {usage()}", file=sys.stderr)
        raise SystemExit(2)
    refusal = personal_only_refusal(command, args[1:])
    if refusal:
        print(refusal)
        raise SystemExit(1)
    module, function = RUNNERS[command]
    run = getattr(importlib.import_module(module), function)
    raise SystemExit(run(args if command == "hook" else args[1:]))
