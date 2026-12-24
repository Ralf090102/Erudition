"""`git-guard`: the destructive-command check for every session, then what an
account may commit to and which repos need a reviewer.

The destructive-command check fails open. The other two refuse a non-personal
account's command when they can't judge it, and allow the personal account's;
when nothing says which account it is, they refuse every command.

All three judge the raw text first, as 0.20.0 did, and then the commands a
shell would find in it. One limit of about a second holds for a non-personal
account's judgement, and for the second reading of the personal account's.
Only a question without an answer ends the personal account's first."""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from contextvars import copy_context
from functools import partial
from pathlib import Path, PureWindowsPath
from typing import TYPE_CHECKING

from erudition import access, git_utils, hook_account
from erudition.hook_account import err, scoped_error
from erudition.manifest import host_key
from erudition.vault import Vault

if TYPE_CHECKING:
    from erudition.guard import Answers

SECONDS = 0.6
"""Of processor time and of waiting for answers, so a busy machine refuses nothing."""
LONGEST = 3.0
"""By the clock, for a question that never ends."""
WAITS = 3.0
"""For one question of the personal account's first reading, which may reckon as long as it did in 0.20.0."""
HELD = 1.0
"""For a file that another program holds, so that both the manifest and the note interface leave time to judge."""
ANSWERS = 2.0
"""For the machine that a network share is on to say anything, which Windows may wait a minute for."""
TOO_MUCH = "this command is too much to judge at once: split it into separate commands"
TOO_SLOW = "this command isn't judged, as git or the disk took too long to answer: run it again"

ANY_FAILURE = (Exception, SystemExit)
"""How a rule may fail: one that ends the program has judged nothing either."""

Verdict = tuple[int, str]


class TooMuchError(Exception):
    """A command that takes longer to judge than a judgement may."""


def _in_time(judge: Callable[[], Verdict], answers: Answers, waits_only: bool = False) -> Verdict:
    """What `judge` answers, or TooMuchError when its time is over, which
    with `waits_only` is the time that one question may wait. It works
    in a thread of its own, which is left behind then and ends with the
    process: no rule has to look at the time, whatever it is doing. A git that
    it waits for would outlive the process, so that is ended."""
    said: queue.SimpleQueue[Verdict | BaseException] = queue.SimpleQueue()

    def work() -> None:
        try:
            said.put(judge())
        except BaseException as exc:  # noqa: BLE001
            said.put(exc)

    def spent() -> float:
        return time.process_time() + answers.waited

    def over() -> str | None:
        if waits_only:
            return TOO_SLOW if time.monotonic() - answers.since > WAITS else None
        return TOO_MUCH if spent() >= ends else TOO_SLOW if time.monotonic() >= latest else None

    ends, latest = spent() + SECONDS, time.monotonic() + LONGEST
    working = threading.Thread(target=copy_context().run, args=(work,), name="git-guard", daemon=True)
    working.start()
    while (why := over()) is None:
        try:
            verdict = said.get(timeout=0.02)
        except queue.Empty:
            continue
        if isinstance(verdict, BaseException):
            raise verdict
        return verdict
    answers.over = True
    _end_what_it_waits_for(working)
    raise TooMuchError(why)


def _end_what_it_waits_for(working: threading.Thread) -> None:
    """Ends the program that a thread runs with `subprocess.run`, whichever module called it, and each that comes after
    it. Two seconds for each, as a busy machine may take one to start it, are enough for all but a program the system
    itself can't end."""
    latest, ended = time.monotonic() + 2, None
    while working.is_alive() and time.monotonic() < latest:
        frame = sys._current_frames().get(working.ident or 0)
        while frame and frame.f_code is not subprocess.run.__code__:
            frame = frame.f_back
        if frame is None and ended is None:
            return
        if process := frame and frame.f_locals.get("process"):
            from erudition import summarise

            summarise._kill_tree(process)
            if process is not ended:
                latest, ended = time.monotonic() + 2, process
        working.join(0.02)


def wait_for_its_share(folder: Path) -> None:
    """Returns once the network share that `folder` is on has answered, if it is on one, and raises when it doesn't in
    time."""
    if not its_share_answers(folder):
        raise TooMuchError(TOO_SLOW)


def its_share_answers(folder: Path | str) -> bool:
    """False when `folder` is on a network share that says nothing in time. A judgement asks each share once."""
    from erudition import guard

    return not guard._elsewhere(f"{folder}") or guard.asked(_answers, PureWindowsPath(f"{folder}").drive)


def _answers(share: str) -> bool:
    asking = threading.Thread(target=lambda: os.path.lexists(share), daemon=True)
    asking.start()
    asking.join(ANSWERS)
    return not asking.is_alive()


def git_guard(hook_input: dict) -> Verdict:
    """The destructive-command check (fails open), then, for a non-personal
    account, the repo and access checks (fail closed). A call with no
    readable command says so, and is blocked for a non-personal account, and
    so is one that takes too long to judge."""
    from erudition import guard, review

    tool = hook_input.get("tool_name")
    if isinstance(tool, str) and review.is_merge_tool(tool):
        return _merge_tool_guard(hook_input, tool)
    check: Callable[[], Verdict] | None = partial(guard.check, hook_input, composed=True)
    try:
        code, message = guard.check(hook_input)
    except ANY_FAILURE as exc:  # noqa: BLE001
        err(f"erudition hook git-guard failed (allowing): {exc}")
        code, message, check = guard.ALLOW, "", None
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
        with guard.judging() as answers:
            return _account_guard(hook_input, command, check, answers)
    except TooMuchError as exc:
        return guard.BLOCK, f"BLOCKED: {exc}."
    except ANY_FAILURE as exc:  # noqa: BLE001
        return guard.BLOCK, f"BLOCKED: git-guard couldn't check this command ({scoped_error(exc, None, 'git-guard')})."


def _account_guard(hook_input: dict, command: str | None, check: Callable[[], Verdict] | None,
                   answers: Answers) -> Verdict:
    """The review policy for every account; before it, for a non-personal
    account, `guard.account_block`. Both again on the composed commands when
    the raw text shows nothing, after `check`. A failure blocks a
    non-personal account (it raises to `git_guard`) and allows the personal
    account with one line, on stderr and in `systemMessage`: Claude Code shows
    the person only that one."""
    from erudition import guard, review, shellread

    vault, lock, account = hook_account.account_of(hook_input, quiet=True)
    table = lock if isinstance(lock, access.AccessTable) else None
    cwd = hook_input.get("cwd")
    cwd = cwd if isinstance(cwd, str) else None
    strict = account.kind != "personal"
    if command is None:
        return (guard.BLOCK, "BLOCKED: git-guard couldn't read this command.") if strict else (guard.ALLOW, "")
    host = host_key()

    def can_write(repo: Path) -> str | None:
        from erudition import denyrules

        wait_for_its_share(repo)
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
        with denyrules.waiting_at_most(HELD):
            zone = denyrules.folder_zone(table, root / top, root, vault)
        spec = table.accounts.get(account.id)
        if zone is None or (zone != access.PERSONAL and spec is not None and spec.allows(zone, "write")):
            return None
        return f"{account.id} can't commit to {top}: it is not in a zone {account.id} can write"

    policy_of, reader = _policy_of(vault, table, strict), guard.reader_of(hook_input)

    def judged(composed: bool) -> Verdict:
        if composed and check and (verdict := check())[0] != guard.ALLOW:
            return verdict
        for text, as_read in guard.to_judge(command, composed, reader):
            reason = guard.account_block(text, cwd, account.id, can_write, vault, as_read, reader) if strict else None
            if reason := reason or review.command_block(text, cwd, vault, policy_of, strict, as_read, reader):
                return guard.BLOCK, f"BLOCKED: {reason}."
        named = next(filter(None, map(guard.unread, reader.scripts(command))), None) if composed and reader is not shellread and not strict else None
        return guard.ALLOW, f"the command runs, though code in it can't be read, which names {named}" if named else ""

    def both() -> Verdict:
        return verdict if (verdict := judged(False))[0] != guard.ALLOW else judged(True)

    if strict:
        return _in_time(both, answers)
    failed: list[str] = []
    for composed, what in ((False, "the review policy check failed"), (True, "the command as a shell reads it isn't judged")):
        try:
            if (verdict := _in_time(partial(judged, composed), answers, waits_only=not composed))[0] != guard.ALLOW:
                return verdict
            failed += filter(None, verdict[1:])
        except ANY_FAILURE as exc:  # noqa: BLE001
            failed.append(f"{what} (allowing): {type(exc).__name__}: {exc}")
    if failed:
        err(line := f"erudition hook git-guard: {failed[0]}")
        print(json.dumps({"systemMessage": line}))
    return guard.ALLOW, ""


def _projects_root(vault: Path | None, table: access.AccessTable | None, host: str) -> Path | None:
    """This host's projects_root: the approved table's, else the live
    manifest's when there is no approved table."""
    if table is not None:
        return table.projects_root(host)
    if vault is None:
        raise RuntimeError("no vault, so no projects_root to judge the repo against")
    raw = (Vault(vault).manifest.host(host) or {}).get("projects_root")
    return Path(raw).expanduser() if raw else None


def _policy_of(vault: Path | None, table: access.AccessTable | None, strict: bool):
    from erudition import review

    def policy_of(target: review.Target) -> str:
        from erudition import denyrules

        root = _projects_root(vault, table, host_key()) if vault is not None else None
        with denyrules.waiting_at_most(HELD):
            return review.policy(vault, table, root, target, strict)

    return policy_of


def _merge_tool_guard(hook_input: dict, tool: str) -> tuple[int, str]:
    """git-guard on an MCP merge tool: blocked in a repo that needs a
    reviewer. One it can't place, or a failure, blocks a non-personal
    account and allows the personal account."""
    from erudition import guard, review

    try:
        vault, lock, account = hook_account.account_of(hook_input, quiet=True)
    except ANY_FAILURE as exc:  # noqa: BLE001
        return guard.BLOCK, f"BLOCKED: git-guard couldn't check this merge ({scoped_error(exc, None, 'git-guard')})."
    table = lock if isinstance(lock, access.AccessTable) else None
    strict = account.kind != "personal"
    cwd = hook_input.get("cwd")
    try:
        targets = review.tool_target(tool, hook_input.get("tool_input"), cwd if isinstance(cwd, str) else None)
        reason = review.judged(targets, _policy_of(vault, table, strict), strict)
        return (guard.ALLOW, "") if reason is None else (guard.BLOCK, f"BLOCKED: {reason}.")
    except ANY_FAILURE as exc:  # noqa: BLE001
        if strict:
            return guard.BLOCK, f"BLOCKED: git-guard couldn't check this merge ({scoped_error(exc, None, 'git-guard')})."
        err(f"erudition hook git-guard: the review policy check failed (allowing): {type(exc).__name__}: {exc}")
        return guard.ALLOW, ""
