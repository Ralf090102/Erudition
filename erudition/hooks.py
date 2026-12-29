"""Optional Claude Code hook integration.

MCP itself has no session-lifecycle hooks: its "lifecycle" is only the
client-server connection handshake, nothing for "a session started" or "the
user submitted a prompt." What competitors like ncz-os/mnemos actually ship
under that name is Claude Code's own separate hook system (SessionStart,
Stop), wired up as a companion to their MCP server, not a capability of MCP
itself. This module is Erudition's equivalent, dispatched by
`erudition hook <subcommand>`:

- `session-start` (the vault's own settings): merge what was fetched before
  and leave the fetch to `catch-up`, render CURRENT.md / Dashboard.md /
  Installed.md, inject CURRENT.md, and with the transcript
  digest on, launch its backfill and add nudge lines. In a T3 Code thread
  this hook, `repo-start` and the scoped one also have the agent open the
  thread's page (erudition/threadpage.py).
- `stop` (vault): mirror memory, lint, re-render the Dashboard, scan new
  automated Daily lines, commit and push. Stop, not SessionEnd, carries the
  memory mirror because it fires after every turn.
- `catch-up` (in no settings: a session's start launches it): fetch what other
  machines pushed and merge it behind the start (erudition/catchup.py).
- `repo-start`, `repo-stop` (user level, personal account, every repo but the
  vault): the same for the vault when a session starts, sync it after each
  turn (erudition/syncing.py). `repo-start` and the scoped `session-start` also
  name the inputs the project's note declares for every session.
- `prompt` (UserPromptSubmit, user level): say once what came in from other
  machines since the session began, and name the inputs the project's note
  declares for a word of the prompt, each once a session
  (erudition/hook_inputs.py).
- `session-end` (user level, every repo): launch the digest for the session
  that just ended.
- `thread-filter` (PostToolUse, scoped only): cut what an account that isn't
  personal reads of T3 Code's threads (erudition/threads.py).
- `git-guard`, `ticket-gate` (PreToolUse): block destructive git commands
  and code edits in unplanned versions.

Every session hook is a no-op under ERU_AUTOMATION=1 (the digest's own
`claude -p` child); the PreToolUse guards and the thread filter stay on.

With `--scope <name>` (or the account named in the environment) a hook
runs as that account, from its Claude config folder: session-start injects
a short brief about the repo's project instead of CURRENT.md, stop lints
only the notes it may write and mirrors no memory, session-end digests the
account's own transcripts, the ticket gate is off. The account's table comes
from the approved System/access.lock. Status lines are fixed strings
(SCOPE_STATUS); details go to stderr only.

The account decides first (access.current_account): in an account's Claude
config folder an unscoped hook, or one for another account, does nothing, since
Claude Code also runs a repo's project hooks (the vault's own, unscoped)
in a work session opened in the vault.

This module dispatches; each hook's steps are in `hook_start`, `hook_stop`,
`hook_digest`, `hook_repo`, `hook_inputs`, `hook_guard` and `catchup`, and what
they share in `hook_account`.

This is deliberately Claude-Code-specific and optional, layered on top of
the core MCP server, not a change to the client-agnostic MCP surface. See
the README's "Optional: Claude Code hook integration" section for the
ready-to-copy settings.json snippet.
"""

from __future__ import annotations

import importlib
import json
import os
import sys

from erudition import access, hook_account
from erudition.hook_account import err, scoped_error


def _read_stdin() -> str:
    """The hook JSON Claude Code sends on stdin, or "" when there is none
    (a terminal, a closed pipe, or pytest's stdin, which raises on read).
    """
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return ""
        return sys.stdin.read()
    except (OSError, ValueError):
        return ""


def _parse_hook_input(stdin_text: str) -> dict:
    try:
        data = json.loads(stdin_text) if stdin_text.strip() else {}
    except (ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _scope_from_argv(argv: list[str]) -> tuple[list[str], str | None]:
    """argv without `--scope <name>`, and the account asked for: the flag,
    else ERUDITION_SCOPE, else None (personal)."""
    rest, name = [], None
    args = iter(argv)
    for arg in args:
        if arg.startswith("--scope="):
            name = arg.split("=", 1)[1]
        elif arg != "--scope" or (value := next(args, None)) is None:
            rest.append(arg)
        else:
            name = value
    return rest, (name or os.environ.get("ERUDITION_SCOPE") or "").strip() or None


def _run_thread_filter(requested: str | None, stdin_text: str) -> int:
    """Print what replaces a T3 Code tool's answer, or `{}` to leave it.
    Claude Code lets the raw answer through when this hook fails, so every
    failure prints the fixed note instead."""
    from erudition import threads

    hook_input = _parse_hook_input(stdin_text)
    account, vault = None, None
    try:
        account = hook_account.active_scope(requested, hook_input, "thread-filter")
        if account is None:
            print(json.dumps({}))
            return 0
        vault = hook_account.access_vault()
        lock = access.load_lock(vault)
        if not isinstance(lock, access.AccessTable):
            raise access.ScopeError(access.NOT_APPROVED)
        answer = threads.filter_answer(access.AccountView(account, lock, vault), hook_input)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        err(f"erudition hook thread-filter: {scoped_error(exc, account or requested, 'thread-filter', vault)}")
        answer = threads.in_form_of(hook_input.get("tool_response"), threads.HIDDEN)
    output = {"hookEventName": "PostToolUse", "updatedMCPToolOutput": answer}
    print(json.dumps({} if answer is None else {"hookSpecificOutput": output}))
    return 0


def _git_guard(hook_input: dict) -> tuple[int, str]:
    from erudition import hook_guard

    return hook_guard.git_guard(hook_input)


def _ticket_gate(hook_input: dict) -> tuple[int, str]:
    from erudition import gate

    return gate.check(hook_input)


_PRE_TOOL_USE_HOOKS = {"git-guard": _git_guard, "ticket-gate": _ticket_gate}


_SESSION_HOOKS: dict[str | None, tuple[str, str, str]] = {
    "session-start": ("hook_start", "session_start", "scope_session_start"),
    "stop": ("hook_stop", "personal_stop", "scope_stop"),
    "session-end": ("hook_digest", "session_end", "scope_session_end"),
    "repo-start": ("hook_repo", "repo_start", "scope_repo_hook"),
    "repo-stop": ("hook_repo", "repo_stop", "scope_repo_hook"),
    "prompt": ("hook_inputs", "prompt", "scope_prompt"),
    "catch-up": ("catchup", "catch_up", "scope_catch_up"),
}
"""The module of each, and its functions for the personal account and for another one."""


def _run_session_hook(subcommand: str | None, account: str | None, hook_input: dict) -> dict | None:
    """What the session hook answers for the personal account, or as
    `account`; an unknown hook does nothing. Each loads its own steps alone:
    `prompt` runs at every message."""
    if subcommand not in _SESSION_HOOKS:
        return None
    module, personal, scoped = _SESSION_HOOKS[subcommand]
    steps = importlib.import_module(f"erudition.{module}")
    return getattr(steps, scoped)(account, hook_input) if account else getattr(steps, personal)(hook_input)


def _run_pre_tool_use(subcommand: str, stdin_text: str, account: str | None = None) -> int:
    """PreToolUse hooks speak in exit codes: 0 allows the tool call, 2 blocks
    it and shows stderr to Claude. Their own failures allow: a broken
    guard must never stop work. Only `git-guard` blocks when it fails for an
    account that isn't the personal one, since nothing else keeps that one to
    what it may do: the `account` that its command names, else the one whose
    session it is.
    """
    hook_input = _parse_hook_input(stdin_text)
    try:
        exit_code, message = _PRE_TOOL_USE_HOOKS[subcommand](hook_input)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        if subcommand == "git-guard" and account in (None, access.PERSONAL):
            found = hook_account.account_after_a_failure(hook_input)
            account = "this account" if found.kind == "foreign" else found.id
        if account not in (None, access.PERSONAL):
            err(f"BLOCKED: {subcommand} doesn't work ({type(exc).__name__}), so {account} can't run commands. The user has to close every "
                "session and run uv tool install --force --no-cache erudition-mcp, then erudition upgrade.")
            return 2
        said = f"erudition hook {subcommand} failed (allowing): {exc}"
        err(said)
        if subcommand == "git-guard":
            # platform: Claude Code shows the person this one alone, and no stderr of a hook that allows
            print(json.dumps({"systemMessage": said}))
        return 0
    if message:
        err(message)
    return exit_code


def _tell_page(requested: str | None, hook_input: dict) -> None:
    """A session starts in a T3 Code thread: tell the page's server whose it
    is, before anything that can fail or refuse, so no other account's tab
    stays logged in beside it. A session of an account nobody approved ends
    them all. Costs nothing when no server runs, and never raises."""
    if not os.environ.get("T3CODE_THREAD_ID"):
        return
    try:
        from erudition import threadpage, ui

        thread = threadpage.own_thread()
        vault, _, account = hook_account.account_of(hook_input, quiet=True)
        if thread is None or vault is None:
            return
        names = {"personal": requested or access.PERSONAL, "account": account.id}
        ui.tell_bound(vault, names.get(account.kind, NOBODY), thread)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        err(f"the thread's page was not told ({type(exc).__name__})")


NOBODY = "(not approved)"


def run_hook_cli(argv: list[str], stdin_text: str | None = None) -> int:
    """Dispatch `erudition hook <subcommand>`, print the resulting JSON
    envelope to stdout, and always return 0 — a hook that fails to run
    should never block a session or a turn.

    argv is the subcommand tail, e.g. ["hook", "session-start"].

    The guards and the thread filter run even in automation runs. Every other hook does nothing
    in the digest's own `claude -p` child (ERU_AUTOMATION=1): no render,
    sync, pull or commit, whatever settings level installed the hook.

    stdin_text is the hook JSON Claude Code sends (session_id,
    transcript_path, cwd, …); None means read it from stdin.

    A hook run as a scope (`active_scope`) runs its scoped half
    (`_run_session_hook`); an unknown scope prints the error to stderr and
    nothing to stdout, and the ticket gate allows.

    Hooks resolve config themselves (with $CLAUDE_PROJECT_DIR) instead of
    importing erudition.server, whose import-time config can't see the
    project folder. SystemExit is still caught alongside Exception: the
    "always returns 0" contract is unconditional, not just for the failure
    modes this function already knows about by name. The failure is printed
    to stderr rather than silently vanishing: a silent memory-sync failure
    once ran unnoticed for weeks. A scoped hook's failure shows only what
    `scoped_error` allows.
    """
    argv, requested = _scope_from_argv(argv)
    subcommand = argv[1] if len(argv) > 1 else None
    if subcommand not in (*_PRE_TOOL_USE_HOOKS, "thread-filter") and os.environ.get("ERU_AUTOMATION") == "1":
        print(json.dumps({}))
        return 0
    if stdin_text is None:
        stdin_text = _read_stdin()
    if subcommand == "git-guard":
        return _run_pre_tool_use(subcommand, stdin_text, requested)
    if subcommand == "thread-filter":
        return _run_thread_filter(requested, stdin_text)
    hook_input = _parse_hook_input(stdin_text)
    if subcommand in ("session-start", "repo-start"):
        _tell_page(requested, hook_input)
    try:
        account = hook_account.active_scope(requested, hook_input, subcommand or "<none>")
    except access.AccessRefused as exc:
        if subcommand in _PRE_TOOL_USE_HOOKS:
            return 0
        why = f" ({exc.detail})" if exc.detail != str(exc) else ""
        err(f"erudition hook {subcommand}: {exc}{why}")
        print(json.dumps({}))
        return 0
    if subcommand in _PRE_TOOL_USE_HOOKS:
        return 0 if account else _run_pre_tool_use(subcommand, stdin_text)
    payload: dict | None = None
    try:
        payload = _run_session_hook(subcommand, account, hook_input)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        if account and isinstance(exc, access.ScopeError):
            err(f"erudition hook {subcommand}: {exc}")
            return 0
        shown = scoped_error(exc, account, subcommand or "hook") if account else exc
        err(f"erudition hook {subcommand or '<none>'} failed: {shown}")
    print(json.dumps(payload or {}))
    return 0
