"""`stop`: after each turn, mirror memory, lint, re-render the Dashboard, commit
and push. A work account's turn mirrors and renders nothing."""

from __future__ import annotations

import dataclasses
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from erudition import access, git_utils, hook_account
from erudition.config import configured_vault_path, from_project_folder
from erudition.hook_account import (
    err, load_scope, one_at_a_time, refresh_deny_rules, scope_sync_status, scoped_error,
)
from erudition.manifest import ManifestError, host_key
from erudition.syncing import _access_hold, _daily_problems
from erudition.vault import Vault

if TYPE_CHECKING:
    from erudition.lint import VaultScan


def _sync_vault_memory(config, hook_input: dict | None) -> tuple[bool, str]:
    """The Stop hook's memory sync. (False, line) when the user should see
    the line; (True, line) when there is nothing to tell."""
    from erudition import memory_sync

    vault = _mirrored_vault(config, hook_input or {})
    if vault is None:
        return True, "not a session in the vault"
    target = memory_sync.destination(config.local_memory_dir, (hook_input or {}).get("transcript_path"), vault)
    refusal = _mirror_refusal(dataclasses.replace(config, vault_path=vault), target)
    if refusal:
        return False, refusal
    report = memory_sync.mirror(vault / config.memory_folder, target, config.memory_folder, vault)
    return not report.notice, report.notice or report.message


def _mirrored_vault(config, hook_input: dict) -> Path | None:
    """The vault whose memories this session's Claude folder gets, or None.

    A session gets them when its project folder lies in the configured vault
    or is a vault itself. Any other repo has memories of its own and gets
    none, unless `memory_mirror = "everywhere"` or a `local_memory_dir` asks
    for it. A hook's config takes the project folder for the vault when no
    env var names one, so the vault is worked out here."""
    configured = configured_vault_path()
    project = os.environ.get("CLAUDE_PROJECT_DIR") or hook_input.get("cwd")
    if configured is not None and (config.local_memory_dir or (project and hook_account.inside(project, configured))):
        return configured
    own = Path(project).resolve() if project and _is_a_vault(Path(project), config.manifest_path) else None
    return own or (configured if config.memory_mirror == "everywhere" else None)


def _is_a_vault(folder: Path, manifest_path: str) -> bool:
    from erudition.bootstrap import not_a_vault

    return not_a_vault(folder, manifest_path) is None


def _mirror_refusal(config, target: Path) -> str | None:
    """Why the memory mirror must not write to `target`: it lies inside a
    non-personal account's Claude config folder (from the live `[accounts]`
    or the approved lock), or inside a CLAUDE_CONFIG_DIR
    other than the personal one; or neither the manifest nor the lock can say
    which folders those are. None when the target is fine."""
    tables: list[access.AccessTable] = []
    unknown = None
    try:
        tables.append(Vault.of(config).manifest.access)
    except ManifestError as exc:
        err(f"scope config folders unknown: {exc}")
        unknown = exc
    lock = access.load_lock(config.vault_path)
    if isinstance(lock, access.AccessTable):
        tables.append(lock)
    elif unknown is not None:
        return f"sync refused: can't tell which Claude config folders belong to other accounts ({unknown})"
    folders: dict[str, Path] = {}
    for table in tables:
        for account_id in table.accounts:
            folder = access.account_config_dir(table, account_id, host_key())
            if account_id != access.PERSONAL and folder is not None:
                folders.setdefault(f"account {account_id}", folder)
    env_dir = access.env_config_dir()
    if env_dir is not None and not access.same_folder(env_dir, access.personal_config_dir()):
        folders["CLAUDE_CONFIG_DIR"] = env_dir
    for label, folder in folders.items():
        if access.inside(target, folder):
            return f"sync refused: {target} is inside {label}'s Claude config folder, not the personal one"
    return None


def _git_sync_at_stop(config, say) -> None:
    """After the memory sync: commit and push the turn's changes when the
    vault's manifest turns git sync on. A scan hit, or a scan that can't
    run, skips the commit. Every warning goes to `say`.
    """
    try:
        manifest = Vault.of(config).manifest
    except ManifestError as exc:
        say(f"git sync skipped: {exc}")
        return
    folder = git_utils.git_folder(config.vault_path) if manifest.git_sync_enabled else None
    if folder is None:
        return
    for line in one_at_a_time(config.vault_path, _commit_and_push, config, manifest, folder):
        say(line)


def _commit_and_push(config, manifest, folder: Path) -> list[str]:
    try:
        problems = _daily_problems(config, manifest)
    except Exception as exc:  # noqa: BLE001
        return [f"⚠️ Daily scan could not run ({exc}); not committed. The next Stop retries."]
    held = [f"⚠️ {problem}; not committed. Fix the line, the next Stop commits it." for problem in problems]
    return held or git_utils.sync_at_stop(config.vault_path, folder=folder)


def _lint_at_stop(config, share: Callable[[VaultScan], object]) -> str | None:
    """Lint the vault when it changed; a message for new findings in changed
    files, else None. What it read goes to `share`."""
    from erudition import lint

    vault = Vault.of(config)
    interface = vault.interface
    return lint.stop_check(config.vault_path, interface, reach=lint.Reach.of(vault), share=share) if interface else None


def _dashboard_at_stop(config, read: VaultScan | None, since: int) -> None:
    """Re-render the Dashboard when a note changed since the last render, from
    what lint `read` when no file changed since: when each has the time that
    lint saw, and none a time so near to `since`, when lint began, that a
    write after its look could have left the same."""
    from erudition import lint, render, vaultscan

    vault = Vault.of(config)
    interface = vault.interface
    if interface is None:
        return
    mtimes = lint.file_mtimes(config.vault_path)
    if render.dashboard_is_stale(config.vault_path, interface, mtimes):
        is_as_read = read is not None and read.files == mtimes and not any(vaultscan.may_hide_a_write(int(at * 1e9), since) for at in mtimes.values())
        model = render.build_model(config.vault_path, interface, vault.manifest, read if is_as_read else None)
        render.write_dashboard(config.vault_path, interface, vault.manifest, host_key(), model)


def personal_stop(hook_input: dict) -> dict:
    """A personal Stop: mirror memory, lint, re-render the Dashboard, refresh
    the deny rules, commit and push. Never raises. Every failure is a line
    on stderr and in `systemMessage`, which is what the user sees: Claude
    Code hides the stderr of a hook that exits 0."""
    lines: list[str] = []

    def say(line: str) -> None:
        err(line)
        lines.append(line)

    def attempt(label: str, step, *args):
        try:
            return step(*args)
        except Exception as exc:  # noqa: BLE001
            say(f"{label}: {exc}")

    try:
        config = from_project_folder()
        synced = attempt("memory sync failed", _sync_vault_memory, config, hook_input)
        if synced and not synced[0]:
            say(synced[1])
        read: list[VaultScan] = []
        since = time.time_ns()
        message = attempt("lint skipped", _lint_at_stop, config, read.append)
        if message:
            lines.append(message)
        attempt("dashboard render skipped", _dashboard_at_stop, config, next(iter(read), None), since)
        refresh_deny_rules(config.vault_path, say=say)
        _git_sync_at_stop(config, say)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        say(f"erudition hook stop failed: {exc}")
    return {"systemMessage": "\n".join(lines)} if lines else {}


def scope_skips_mirror(view) -> bool:
    """A scoped Stop never mirrors the vault's memory folder."""
    return view is not None


def scope_stop(name: str, hook_input: dict) -> dict:
    """A scoped Stop: lint the scope's notes against their own baseline,
    then commit and push. No memory mirror, no Dashboard. The commit is
    held for an unsafe Daily line, a Daily scan that can't run, or access
    files that may differ from what the personal account pushed."""
    from erudition import lint

    config, manifest, view = load_scope(name, "stop")
    refresh_deny_rules(config.vault_path, name)
    if not scope_skips_mirror(view):
        _sync_vault_memory(config, hook_input)
    messages: list[str] = []
    try:
        vault = Vault.with_manifest(config.vault_path, manifest)
        interface = vault.interface
        message = interface and lint.stop_check(
            config.vault_path,
            interface,
            only=view.zone_notes("write"),
            state_name=f"lint-{name}",
            reach=lint.Reach.of(vault, view),
        )
        if message:
            messages.append(message)
    except Exception as exc:  # noqa: BLE001
        err(f"lint skipped: {scoped_error(exc, name, 'stop', config.vault_path)}")
    folder = git_utils.git_folder(config.vault_path) if manifest.git_sync_enabled else None
    if folder is not None:
        hold: list[str] = []
        warnings = one_at_a_time(config.vault_path, _scope_commit_and_push, name, config, manifest, hold, folder)
        messages.extend(hold or scope_sync_status(warnings))
    return {"systemMessage": "\n".join(messages)} if messages else {}


def _scope_commit_and_push(name: str, config, manifest, hold: list[str], folder: Path | None = None) -> list[str]:
    """The account's git step: its raw warnings, or a status line in `hold`
    when nothing may be committed, or when the commit to push holds access
    files that changed after that was checked."""
    def may_push(tip: git_utils.Tip) -> bool:
        changed = _access_hold(config, tip)
        if changed:
            hold.append(hook_account.scope_status(changed))
        return changed is None

    held: str | None = "held"
    try:
        problems = _daily_problems(config, manifest)
    except Exception as exc:  # noqa: BLE001
        err(f"daily scan skipped: {scoped_error(exc, name, 'stop', config.vault_path)}")
    else:
        held = "held" if problems else _access_hold(config)
    if held is None:
        return git_utils.sync_at_stop(config.vault_path, may_push, name, folder)
    hold.append(hook_account.scope_status(held))
    return []
