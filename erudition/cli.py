"""The `erudition` command.

Subcommands: `hook <name>` (a Claude Code hook), `bootstrap` (set up this
machine from a vault), `doctor` (check it), `lint` (check the vault's
notes), `digest` (transcripts and commits into Log lines), `pending` (review
draft Log lines), `access` (see, approve, export or purge access),
`zone` (add a zone, grant or revoke it), `scope` (v5 aliases), `pin` (see or
raise the version the vault wants), `upgrade` (install it), `ui` (the home
screen in the browser). `--version` (or `-V`) prints the version. With no arguments it starts the MCP server; any other first
argument exits 2 naming the commands. Subcommands are dispatched before erudition.server is imported, because that module resolves
its config at import time and can't see the hook's project folder
($CLAUDE_PROJECT_DIR): importing it first would make a hook fail on a
machine where the vault comes only from that folder.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path


def account_refusal(what: str, rest: list[str]) -> str | None:
    """Why `what` may not run here, else None: it runs only for the
    personal account (a shell without CLAUDE_CONFIG_DIR, or one whose
    config folder resolves to it)."""
    from erudition import access

    if access.env_config_dir() is None:
        return None
    if "--vault" in rest[:-1]:
        vault = Path(rest[rest.index("--vault") + 1]).expanduser()
    else:
        try:
            from erudition.config import from_working_folder

            vault = from_working_folder().vault_path
        except Exception:  # noqa: BLE001
            vault = Path(".")
    account = access.current_account(vault)
    if account.kind == "personal":
        return None
    return refusal(what, account.id)


def refusal(what: str, account_id: str) -> str:
    return f"Refused: only the personal account can run {what} (this is {account_id})."


RUNNERS: dict[str, tuple[str, str]] = {
    "hook": ("erudition.hooks", "run_hook_cli"),
    "bootstrap": ("erudition.bootstrap", "run"),
    "doctor": ("erudition.doctor", "run"),
    "lint": ("erudition.lint", "run"),
    "digest": ("erudition.digest", "run"),
    "pending": ("erudition.pending", "run"),
    "access": ("erudition.access_cli", "run"),
    "zone": ("erudition.access_cli", "run_zone"),
    "scope": ("erudition.access_cli", "run_scope"),
    "pin": ("erudition.pins", "run"),
    "upgrade": ("erudition.upgrade", "run"),
    "ui": ("erudition.ui", "run"),
}
COMMANDS = tuple(RUNNERS)
USAGE = (
    f"erudition commands: {', '.join(COMMANDS)}, --version, --help. "
    "With no arguments it starts the MCP server."
)


def main(argv: list[str] | None = None) -> None:
    """With no arguments, start the MCP server (how MCP clients launch it).
    A known command runs; any other first argument exits 2 naming them.

    bootstrap, doctor, lint and pending read the whole vault and the live
    manifest, and upgrade replaces the install every account shares, so only
    the personal account runs them; a work shell reaches them through Bash."""
    from erudition import programs

    programs.leave_out_the_current_folder()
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
    # platform: piped output defaults to the ANSI code page on Windows (cp1252), which can't encode the ✅/↷/⚠️
    # platform: these commands print; Claude Code reads hooks through a pipe, so a warning would crash the hook.
    # platform: what it sends a hook is UTF-8, and one byte without a letter in cp1252 makes the whole input unreadable.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if command in ("--help", "-h"):
        print(USAGE)
        raise SystemExit(0)
    if command not in RUNNERS:
        print(f"erudition: unknown command {command}. {USAGE}", file=sys.stderr)
        raise SystemExit(2)
    if command in ("bootstrap", "doctor", "lint", "pending", "upgrade"):
        refused = account_refusal(f"erudition {command}", args[1:])
        if refused:
            print(refused)
            raise SystemExit(1)
    module, function = RUNNERS[command]
    run = getattr(importlib.import_module(module), function)
    raise SystemExit(run(args if command == "hook" else args[1:]))
