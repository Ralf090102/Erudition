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
import os
import sys
from pathlib import Path

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Sequence

    from erudition.access import Account

_READ_THE_WORKING_FOLDERS_VAULT = ("erudition pending", "erudition digest --stats")


def account_refusal(what: str, rest: list[str]) -> str | None:
    """Why `what` may not run here, else None: it runs only for the
    personal account (a shell without CLAUDE_CONFIG_DIR, or one whose
    config folder is the personal one in every vault concerned)."""
    from erudition import access

    if access.env_config_dir() is None:
        return None
    named, home = _options(rest)
    found: list[Path | None] = []
    if what in _READ_THE_WORKING_FOLDERS_VAULT:
        found = working_folders_vault()
    elif not named:
        named = _vaults_doctor_finds(home)
    account = account_here(named, found)
    if account.kind == "foreign" and not _options(rest)[0] and nobody_says():
        return f"Refused: {NOBODY_SAYS}."
    return None if account.kind == "personal" else refusal(what, account.id)


NOBODY_SAYS = (
    "nothing says whose Claude account this is, as there is no approved lock where this machine's vault should be; "
    "if the vault was moved, leave nothing in its old place and run erudition bootstrap --vault <its new place>"
)


def nobody_says() -> bool:
    """Whether this machine's own vault has no lock that can be read. It is
    not said whether a vault is there: an account can have any folder named."""
    from erudition import access
    from erudition.config import configured_vault_path

    try:
        vault = configured_vault_path()
        return vault is None or isinstance(access.load_lock(vault), access.LockProblem)
    except (OSError, RuntimeError, ValueError):
        return True


def account_here(named: Sequence[Path], found: Sequence[Path | None] = ()) -> Account:
    """The account this process runs under, asked of every vault concerned:
    this machine's own, which the working folder never says, and the one the
    command would read, `named` to it or `found` through an `erudition.toml`
    in the working folder. One config folder can be the personal account's
    in a vault and a work account's in another, so it is personal only when
    each of them says so, and else what the first of them that doesn't calls
    it. One that is `found` can take that away and never give it. None is a
    vault that can't be told: like a lock that can't be read, it says it of
    no folder but Claude Code's own default. A configured vault that isn't
    there holds nothing to read, so where another vault is named that one
    answers: `bootstrap` mends the config of a vault that was moved."""
    from erudition.config import configured_vault_path

    vouching: list[Path | None] = [*named]
    try:
        if own := configured_vault_path():
            vouching.insert(0, own)
    except (OSError, RuntimeError, ValueError):
        pass
    said = [_account_in(vault) for vault in (*(vouching or [None]), *found)]
    return next((account for account in said if account.kind != "personal"), said[0])


def _account_in(vault: Path | None) -> Account:
    from erudition import access

    lock: access.AccessTable | access.LockProblem = access.LockProblem("unreadable")
    if vault is not None:
        try:
            lock = access.load_lock(vault)
        except (OSError, ValueError):
            pass
    return access.current_account(vault or Path("."), lock=lock)


def why_not_opened(vault: Path) -> str | None:
    """Why a command of the personal account may not open `vault`, the folder
    it has settled on, else None. Each asks right before it reads there: what
    was asked at its start is what the options and configs named then, and
    since then a prompt was answered, or a link leads elsewhere. A folder
    that isn't there can't be asked, nor can a path that has become a link,
    and it is asked before that look and after, so that the lock read is
    the folder's own."""
    from erudition import access

    if access.env_config_dir() is None:
        return None
    account = account_here([vault])
    try:
        is_there = os.path.isdir(vault) and vault.resolve(strict=True) == vault
    except (OSError, RuntimeError, ValueError):
        is_there = False
    if not is_there:
        return f"{vault} is not a folder"
    if account.kind == "personal":
        account = account_here([vault])
    return None if account.kind == "personal" else f"only the personal account can open this vault (this is {account.id})"


def named_vault(given: str | None) -> list[Path]:
    """The folder `--vault` names, as a list, empty without one. With a `~`
    it is two where both are there: `lint` takes that for the home folder,
    and `doctor`, `bootstrap` and `upgrade` for a folder of that name."""
    if not given:
        return []
    from_home, as_it_is = _as_opened(given), _resolved(Path(given))
    return [from_home, as_it_is] if from_home != as_it_is and os.path.isdir(as_it_is) else [from_home]


def _as_opened(given: str) -> Path:
    """The folder a command opens for this text. What it says is settled only
    as a path: `./~/x` is in the home folder too, and Windows opens the
    folder `x` for `x ` at the end of a path but not within one."""
    return _resolved(Path(os.path.expanduser(Path(given))))


def _resolved(path: Path) -> Path:
    try:
        return path.resolve()
    except (OSError, RuntimeError, ValueError):
        return path


def working_folders_vault() -> list[Path | None]:
    """The vault of a command that takes `config.from_working_folder`, as a
    list, empty when it has none: the command says so and reads nothing."""
    from erudition.config import EruditionConfigError, from_working_folder

    try:
        return [from_working_folder().vault_path]
    except EruditionConfigError:
        return []
    except (OSError, RuntimeError, ValueError):
        return [None]


def _options(rest: list[str]) -> tuple[list[Path], Path]:
    """The vault of `--vault` and the folder of `--home`, spelled in any way
    argparse takes: `--vault x`, `--vault=x`, shortened, or twice, when the
    last one counts. Options that the command will refuse name nothing."""
    import argparse

    parser = argparse.ArgumentParser(add_help=False, exit_on_error=False)
    parser.add_argument("--vault")
    parser.add_argument("--home")
    try:
        given = parser.parse_known_args(rest)[0]
    except argparse.ArgumentError:
        return [], Path.home()
    return named_vault(given.vault), _resolved(Path(given.home)) if given.home else Path.home()


def _vaults_doctor_finds(home: Path) -> list[Path]:
    """Where `doctor`, `bootstrap` and `upgrade` look without `--vault`: the
    current folder when it is a vault, and the one `home`'s config names, if
    it is there."""
    from erudition import bootstrap

    here, configured = Path.cwd(), bootstrap.user_config(home).get("vault_path")
    found = [here] if bootstrap.not_a_vault(here, bootstrap.configured_manifest_path(home)) is None else []
    named = _as_opened(configured) if isinstance(configured, str) and configured else None
    return [*found, named] if named and os.path.isdir(named) else found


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
    "verify": ("erudition.verify", "run"),
    "jobs": ("erudition.jobs", "run"),
}
COMMANDS = tuple(RUNNERS)
USAGE = (
    f"erudition commands: {', '.join(COMMANDS)}, --version, --help. "
    "With no arguments it starts the MCP server."
)


def main(argv: list[str] | None = None) -> None:
    """With no arguments, start the MCP server (how MCP clients launch it).
    A known command runs; any other first argument exits 2 naming them.

    bootstrap, doctor and pending read the whole vault and the live
    manifest, and upgrade replaces the install every account shares, so only
    the personal account runs them; a work shell reaches them through Bash.
    lint asks for itself which account runs it."""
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
    if command in ("bootstrap", "doctor", "pending", "upgrade"):
        refused = account_refusal(f"erudition {command}", args[1:])
        if refused:
            print(refused)
            raise SystemExit(1)
    module, function = RUNNERS[command]
    run = getattr(importlib.import_module(module), function)
    raise SystemExit(run(args if command == "hook" else args[1:]))
