"""`git-guard`: the destructive-command check for every session, then what an
account may commit to and which repos need a reviewer.

The destructive-command check fails open. The other two refuse a non-personal
account's command when they can't judge it, and allow the personal account's;
when nothing says which account it is, they refuse every command."""

from __future__ import annotations

from pathlib import Path

from erudition import access, git_utils, hook_account, shellread
from erudition.hook_account import err, scoped_error
from erudition.manifest import host_key
from erudition.vault import Vault


@shellread.judging()
def git_guard(hook_input: dict) -> tuple[int, str]:
    """The destructive-command check (fails open), then, for a non-personal
    account, the repo and access checks (fail closed). A call with no
    readable command says so, and is blocked for a non-personal account, and
    so is one that takes too long to judge: one limit holds for all of it."""
    from erudition import guard, review

    tool = hook_input.get("tool_name")
    if isinstance(tool, str) and review.is_merge_tool(tool):
        return _merge_tool_guard(hook_input, tool)
    try:
        code, message = guard.check(hook_input)
    except Exception as exc:  # noqa: BLE001
        err(f"erudition hook git-guard failed (allowing): {exc}")
        code, message = guard.ALLOW, ""
    if code != guard.ALLOW:
        return code, message
    tool_input = hook_input.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if command == "":
        return guard.ALLOW, ""
    if not isinstance(command, str):
        err("erudition hook git-guard: no readable command in the hook input")
        command = None
    try:
        return _account_guard(hook_input, command)
    except shellread.TooMuchError as exc:
        return guard.BLOCK, f"BLOCKED: {exc}."
    except Exception as exc:  # noqa: BLE001
        return guard.BLOCK, f"BLOCKED: git-guard couldn't check this command ({scoped_error(exc, None, 'git-guard')})."


def _account_guard(hook_input: dict, command: str | None) -> tuple[int, str]:
    """The review policy for every account (`_review_guard`); before it, for
    a non-personal account, `guard.account_block`."""
    from erudition import guard

    vault, lock, account = hook_account.account_of(hook_input, quiet=True)
    table = lock if isinstance(lock, access.AccessTable) else None
    cwd = hook_input.get("cwd")
    cwd = cwd if isinstance(cwd, str) else None
    if account.kind == "personal":
        return (guard.ALLOW, "") if command is None else _review_guard(command, cwd, vault, table, strict=False)
    if command is None:
        return guard.BLOCK, "BLOCKED: git-guard couldn't read this command."
    host = host_key()

    def can_write(repo: Path) -> str | None:
        from erudition import denyrules

        root = _projects_root(vault, table, host)
        if root is None:
            return (
                f"{account.id} can't commit or push on {host}: the approved access has no projects_root for "
                f"{host}, so no repo can be judged (ask the user to add [hosts.{host}] and approve)"
            )
        repo = git_utils.in_projects_root(repo, root)[0]
        top = access._top_folder(repo, root)
        if top is None:
            return None
        if table is None:
            return f"{access.NOT_APPROVED} ({account.id}: access.lock {lock.kind}); no commit or push under {root}"
        zone = denyrules.folder_zone(table, root / top, root, vault)
        spec = table.accounts.get(account.id)
        if zone is None or (zone != access.PERSONAL and spec is not None and spec.allows(zone, "write")):
            return None
        return f"{account.id} can't commit to {top}: it is not in a zone {account.id} can write"

    reason = guard.account_block(command, cwd, account.id, can_write, vault)
    if reason is not None:
        return guard.BLOCK, f"BLOCKED: {reason}."
    return _review_guard(command, cwd, vault, table, strict=True)


def _projects_root(vault: Path | None, table: access.AccessTable | None, host: str) -> Path | None:
    """This host's projects_root: the approved table's, else the live
    manifest's when there is no approved table."""
    if table is not None:
        return table.projects_root(host)
    if vault is None:
        raise RuntimeError("no vault, so no projects_root to judge the repo against")
    raw = (Vault(vault).manifest.host(host) or {}).get("projects_root")
    return Path(raw).expanduser() if raw else None


def _review_guard(command: str, cwd: str | None, vault: Path | None, table: access.AccessTable | None,
                  strict: bool) -> tuple[int, str]:
    """`review.command_block` for one Bash command. A failure blocks a
    non-personal account (it raises to `git_guard`) and allows the personal
    account with a line on stderr."""
    from erudition import guard, review

    try:
        reason = review.command_block(command, cwd, vault, _policy_of(vault, table, strict), strict)
    except Exception as exc:  # noqa: BLE001
        if strict:
            raise
        err(f"erudition hook git-guard: the review policy check failed (allowing): {type(exc).__name__}: {exc}")
        return guard.ALLOW, ""
    return (guard.ALLOW, "") if reason is None else (guard.BLOCK, f"BLOCKED: {reason}.")


def _policy_of(vault: Path | None, table: access.AccessTable | None, strict: bool):
    from erudition import review

    def policy_of(target: review.Target) -> str:
        root = _projects_root(vault, table, host_key()) if vault is not None else None
        return review.policy(vault, table, root, target, strict)

    return policy_of


def _merge_tool_guard(hook_input: dict, tool: str) -> tuple[int, str]:
    """git-guard on an MCP merge tool: blocked in a repo that needs a
    reviewer. One it can't place, or a failure, blocks a non-personal
    account and allows the personal account."""
    from erudition import guard, review

    try:
        vault, lock, account = hook_account.account_of(hook_input, quiet=True)
    except Exception as exc:  # noqa: BLE001
        return guard.BLOCK, f"BLOCKED: git-guard couldn't check this merge ({scoped_error(exc, None, 'git-guard')})."
    table = lock if isinstance(lock, access.AccessTable) else None
    strict = account.kind != "personal"
    cwd = hook_input.get("cwd")
    try:
        targets = review.tool_target(tool, hook_input.get("tool_input"), cwd if isinstance(cwd, str) else None)
        reason = review.judged(targets, _policy_of(vault, table, strict), strict)
        return (guard.ALLOW, "") if reason is None else (guard.BLOCK, f"BLOCKED: {reason}.")
    except Exception as exc:  # noqa: BLE001
        if strict:
            return guard.BLOCK, f"BLOCKED: git-guard couldn't check this merge ({scoped_error(exc, None, 'git-guard')})."
        err(f"erudition hook git-guard: the review policy check failed (allowing): {type(exc).__name__}: {exc}")
        return guard.ALLOW, ""
