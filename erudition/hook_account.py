"""What every hook step shares: the vault and the account it runs as, what its
errors may say to that account, and its turn at the vault."""

from __future__ import annotations

import contextlib
import io
import os
import sys
from pathlib import Path
from types import ModuleType

from erudition import access
from erudition.config import EruditionConfig, configured_vault_path, from_machine, from_project_folder
from erudition.manifest import ManifestError


def err(line: object) -> None:
    print(line, file=sys.stderr)


def is_unloaded(exc: BaseException) -> bool:
    """Whether a module that is loaded when it comes to it wasn't: it isn't there, is cut off, can't be read or ended with
    an error of its own. Half of a file may load, and then lacks what stood in the other half."""
    if isinstance(exc, (ImportError, SyntaxError)) or type(exc) is NameError or isinstance(getattr(exc, "obj", None), ModuleType):
        return True
    trace = exc.__traceback__
    while trace:
        code = trace.tb_frame.f_code
        if code.co_name == "<module>" or code.co_filename.startswith("<frozen importlib"):
            return True
        trace = trace.tb_next
    return False


def session_context(content: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": content}}


def prompt_context(content: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": content}}


def access_vault() -> Path:
    """The vault whose approved lock decides which account a hook runs as.

    The configured vault (config.configured_vault_path), the one the scoped
    hooks and the MCP server then run on; $CLAUDE_PROJECT_DIR only when no
    vault is configured at all. A work account's hooks are user-level and
    fire in every repo, where the project folder is the repo, which a session
    can write. So a personal session in a second vault is judged by the
    configured vault's lock too. Raises when the configured vault is missing.
    """
    vault = configured_vault_path()
    return vault if vault is not None else from_project_folder().vault_path


SYNC_WAIT_SECONDS = 30


def one_at_a_time(vault: Path, step, *args) -> list[str]:
    """`step(*args)`'s lines, run while no other sync touches the vault."""
    from erudition import syncing

    try:
        with syncing.lock(vault, SYNC_WAIT_SECONDS):
            return step(*args)
    except OSError as exc:
        return [f"⚠️ git sync skipped: {exc}"]


def inside(child: str, parent: Path) -> bool:
    try:
        return Path(child).resolve().is_relative_to(Path(parent).resolve())
    except (OSError, ValueError):
        return False


def is_in_the_vault(hook_input: dict, vault: Path) -> bool:
    """Whether the session's project is the vault, whose own hooks then sync
    it. The project folder decides, not where the session has since gone:
    Claude Code loads a project's hooks once."""
    return inside(os.environ.get("CLAUDE_PROJECT_DIR") or hook_input.get("cwd") or os.getcwd(), vault)


def rights_mark(config: EruditionConfig) -> str:
    """A hash of what judges an account, as it is on the disk now: the
    approved lock and the manifest. Empty when one of them can't be read."""
    import hashlib

    from erudition import dailynote

    try:
        parts = [hashlib.sha256(dailynote.bytes_in(config.vault_path / path)).digest() for path in (access.LOCK_PATH, config.manifest_path)]
    except OSError:
        return ""
    return hashlib.sha256(b"".join(parts)).hexdigest()


SCOPE_STATUS = {
    "sync": "Vault sync failed; open a personal session to fix it.",
    "conflict": "Vault has unresolved conflicts; open a personal session.",
    "version": "Erudition {installed} differs from the pinned {pin}.",
    "ready": "Erudition {pin} is ready and {installed} is installed: click Install on Erudition's page.",
    "held_back": "Erudition {held} is held back on this machine; {installed} is in use.",
    "host": "Unknown host {host} in the manifest.",
    "held": "Vault commit held: a Daily line needs fixing; open a personal session.",
    "access": "stop: access files changed outside the personal account; not committed",
    "upstream": "Vault commit held: the branch has no upstream; open a personal session.",
}


def scope_status(kind: str, **values: str) -> str:
    """One of the fixed scope-mode status lines."""
    return SCOPE_STATUS[kind].format(**values)


PROMPT_RECORD_WAIT_SECONDS = 1.0


def _record_wait(surface: str) -> float | None:
    """How long hook `surface` may wait for the vault's lock to record a
    refusal: at a prompt a person waits with it."""
    return PROMPT_RECORD_WAIT_SECONDS if surface == "prompt" else None


def load_scope(name: str, surface: str):
    """(config, manifest, AccountView) for hook `surface` run as account
    `name`. The vault comes from ERUDITION_VAULT_PATH or the user config,
    never the project folder; the account's table comes from the approved
    lock. Raises ScopeError, logged as a refusal, when the lock doesn't
    approve the account."""
    from erudition.vault import Vault

    config = from_machine()
    lock = access.load_lock(config.vault_path)
    if not isinstance(lock, access.AccessTable) or name not in lock.accounts:
        from erudition import refusals

        problem = lock.kind if isinstance(lock, access.LockProblem) else "not in access.lock"
        refusals.record(
            config.vault_path, account=name, action="use", path="", zone=None, rule=f"lock: {problem}", surface=surface,
            wait=_record_wait(surface),
        )
        raise access.ScopeError(f"{access.NOT_APPROVED} ({name}: {problem})")
    return config, Vault.of(config).manifest, access.AccountView(name, lock, config.vault_path)


def scope_sync_status(warnings: list[str]) -> list[str]:
    """Git sync warnings as fixed strings. The raw text, which can list any
    zone's note paths, is not shown to the account."""
    out = []
    for warning in warnings:
        if warning.startswith("⚠️"):
            status = scope_status("conflict" if "onflict" in warning else "sync")
            if status not in out:
                out.append(status)
    return out


def scoped_error(
    exc: BaseException, account: str | None = None, surface: str = "hook", vault: Path | None = None
) -> str:
    """What a hook's failure shows a non-personal session: never the error
    text, which can quote the live manifest, a note or another account. The
    full error goes to the vault's refusal log (when the vault is known),
    which `erudition access show <account>` shows the personal account.
    With no vault to record it in, stderr gets the two error types."""
    from erudition import refusals
    from erudition.interface import InterfaceError

    where = vault
    if where is None:
        try:
            where = access_vault()
        except Exception as lookup:  # noqa: BLE001
            err(f"erudition hook: {type(exc).__name__}; no vault to record it in ({type(lookup).__name__})")
    if where is not None:
        refusals.record(
            where,
            account=account or "unknown",
            action="hook",
            path="",
            zone=None,
            rule=f"{type(exc).__name__}: {exc}",
            surface=f"hook {surface}",
            wait=_record_wait(surface),
        )
    if isinstance(exc, (ManifestError, InterfaceError)):
        return access.CONFIG_ERROR
    return f"{type(exc).__name__} (the full error is in `erudition access show`, from the personal account)"


def account_of(hook_input: dict, quiet: bool):
    """(the vault or None, its lock or the problem with it, the account this
    process runs under). The account comes from `transcript_path`, which a
    shell can't unset; a hook never uses the live manifest's access table.
    `quiet`: nothing is said of a vault that can't be told, and what doesn't
    load is raised: it says nothing about the account."""
    vault: Path | None = None
    try:
        vault = access_vault()
        lock = access.load_lock(vault)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        if quiet and is_unloaded(exc):
            raise
        if not quiet:
            err(f"account check without a vault: {exc}")
        lock = access.LockProblem("unreadable", f"no vault: {exc}")
    return vault, lock, _account(hook_input, vault, lock)


def _account(hook_input: dict, vault: Path | None, lock: access.AccessTable | access.LockProblem) -> access.Account:
    transcript = hook_input.get("transcript_path")
    return access.current_account(vault or Path("."), transcript if isinstance(transcript, str) else None, lock=lock)


def account_after_a_failure(hook_input: dict) -> access.Account:
    """Whose session it is when something didn't load. The lock may be what
    can't be read for that: its folder still tells the personal account from
    every other one."""
    try:
        return account_of(hook_input, quiet=True)[2]
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        return _account(hook_input, None, access.LockProblem("unreadable", type(exc).__name__))


def refresh_deny_rules(vault: Path, account: str | None = None, say=err) -> None:
    """Rewrite the work accounts' deny rules from the approved lock; a
    no-op when the lock and the repos under projects_root haven't changed.
    Run by `account`'s scoped hook, it reports only how many of that
    account's rules changed: the rules name other accounts and their repos.
    A failure goes to `say`."""
    from erudition import denyrules

    quiet = io.StringIO()
    try:
        with contextlib.redirect_stderr(quiet) if account else contextlib.nullcontext():
            changes = denyrules.refresh(vault)
    except Exception as exc:  # noqa: BLE001
        say(f"deny rules not refreshed: {scoped_error(exc, account, 'deny rules', vault) if account else access.shown(str(exc))}")
        return
    if account:
        mine = [c for c in changes if c.account == account]
        if mine:
            err(f"deny rules: {len(mine)} change(s) for {account}")
        if f"deny rules for {account} not updated" in quiet.getvalue():
            err(f"deny rules for {account} not updated: {access.CONFIG_ERROR}")
        return
    for change in changes:
        err(access.shown(f"deny rule {'added' if change.added else 'removed'} for {change.account}: {change.rule}"))


def follow_the_lock_unseen(vault: Path) -> None:
    """The same for a program whose output goes into a file, which any account
    may read. An account that is skipped is for `doctor` to tell."""
    from erudition import denyrules, manifest

    try:
        lock = access.load_lock(vault)
        if isinstance(lock, access.AccessTable):
            denyrules.follow_the_lock(vault, lock, manifest.host_key())
    except Exception as exc:  # noqa: BLE001
        err(f"deny rules not refreshed: {type(exc).__name__}")


def active_scope(requested: str | None, hook_input: dict, surface: str) -> str | None:
    """The scope hook `surface` runs as (None: personal), decided by the
    account it runs under (access.current_account) and narrowed by
    `--scope`. Raises AccessRefused, logged as a refusal when the vault is
    known, when the hook must do nothing."""
    vault, lock, account = account_of(hook_input, quiet=False)
    try:
        return access.run_as(account, requested, lock, hook=True)
    except access.AccessRefused as exc:
        from erudition import refusals

        if vault is not None:
            rule = f"lock: {lock.kind}" if isinstance(lock, access.LockProblem) else exc.detail
            refusals.record(
                vault, account=requested or account.id, action="use", path="", zone=None, rule=rule, surface=surface,
                wait=_record_wait(surface),
            )
        raise
