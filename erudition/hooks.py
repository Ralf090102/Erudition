"""Optional Claude Code hook integration.

MCP itself has no session-lifecycle hooks: its "lifecycle" is only the
client-server connection handshake, nothing for "a session started" or "the
user submitted a prompt." What competitors like ncz-os/mnemos actually ship
under that name is Claude Code's own separate hook system (SessionStart,
Stop), wired up as a companion to their MCP server, not a capability of MCP
itself. This module is Erudition's equivalent, dispatched by
`erudition hook <subcommand>`:

- `session-start` (the vault's own settings): pull, render CURRENT.md /
  Dashboard.md / Installed.md, inject CURRENT.md, and with the transcript
  digest on, launch its backfill and add nudge lines. In a T3 Code thread
  this hook, `repo-start` and the scoped one also have the agent open the
  thread's page (erudition/threadpage.py).
- `stop` (vault): mirror memory, lint, re-render the Dashboard, scan new
  automated Daily lines, commit and push. Stop, not SessionEnd, carries the
  memory mirror because it fires after every turn.
- `repo-start`, `repo-stop` (user level, personal account, every repo but the
  vault): pull the vault when a session starts, sync it after each turn
  (erudition/syncing.py).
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

This is deliberately Claude-Code-specific and optional, layered on top of
the core MCP server, not a change to the client-agnostic MCP surface. See
the README's "Optional: Claude Code hook integration" section for the
ready-to-copy settings.json snippet.
"""

from __future__ import annotations

import contextlib
import dataclasses
import datetime
import io
import json
import os
import re
import sys
from pathlib import Path

import erudition
from erudition import access, git_utils, syncing
from erudition.config import configured_vault_path, load_config
from erudition.interface import InterfaceError, load_interface
from erudition.manifest import ManifestError, host_key, load_manifest
from erudition.syncing import _access_hold, _daily_problems


def _err(line: object) -> None:
    print(line, file=sys.stderr)


def _session_context(content: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": content}}


def session_start_payload(vault_path: Path, session_start_note: str, lines: list[str] | None = None) -> dict:
    """Build the SessionStart hook envelope: injects session_start_note's
    content as additionalContext so an agent doesn't have to manually read
    it (e.g. CURRENT.md) at the start of every session. Extra lines
    (status and ⚠️ warnings, one each) are appended after it, so the agent
    sees them too.

    A missing note returns an empty envelope rather than an error — a
    session should never fail to start because a checkpoint note doesn't
    exist yet (e.g. a brand-new vault). Extra lines still go out on their own.
    A note that is there and can't be read adds a ⚠️ line naming it.
    """
    note_path = vault_path / session_start_note
    lines = list(lines or [])
    content = ""
    try:
        content = note_path.read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError):
        pass
    except OSError as exc:
        lines.append(f"⚠️ {note_path}: {exc}")
    if lines:
        if content and not content.endswith("\n"):
            content += "\n"
        content += "".join(f"\n{line}" for line in lines) + "\n"
    return _session_context(content) if content else {}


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


def _hook_config():
    """Config as a hook sees it: Claude Code's $CLAUDE_PROJECT_DIR is the
    vault unless ERUDITION_VAULT_PATH says otherwise, so a vault's own
    settings.json needs no env block.
    """
    return load_config(project_dir=os.environ.get("CLAUDE_PROJECT_DIR") or None)


def _access_vault() -> Path:
    """The vault whose approved lock decides which account a hook runs as.

    The configured vault (config.configured_vault_path), the one the scoped
    hooks and the MCP server then run on; $CLAUDE_PROJECT_DIR only when no
    vault is configured at all. A work account's hooks are user-level and
    fire in every repo, where the project folder is the repo, which a session
    can write. So a personal session in a second vault is judged by the
    configured vault's lock too. Raises when the configured vault is missing.
    """
    vault = configured_vault_path()
    return vault if vault is not None else _hook_config().vault_path


def _manifest(config):
    return load_manifest(config.vault_path, config.manifest_path)


def _load_interface(config):
    """The vault's note interface, or None when it declares none. Raises
    ManifestError / InterfaceError for the caller to report."""
    return load_interface(config.vault_path, _manifest(config))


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
    from erudition.bootstrap import not_a_vault

    configured = configured_vault_path()
    project = os.environ.get("CLAUDE_PROJECT_DIR") or hook_input.get("cwd")
    own = Path(project).resolve() if project and not not_a_vault(Path(project), config.manifest_path) else None
    if configured is not None and (config.local_memory_dir or (project and _inside(project, configured))):
        return configured
    return own or (configured if config.memory_mirror == "everywhere" else None)


def _mirror_refusal(config, target: Path) -> str | None:
    """Why the memory mirror must not write to `target`: it lies inside a
    non-personal account's Claude config folder (from the live `[accounts]`
    or the approved lock), or inside a CLAUDE_CONFIG_DIR
    other than the personal one; or neither the manifest nor the lock can say
    which folders those are. None when the target is fine."""
    tables: list[access.AccessTable] = []
    unknown = None
    try:
        tables.append(_manifest(config).access)
    except ManifestError as exc:
        _err(f"scope config folders unknown: {exc}")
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


SYNC_WAIT_SECONDS = 30


def _one_at_a_time(vault: Path, step, *args) -> list[str]:
    """`step(*args)`'s lines, run while no other sync touches the vault."""
    try:
        with syncing.lock(vault, SYNC_WAIT_SECONDS):
            return step(*args)
    except OSError as exc:
        return [f"⚠️ git sync skipped: {exc}"]


def _git_sync_at_stop(config, say) -> None:
    """After the memory sync: commit and push the turn's changes when the
    vault's manifest turns git sync on. A scan hit, or a scan that can't
    run, skips the commit. Every warning goes to `say`.
    """
    try:
        manifest = _manifest(config)
    except ManifestError as exc:
        say(f"git sync skipped: {exc}")
        return
    if not (manifest.git_sync_enabled and git_utils.is_git_repo(config.vault_path)):
        return
    for line in _one_at_a_time(config.vault_path, _commit_and_push, config, manifest):
        say(line)


def _commit_and_push(config, manifest) -> list[str]:
    try:
        problems = _daily_problems(config, manifest)
    except Exception as exc:  # noqa: BLE001
        return [f"⚠️ Daily scan could not run ({exc}); not committed. The next Stop retries."]
    held = [f"⚠️ {problem}; not committed. Fix the line, the next Stop commits it." for problem in problems]
    return held or git_utils.sync_at_stop(config.vault_path)


def _lint_at_stop(config) -> str | None:
    """Lint the vault when it changed; a message for new findings in changed
    files, else None."""
    from erudition import lint

    interface = _load_interface(config)
    return lint.stop_check(config.vault_path, interface) if interface else None


def _dashboard_at_stop(config) -> None:
    """Re-render the Dashboard when a note changed since the last render."""
    from erudition import render

    interface = _load_interface(config)
    if interface is not None and render.dashboard_is_stale(config.vault_path, interface):
        render.write_dashboard(config.vault_path, interface, _manifest(config), host_key())


def _personal_stop(hook_input: dict) -> dict:
    """A personal Stop: mirror memory, lint, re-render the Dashboard, refresh
    the deny rules, commit and push. Never raises. Every failure is a line
    on stderr and in `systemMessage`, which is what the user sees: Claude
    Code hides the stderr of a hook that exits 0."""
    lines: list[str] = []

    def say(line: str) -> None:
        _err(line)
        lines.append(line)

    def attempt(label: str, step, *args):
        try:
            return step(*args)
        except Exception as exc:  # noqa: BLE001
            say(f"{label}: {exc}")

    try:
        config = _hook_config()
        synced = attempt("memory sync failed", _sync_vault_memory, config, hook_input)
        if synced and not synced[0]:
            say(synced[1])
        message = attempt("lint skipped", _lint_at_stop, config)
        if message:
            lines.append(message)
        attempt("dashboard render skipped", _dashboard_at_stop, config)
        _refresh_deny_rules(config.vault_path, say=say)
        _git_sync_at_stop(config, say)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        say(f"erudition hook stop failed: {exc}")
    return {"systemMessage": "\n".join(lines)} if lines else {}


def _render_session_note(config, lines: list[str]) -> str:
    """The note SessionStart injects. With a note interface: render
    CURRENT.md and inject it; if the render fails, the last render with a
    warning, else the threads file alone. Without one: session_start_note,
    as before. Warnings are appended to `lines`."""
    interface = None
    try:
        interface = _load_interface(config)
    except Exception as exc:  # noqa: BLE001
        lines.append(f"⚠️ {exc}")
    if interface is None:
        return config.session_start_note

    from erudition import render

    target = interface.render.current
    try:
        manifest = _manifest(config)
        model = render.build_model(config.vault_path, interface, manifest)
        render.write_current(config.vault_path, interface, manifest, host_key(), model)
    except Exception as exc:  # noqa: BLE001
        if (config.vault_path / target).is_file():
            lines.append(f"⚠️ {target} render failed ({exc}); this is the last render.")
            return target
        lines.append(f"⚠️ {target} render failed ({exc}); showing open threads only.")
        return interface.folders.threads
    try:
        render.write_dashboard(config.vault_path, interface, manifest, host_key(), model)
    except Exception as exc:  # noqa: BLE001
        lines.append(f"⚠️ {interface.render.dashboard} render failed ({exc}).")
    try:
        from erudition.installed import write_installed

        write_installed(config.vault_path, interface, manifest, host_key())
    except Exception as exc:  # noqa: BLE001
        lines.append(f"⚠️ {interface.render.installed} render failed ({exc}).")
    return target


def _status_lines(config, manifest, scoped: bool) -> list[str]:
    """The git sync result, then the version pin and unknown host warnings.
    The pull runs first, so the note injected after it is the pulled one.
    Only a manifest that lists hosts can be missing this one: a vault with
    no [hosts.*] doesn't nag every session. A scoped session gets the fixed
    SCOPE_STATUS strings instead of the details."""
    lines = []
    if manifest.git_sync_enabled and git_utils.is_git_repo(config.vault_path):
        pulled = _one_at_a_time(config.vault_path, git_utils.sync_at_session_start, config.vault_path)
        lines.extend(_scope_sync_status(pulled) if scoped else pulled)
    installed, pinned = erudition.__version__, manifest.erudition_version
    if pinned and pinned != installed:
        from erudition.doctor import upgrade_fix

        lines.append(
            scope_status("version", installed=installed, pin=pinned)
            if scoped
            else f"⚠️ Erudition {installed} is installed but this vault pins {pinned}: {upgrade_fix(pinned)}"
        )
    key, section = manifest.current_host()
    if manifest.hosts and section is None:
        lines.append(
            scope_status("host", host=key)
            if scoped
            else f"⚠️ Host {key} is not in {config.manifest_path}: run erudition bootstrap"
        )
    return lines


def _session_lines(config) -> list[str]:
    """Lines to append after the session-start note, from the vault's
    manifest: `_status_lines`, then the doctor line. Never raises: a broken
    manifest becomes a warning itself.
    """
    try:
        manifest = _manifest(config)
    except ManifestError as exc:
        return [f"⚠️ {exc}"]
    lines = _status_lines(config, manifest, scoped=False)
    line = _doctor_line_for(config.vault_path, None, quiet_when_missing=not manifest.hosts)
    return lines + [line] if line else lines


def _inside(child: str, parent: Path) -> bool:
    try:
        return Path(child).resolve().is_relative_to(Path(parent).resolve())
    except (OSError, ValueError):
        return False


def _launch(argv: list[str], vault: Path, env: dict[str, str] | None = None) -> None:
    """Start a detached digest. A module attribute so tests can swap it."""
    from erudition.launch import launch_detached

    launch_detached(argv, vault, env)


def _digest_session(hook_input: dict, config, manifest, account: str | None = None) -> None:
    """Launch the digest for the session that just ended, then the backfill,
    detached. For `account`, from its own transcripts folder; the digest
    (and the summarizer it starts) then runs without CLAUDE_CONFIG_DIR, on
    the personal login."""
    if not manifest.automation.enabled:
        return
    cwd = hook_input.get("cwd") or ""
    if cwd and _inside(cwd, config.vault_path):
        return
    session_id = hook_input.get("session_id")
    if not session_id:
        _err("erudition hook session-end: no session_id in the hook input; nothing digested")
        return
    from erudition.launch import digest_command

    transcript = hook_input.get("transcript_path")
    args = ["--session", str(session_id), *(["--transcript", str(transcript)] if transcript else []), "--then-backfill"]
    if account:
        env = {key: value for key, value in os.environ.items() if key != "CLAUDE_CONFIG_DIR"}
        _launch(digest_command(*args, "--scope", account), config.vault_path, env)
    else:
        _launch(digest_command(*args), config.vault_path)


def _session_end(hook_input: dict) -> None:
    """Global SessionEnd. Config from the user-level file, never
    $CLAUDE_PROJECT_DIR (this fires in every repo)."""
    config = load_config()
    _digest_session(hook_input, config, _manifest(config))
    _refresh_deny_rules(config.vault_path)


def _in_the_vault(hook_input: dict, vault: Path) -> bool:
    """Whether the session's project is the vault, whose own hooks then sync
    it. The project folder decides, not where the session has since gone:
    Claude Code loads a project's hooks once."""
    project = os.environ.get("CLAUDE_PROJECT_DIR") or hook_input.get("cwd") or os.getcwd()
    return _inside(project, vault)


REPO_SYNC_WAIT_SECONDS = 5


def _repo_start(hook_input: dict) -> dict:
    """A personal session starts in a repo: pull the vault. Says something
    only when the user has to act, or about the thread's page."""
    config = load_config(in_cwd=False)
    if _in_the_vault(hook_input, config.vault_path):
        return {}
    warning = syncing.pull(config, wait=REPO_SYNC_WAIT_SECONDS, back_off=True)
    lines = [f"⚠️ Vault not pulled: {' '.join(warning.split())}"] if warning else []
    lines += _page_line(config.vault_path, hook_input)
    return _session_context("\n".join(lines) + "\n") if lines else {}


def _repo_stop(hook_input: dict) -> dict:
    """A personal session's turn ends in a repo: sync the vault when it has
    something to send. A problem is one line, said when it is new: not while
    the previous sync already ended with it. A sync that is already running
    carries this change, or the next turn does."""
    config = load_config(in_cwd=False)
    vault = config.vault_path
    if _in_the_vault(hook_input, vault) or syncing.nothing_to_send(vault):
        return {}
    previous = syncing.last(vault)
    result = syncing.sync(config, wait=REPO_SYNC_WAIT_SECONDS, back_off=True)
    message = _sync_message(result)
    if message is None or (previous is not None and message == _sync_message(previous)):
        return {}
    return {"systemMessage": message}


_SYNC_TROUBLE = {"failed": "Vault sync failed", "conflict": "Vault sync stopped", "held": "Vault changes not pushed"}


def _sync_message(result: syncing.SyncResult) -> str | None:
    trouble = _SYNC_TROUBLE.get(result.state)
    if trouble is None or result.lines == [syncing.BUSY]:
        return None
    return f"⚠️ {trouble}: {' '.join(result.lines[0].split())}"


def _scope_repo_hook(name: str, hook_input: dict) -> dict:
    """The repo hooks are the personal account's."""
    return {}


def _session_start(hook_input: dict) -> dict:
    """The session-start lines come before the note, since they may pull."""
    config = _hook_config()
    lines = _session_lines(config)
    _refresh_deny_rules(config.vault_path)
    note = _render_session_note(config, lines)
    _automation_at_start(config, lines)
    page = _page_line(config.vault_path, hook_input)
    return session_start_payload(config.vault_path, note, [*lines, *page])


def _page_line(vault: Path, hook_input: dict, account: str = access.PERSONAL) -> list[str]:
    """What a session in a T3 Code thread is told about its page."""
    from erudition import threadpage

    def report(exc: BaseException) -> None:
        _err(f"page not opened: {exc if account == access.PERSONAL else _scoped_error(exc, account, 'session-start', vault)}")

    said = threadpage.at_start(vault, hook_input, account, report)
    return [said] if said else []


def _automation_at_start(config, lines: list[str], today=None) -> None:
    """Vault SessionStart with the digest on: launch the backfill and add
    nudge lines for pending drafts and an empty Log yesterday."""
    try:
        manifest = _manifest(config)
        if not manifest.automation.enabled:
            return
        interface = load_interface(config.vault_path, manifest)
    except Exception as exc:  # noqa: BLE001
        lines.append(f"⚠️ digest skipped: {exc}")
        return
    if interface is None:
        return
    try:
        from erudition.launch import digest_command

        _launch(digest_command("--backfill"), config.vault_path)
    except Exception as exc:  # noqa: BLE001
        lines.append(f"⚠️ digest backfill not started: {exc}")
    try:
        _nudges(config, interface, lines, today or datetime.date.today())
    except Exception as exc:  # noqa: BLE001 - a nudge must never cost the session its context
        lines.append(f"⚠️ digest nudges skipped: {exc}")


def _nudges(config, interface, lines: list[str], today) -> None:
    from erudition import pending, state

    items, errors = pending.list_pending(config.vault_path, interface, 14, today)
    lines.extend(errors)
    if items:
        dates = sorted({item.date for item in items})
        lines.append(
            f"📝 {len(items)} pending Log line{'s' if len(items) != 1 else ''} ({', '.join(dates)}): "
            "review with list_pending / resolve_pending, or in the session-end routine."
        )
    yesterday = today - datetime.timedelta(days=1)
    if yesterday.weekday() >= 5:
        return

    def active(entry) -> bool:
        seen = state._parse(entry.get("last_seen")) if isinstance(entry, dict) else None
        return seen is not None and seen.astimezone().date() == yesterday

    sessions = state.load(config.vault_path)["sessions"].values()
    if any(map(active, sessions)) and not _has_log_lines(config.vault_path / interface.daily_path(yesterday)):
        lines.append("📝 Yesterday's Log is empty.")


def _has_log_lines(path: Path) -> bool:
    """Whether a Daily's `## Log` holds a real line (a Daily that isn't
    there holds none). The section ends at the next `#`/`##` heading, as in
    the writers; `###` sub-headings and `#tags` stay inside it."""
    from erudition.dailynote import section

    try:
        lines = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n")
    except (FileNotFoundError, NotADirectoryError):
        return False
    bounds = section(lines, "Log")
    if bounds is None:
        return False
    return any(
        line.strip() not in ("", "-") and not line.lstrip().startswith("###")
        for line in lines[bounds[0] + 1 : bounds[1]]
    )


SCOPE_STATUS = {
    "sync": "Vault sync failed; open a personal session to fix it.",
    "conflict": "Vault has unresolved conflicts; open a personal session.",
    "version": "Erudition {installed} differs from the pinned {pin}.",
    "host": "Unknown host {host} in the manifest.",
    "held": "Vault commit held: a Daily line needs fixing; open a personal session.",
    "access": "stop: access files changed outside the personal account; not committed",
    "upstream": "Vault commit held: the branch has no upstream; open a personal session.",
}
BRIEF_LIMIT = 4000
_BRIEF_ITEM_CHARS = 120
_BRIEF_WHERE_ITEMS = 6
_BRIEF_GOTCHA_CHARS = 200
_BRIEF_GOTCHAS_BYTES = 1000
WHERE_LABEL = "Where to look first"


def scope_status(kind: str, **values: str) -> str:
    """One of the fixed scope-mode status lines."""
    return SCOPE_STATUS[kind].format(**values)


def scope_skips_mirror(view) -> bool:
    """A scoped Stop never mirrors the vault's memory folder."""
    return view is not None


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


def _load_scope(name: str, surface: str):
    """(config, manifest, AccountView) for hook `surface` run as account
    `name`. The vault comes from ERUDITION_VAULT_PATH or the user config,
    never the project folder; the account's table comes from the approved
    lock. Raises ScopeError, logged as a refusal, when the lock doesn't
    approve the account."""
    from erudition import refusals

    config = load_config(in_cwd=False)
    lock = access.load_lock(config.vault_path)
    if not isinstance(lock, access.AccessTable) or name not in lock.accounts:
        problem = lock.kind if isinstance(lock, access.LockProblem) else "not in access.lock"
        refusals.record(
            config.vault_path, account=name, action="use", path="", zone=None, rule=f"lock: {problem}", surface=surface
        )
        raise access.ScopeError(f"{access.NOT_APPROVED} ({name}: {problem})")
    return config, _manifest(config), access.AccountView(name, lock, config.vault_path)


def _scope_sync_status(warnings: list[str]) -> list[str]:
    """Git sync warnings as fixed strings. The raw text, which can list any
    zone's note paths, is not shown to the account."""
    out = []
    for warning in warnings:
        if warning.startswith("⚠️"):
            status = scope_status("conflict" if "onflict" in warning else "sync")
            if status not in out:
                out.append(status)
    return out


def doctor_line(result, account: str | None, now: datetime.datetime | None = None) -> str | None:
    """The one session-start line about doctor's cached `result` (what
    `doctor.read_cached` returned), at most 200 bytes. Only IDs that
    `read_cached` checked against `doctor.CHECK_IDS` and the two marks are
    printed, never a record's detail or fix. None when nothing is wrong
    and the result is fresh."""
    from erudition import doctor

    named = f"erudition doctor --scope {account} from the personal account" if account else "erudition doctor"
    short = "erudition doctor --scope <this scope> from the personal account" if account else "erudition doctor"
    shown: list[str] = []
    if isinstance(result, dict):
        made = datetime.datetime.strptime(result["generated_at"], doctor.CACHE_TIME).replace(
            tzinfo=datetime.timezone.utc
        )
        days = max(((now or datetime.datetime.now(datetime.timezone.utc)) - made).days, 0)
        stale = days > 7
        age = ("today" if days == 0 else f"{days}d ago") + (", stale" if stale else "")
        shown = list(
            dict.fromkeys(
                f"{mark} {record['id']}"
                for status, mark in (("fail", "❌"), ("warn", "⚠️"))
                for record in result["checks"]
                if record["status"] == status
            )
        )
        if not shown and not stale:
            return None

    def build(run: str, count: int) -> str:
        if result == "missing":
            return f"doctor: no result on this host yet → run {run}"
        if result == "unreadable":
            return f"doctor: last result unreadable → rerun {run}"
        if not shown:
            return f"doctor ({age}): no problems then → rerun {run}"
        rest = len(shown) - count
        items = shown[:count] + ([f"+{rest} more"] if rest else [])
        return f"doctor ({age}): {', '.join(items)} → run {run}"

    lines = (build(run, count) for run in (named, short) for count in range(min(len(shown), 3), -1, -1))
    return next(line for line in lines if len(line.encode("utf-8")) <= 200)


def _doctor_line_for(vault: Path, account: str | None, quiet_when_missing: bool = False) -> str | None:
    """`doctor_line` for `account`'s cache on this host (None is the
    personal account); no line for a missing file when `quiet_when_missing`.
    Fails open: no line and one fixed stderr string."""
    from erudition import doctor

    try:
        result = doctor.read_cached(vault, host_key(), account or "personal")
        return None if result == "missing" and quiet_when_missing else doctor_line(result, account)
    except Exception:  # noqa: BLE001
        _err("doctor line skipped")
        return None


def _scope_session_start(name: str, hook_input: dict) -> dict:
    config, manifest, view = _load_scope(name, "session-start")
    lines = _status_lines(config, manifest, scoped=True)
    _refresh_deny_rules(config.vault_path, name)
    _learn_t3_project(config.vault_path, name, hook_input)
    if _hooks_out_of_date(view):
        lines.append(f"Erudition's hooks for this account are out of date: run `erudition bootstrap --yes --scope {name}` "
                     "from the personal account.")
    if _refresh_claude_md(config.vault_path, manifest, name):
        lines.append("CLAUDE.md re-rendered for the approved access")
    try:
        interface = load_interface(config.vault_path, manifest)
        brief = scope_brief(config.vault_path, interface, manifest, view, hook_input.get("cwd") or os.getcwd())
    except Exception as exc:  # noqa: BLE001
        _err(f"scope brief skipped: {_scoped_error(exc, name, 'session-start', config.vault_path)}")
        brief = f"Scope {name}"
    lines += _page_line(config.vault_path, hook_input, name)
    return _session_context(brief + "".join(f"\n{line}" for line in lines) + "\n")


def _learn_t3_project(vault: Path, name: str, hook_input: dict) -> None:
    """Fails open: the thread filter then hides this project's other threads."""
    from erudition import threads

    try:
        folder = os.environ.get("CLAUDE_PROJECT_DIR") or hook_input.get("cwd") or os.getcwd()
        threads.learn_own_thread(vault, Path(folder))
    except Exception as exc:  # noqa: BLE001
        _err(f"T3 Code project not learned: {_scoped_error(exc, name, 'session-start', vault)}")


def _hooks_out_of_date(view: access.AccountView) -> bool:
    """Whether the account's settings lack a hook this version installs.
    False when they can't be read: doctor says that."""
    from erudition import bootstrap

    folder = access.account_config_dir(view.table, view.account, host_key())
    try:
        settings = json.loads((folder / "settings.json").read_text(encoding="utf-8")) if folder else None
    except (OSError, ValueError, RecursionError):
        return False
    return isinstance(settings, dict) and bool(bootstrap.scope_hooks_missing(settings, view.account))


def _run_thread_filter(requested: str | None, stdin_text: str) -> int:
    """Print what replaces a T3 Code tool's answer, or `{}` to leave it.
    Claude Code lets the raw answer through when this hook fails, so every
    failure prints the fixed note instead."""
    from erudition import threads

    hook_input = _parse_hook_input(stdin_text)
    account, vault = None, None
    try:
        account = _active_scope(requested, hook_input, "thread-filter")
        if account is None:
            print(json.dumps({}))
            return 0
        vault = _access_vault()
        lock = access.load_lock(vault)
        if not isinstance(lock, access.AccessTable):
            raise access.ScopeError(access.NOT_APPROVED)
        answer = threads.filter_answer(access.AccountView(account, lock, vault), hook_input)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        _err(f"erudition hook thread-filter: {_scoped_error(exc, account or requested, 'thread-filter', vault)}")
        answer = threads.in_form_of(hook_input.get("tool_response"), threads.HIDDEN)
    output = {"hookEventName": "PostToolUse", "updatedMCPToolOutput": answer}
    print(json.dumps({} if answer is None else {"hookSpecificOutput": output}))
    return 0


def scope_brief(vault: Path, interface, manifest, view, cwd: str) -> str:
    """The scoped session-start brief, at most BRIEF_LIMIT bytes: a header
    naming the repo's project, its open `### Now` objectives, the
    `**Where to look first:**` list in its `## State`, its `## Gotchas`
    (clipped to _BRIEF_GOTCHAS_BYTES with a link to the rest), its last
    Decisions, the repo board's first ready ticket and the scope's recent
    Log lines. A section the note lacks is left out; sections are dropped
    from the bottom to fit."""
    from erudition import logline

    root = interface.folders.projects if interface else "01-Projects"
    projects = view.projects(root)
    repo, repo_dir = _repo_of(manifest, cwd)
    mapped = manifest.automation.project_for(repo) if repo else None
    if mapped not in projects:
        mapped = _project_by_repo(vault, view, root, projects, repo) if repo else None
    project = mapped if mapped in projects else _index_project(view, root, projects)

    header = f"Scope {view.name} · repo {repo or Path(cwd).name or cwd} → [[{project or view.name}]]"
    status_line = _doctor_line_for(vault, view.name)
    head = [header, status_line] if status_line else [header]
    blocks: list[tuple[str, list[str]]] = []
    note = _project_note(vault, view, root, project) if project else None
    if note is not None:
        blocks = [
            ("Now:", [f"- {_clip(item)}" for item in _now_items(note)]),
            (f"{WHERE_LABEL}:", _where_to_look(note)),
            ("Gotchas:", _gotchas(note)),
            ("Recent decisions:", _last_decisions(note)),
        ]
    sections = [[title, *items] for title, items in blocks if items]
    ticket = _ready_ticket(repo_dir) if repo_dir else None
    if ticket:
        sections.append([f"Next ticket: {ticket}"])
    if interface is not None and projects:
        entries = logline.read_log_lines(vault, interface, set(projects), 30, "newest")[:4]
        if entries:
            sections.append(["Recent Log:"] + [f"- {e.date:%m-%d} {_clip(e.line[2:])}" for e in entries])

    def text(parts: list[list[str]]) -> str:
        return "\n\n".join(["\n".join(part) for part in [head, *parts]])

    while sections and len(text(sections).encode("utf-8")) > BRIEF_LIMIT:
        sections.pop()
    return text(sections).encode("utf-8")[:BRIEF_LIMIT].decode("utf-8", errors="ignore")


def _clip(text: str, limit: int = _BRIEF_ITEM_CHARS) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _repo_of(manifest, cwd: str) -> tuple[str | None, Path | None]:
    """(folder name, checkout) of the repo under this host's projects_root
    that holds `cwd`, or (None, None). In a linked worktree, the name is its
    main checkout's and the checkout is the worktree."""
    from erudition.gate import project_of

    root = (manifest.current_host()[1] or {}).get("projects_root")
    if not root or not cwd:
        return None, None
    judged, worktree = git_utils.in_projects_root(os.path.join(cwd, "x"), Path(root).expanduser())
    found = project_of(str(Path(root).expanduser()), str(judged))
    if found is None:
        return None, None
    return found[1], worktree or Path(found[0])


def _index_project(view, root: str, projects: list[str]) -> str | None:
    """The account's top-level project: the depth-1 project among the
    folders it may log to, its professional zones first."""
    prefix = root.strip("/") + "/"
    professional = [z for z in view.table.zones.values() if z.kind == "professional"]
    ordered = [e for z in professional for e in z.notes] + list(view.zone_notes("log"))
    for entry in ordered:
        if entry not in view.zone_notes("log"):
            continue
        name = entry[len(prefix) :] if entry.startswith(prefix) else ""
        if name and "/" not in name and name in projects:
            return name
    return projects[0] if projects else None


def _project_note(vault: Path, view, root: str, name: str):
    from erudition import lint

    base = root.strip("/")
    candidates = [f"{base}/{name}/{name}.md"] + [
        f"{p.relative_to(vault).as_posix()}/{name}/{name}.md" for p in sorted((vault / base).glob("*")) if p.is_dir()
    ]
    for rel in candidates:
        path = vault / rel
        if (view is None or view.may(rel, "read")) and path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
            return lint.parse_note(rel, text, len(text.encode("utf-8")))
    return None


def _project_by_repo(vault: Path, view, root: str, projects: list[str], repo: str) -> str | None:
    """The readable project whose note's `repo:` frontmatter names this repo
    folder (its last path part, without `.git`, case-insensitive), or None."""
    for name in projects:
        note = _project_note(vault, view, root, name)
        value = note.frontmatter.get("repo") if note else None
        if not isinstance(value, str):
            continue
        last = value.strip().replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].removesuffix(".git")
        if last and last.casefold() == repo.casefold():
            return name
    return None


def _bullets_after(note, indexes: list[int]) -> list[str]:
    """The top-level bullets of the list that starts `indexes`: blank lines
    before and between bullets and indented sub-lines are passed over; any
    other line, or a gap in `indexes` (a fenced block), ends it."""
    out: list[str] = []
    previous = indexes[0] - 1 if indexes else 0
    for i in indexes:
        if i != previous + 1 and out:
            break
        previous = i
        raw = note.lines[i]
        if raw.startswith(("- ", "* ")):
            out.append(raw.strip())
        elif raw.strip() and not (out and raw.startswith((" ", "\t"))):
            break
    return out


def _more_line(items: list[str], shown: list[str], target: str) -> list[str]:
    """A last line linking `target` when `shown` left out or clipped any of `items`."""
    clipped = any(" ".join(a.split()) != b for a, b in zip(items, shown, strict=False))
    if len(shown) == len(items) and not clipped:
        return []
    rest = len(items) - len(shown)
    more = f"{rest} more, and " if rest else ""
    return [f"- ({more}full text in [[{target}]])"]


def _where_to_look(note) -> list[str]:
    """The bullets under the bold `**Where to look first:**` line (a line
    of its own) in `## State`, at most _BRIEF_WHERE_ITEMS, each clipped."""
    indexes = [i for i, _ in note.section("State")]
    for n, i in enumerate(indexes):
        if re.fullmatch(rf"\*\*{WHERE_LABEL}:?\*\*:?", note.lines[i].strip()):
            items = _bullets_after(note, indexes[n + 1 :])
            shown = [_clip(item) for item in items[:_BRIEF_WHERE_ITEMS]]
            return shown + _more_line(items, shown, f"{Path(note.rel).stem}#State") if shown else []
    return []


def _gotchas(note) -> list[str]:
    """`## Gotchas` bullets, each clipped, at most _BRIEF_GOTCHAS_BYTES; when
    any is clipped or left out, a last line links to the full section."""
    items = [
        line.strip() for line in (note.lines[i] for i, _ in note.section("Gotchas")) if line.startswith(("- ", "* "))
    ]
    shown: list[str] = []
    size = 0
    for item in items:
        clipped = _clip(item, _BRIEF_GOTCHA_CHARS)
        size += len(clipped.encode("utf-8")) + 1
        if size > _BRIEF_GOTCHAS_BYTES:
            break
        shown.append(clipped)
    return shown + _more_line(items, shown, f"{Path(note.rel).stem}#Gotchas") if shown else []


def _now_items(note) -> list[str]:
    from erudition.render import _tasks

    return [t.text for t in _tasks(note, "Objectives") if not t.done and t.bucket == "Now"][:5]


def _last_decisions(note) -> list[str]:
    lines = [note.lines[i].strip() for i, _ in note.section("Decisions")]
    return [_clip(line) for line in lines if line.startswith(("- ", "* "))][-3:]


def _ready_ticket(repo_dir: Path) -> str | None:
    """The first `ready` row of the repo's `specs/board.md`, or None."""
    from erudition.render import _board_rows

    try:
        text = (repo_dir / "specs" / "board.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    table: list[str] = []
    for line in text.splitlines() + [""]:
        if line.strip().startswith("|"):
            table.append(line)
            continue
        rows = _board_rows(table) if table else None
        table = []
        for number, name, status in rows or []:
            if status.strip().lower().startswith("ready"):
                return f"{number} {name}".strip()
    return None


def _scope_stop(name: str, hook_input: dict) -> dict:
    """A scoped Stop: lint the scope's notes against their own baseline,
    then commit and push. No memory mirror, no Dashboard. The commit is
    held for an unsafe Daily line, a Daily scan that can't run, or access
    files that may differ from what the personal account pushed."""
    from erudition import lint

    config, manifest, view = _load_scope(name, "stop")
    _refresh_deny_rules(config.vault_path, name)
    if not scope_skips_mirror(view):
        _sync_vault_memory(config, hook_input)
    messages: list[str] = []
    try:
        interface = load_interface(config.vault_path, manifest)
        message = interface and lint.stop_check(
            config.vault_path,
            interface,
            only=view.zone_notes("write"),
            state_name=f"lint-{name}",
            visible=lambda rel: view.may(rel, "read"),
        )
        if message:
            messages.append(message)
    except Exception as exc:  # noqa: BLE001
        _err(f"lint skipped: {_scoped_error(exc, name, 'stop', config.vault_path)}")
    if manifest.git_sync_enabled and git_utils.is_git_repo(config.vault_path):
        hold: list[str] = []
        warnings = _one_at_a_time(config.vault_path, _scope_commit_and_push, name, config, manifest, hold)
        messages.extend(hold or _scope_sync_status(warnings))
    return {"systemMessage": "\n".join(messages)} if messages else {}


def _scope_commit_and_push(name: str, config, manifest, hold: list[str]) -> list[str]:
    """The account's git step: its raw warnings, or a status line in `hold`
    when nothing may be committed, or when the commit to push holds access
    files that changed after that was checked."""
    def may_push(tip: git_utils.Tip) -> bool:
        changed = _access_hold(config, tip)
        if changed:
            hold.append(scope_status(changed))
        return changed is None

    held: str | None = "held"
    try:
        problems = _daily_problems(config, manifest)
    except Exception as exc:  # noqa: BLE001
        _err(f"daily scan skipped: {_scoped_error(exc, name, 'stop', config.vault_path)}")
    else:
        held = "held" if problems else _access_hold(config)
    if held is None:
        return git_utils.sync_at_stop(config.vault_path, may_push)
    hold.append(scope_status(held))
    return []


def _scope_session_end(name: str, hook_input: dict) -> None:
    """A scoped SessionEnd: digest this session from the scope's own
    transcripts folder, then backfill it."""
    config, manifest, _ = _load_scope(name, "session-end")
    _refresh_deny_rules(config.vault_path, name)
    _digest_session(hook_input, config, manifest, name)


def _scoped_error(
    exc: BaseException, account: str | None = None, surface: str = "hook", vault: Path | None = None
) -> str:
    """What a hook's failure shows a non-personal session: never the error
    text, which can quote the live manifest, a note or another account. The
    full error goes to the vault's refusal log (when the vault is known),
    which `erudition access show <account>` shows the personal account.
    With no vault to record it in, stderr gets the two error types."""
    from erudition import refusals

    where = vault
    if where is None:
        try:
            where = _access_vault()
        except Exception as lookup:  # noqa: BLE001
            _err(f"erudition hook: {type(exc).__name__}; no vault to record it in ({type(lookup).__name__})")
    if where is not None:
        refusals.record(
            where,
            account=account or "unknown",
            action="hook",
            path="",
            zone=None,
            rule=f"{type(exc).__name__}: {exc}",
            surface=f"hook {surface}",
        )
    if isinstance(exc, (ManifestError, InterfaceError)):
        return access.CONFIG_ERROR
    return f"{type(exc).__name__} (the full error is in `erudition access show`, from the personal account)"


def _git_guard(hook_input: dict) -> tuple[int, str]:
    """The destructive-command check (fails open), then, for a non-personal
    account, the repo and access checks (fail closed). A call with no
    readable command says so, and is blocked for a non-personal account."""
    from erudition import guard, review

    tool = hook_input.get("tool_name")
    if isinstance(tool, str) and review.is_merge_tool(tool):
        return _merge_tool_guard(hook_input, tool)
    try:
        code, message = guard.check(hook_input)
    except Exception as exc:  # noqa: BLE001
        _err(f"erudition hook git-guard failed (allowing): {exc}")
        code, message = guard.ALLOW, ""
    if code != guard.ALLOW:
        return code, message
    tool_input = hook_input.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if command == "":
        return guard.ALLOW, ""
    if not isinstance(command, str):
        _err("erudition hook git-guard: no readable command in the hook input")
        command = None
    try:
        return _account_guard(hook_input, command)
    except Exception as exc:  # noqa: BLE001
        return guard.BLOCK, f"BLOCKED: git-guard couldn't check this command ({_scoped_error(exc, None, 'git-guard')})."


def _account_of(hook_input: dict, quiet: bool):
    """(the vault or None, its lock or the problem with it, the account this
    process runs under). The account comes from `transcript_path`, which a
    shell can't unset; a hook never uses the live manifest's access table."""
    vault: Path | None = None
    try:
        vault = _access_vault()
        lock = access.load_lock(vault)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        if not quiet:
            _err(f"account check without a vault: {exc}")
        lock = access.LockProblem("unreadable", f"no vault: {exc}")
    transcript = hook_input.get("transcript_path")
    account = access.current_account(vault or Path("."), transcript if isinstance(transcript, str) else None, lock=lock)
    return vault, lock, account


def _account_guard(hook_input: dict, command: str | None) -> tuple[int, str]:
    """The review policy for every account (`_review_guard`); before it, for
    a non-personal account, `guard.account_block`."""
    from erudition import guard

    vault, lock, account = _account_of(hook_input, quiet=True)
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
    raw = (load_manifest(vault).host(host) or {}).get("projects_root")
    return Path(raw).expanduser() if raw else None


def _review_guard(command: str, cwd: str | None, vault: Path | None, table: access.AccessTable | None,
                  strict: bool) -> tuple[int, str]:
    """`review.command_block` for one Bash command. A failure blocks a
    non-personal account (it raises to `_git_guard`) and allows the personal
    account with a line on stderr."""
    from erudition import guard, review

    try:
        reason = review.command_block(command, cwd, vault, _policy_of(vault, table, strict), strict)
    except Exception as exc:  # noqa: BLE001
        if strict:
            raise
        _err(f"erudition hook git-guard: the review policy check failed (allowing): {type(exc).__name__}: {exc}")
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
        vault, lock, account = _account_of(hook_input, quiet=True)
    except Exception as exc:  # noqa: BLE001
        return guard.BLOCK, f"BLOCKED: git-guard couldn't check this merge ({_scoped_error(exc, None, 'git-guard')})."
    table = lock if isinstance(lock, access.AccessTable) else None
    strict = account.kind != "personal"
    cwd = hook_input.get("cwd")
    try:
        targets = review.tool_target(tool, hook_input.get("tool_input"), cwd if isinstance(cwd, str) else None)
        reason = review.judged(targets, _policy_of(vault, table, strict), strict)
        return (guard.ALLOW, "") if reason is None else (guard.BLOCK, f"BLOCKED: {reason}.")
    except Exception as exc:  # noqa: BLE001
        if strict:
            return guard.BLOCK, f"BLOCKED: git-guard couldn't check this merge ({_scoped_error(exc, None, 'git-guard')})."
        _err(f"erudition hook git-guard: the review policy check failed (allowing): {type(exc).__name__}: {exc}")
        return guard.ALLOW, ""


def _refresh_claude_md(vault: Path, manifest, account: str) -> bool:
    """Re-render `account`'s CLAUDE.md when the render from the approved lock
    differs from the file; returns whether it wrote. Claude Code has already
    read the old file for this session, so the caller tells the agent. Fails
    open: the error goes to the refusal log, a fixed line to stderr."""
    from erudition import bootstrap

    try:
        return bootstrap.refresh_scope_claude_md(vault, manifest, account)
    except Exception as exc:  # noqa: BLE001
        _err(f"CLAUDE.md not refreshed: {_scoped_error(exc, account, 'claude-md', vault)}")
        return False


def _refresh_deny_rules(vault: Path, account: str | None = None, say=_err) -> None:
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
        say(f"deny rules not refreshed: {_scoped_error(exc, account, 'deny rules', vault) if account else exc}")
        return
    if account:
        mine = [c for c in changes if c.account == account]
        if mine:
            _err(f"deny rules: {len(mine)} change(s) for {account}")
        if f"deny rules for {account} not updated" in quiet.getvalue():
            _err(f"deny rules for {account} not updated: {access.CONFIG_ERROR}")
        return
    for change in changes:
        _err(f"deny rule {'added' if change.added else 'removed'} for {change.account}: {change.rule}")


def _ticket_gate(hook_input: dict) -> tuple[int, str]:
    from erudition import gate

    return gate.check(hook_input)


_PRE_TOOL_USE_HOOKS = {"git-guard": _git_guard, "ticket-gate": _ticket_gate}
_SESSION_HOOKS = {
    "session-start": (_session_start, _scope_session_start),
    "stop": (_personal_stop, _scope_stop),
    "session-end": (_session_end, _scope_session_end),
    "repo-start": (_repo_start, _scope_repo_hook),
    "repo-stop": (_repo_stop, _scope_repo_hook),
}


def _run_pre_tool_use(subcommand: str, stdin_text: str) -> int:
    """PreToolUse hooks speak in exit codes: 0 allows the tool call, 2 blocks
    it and shows stderr to Claude. Their own failures always allow: a broken
    guard must never stop work. Nothing goes to stdout.
    """
    try:
        exit_code, message = _PRE_TOOL_USE_HOOKS[subcommand](_parse_hook_input(stdin_text))
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        _err(f"erudition hook {subcommand} failed (allowing): {exc}")
        return 0
    if message:
        _err(message)
    return exit_code


def _active_scope(requested: str | None, hook_input: dict, surface: str) -> str | None:
    """The scope hook `surface` runs as (None: personal), decided by the
    account it runs under (access.current_account) and narrowed by
    `--scope`. Raises AccessRefused, logged as a refusal when the vault is
    known, when the hook must do nothing."""
    from erudition import refusals

    vault, lock, account = _account_of(hook_input, quiet=False)
    try:
        return access.run_as(account, requested, lock, hook=True)
    except access.AccessRefused as exc:
        if vault is not None:
            rule = f"lock: {lock.kind}" if isinstance(lock, access.LockProblem) else exc.detail
            refusals.record(
                vault, account=requested or account.id, action="use", path="", zone=None, rule=rule, surface=surface
            )
        raise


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
        vault, _, account = _account_of(hook_input, quiet=True)
        if thread is None or vault is None:
            return
        names = {"personal": requested or access.PERSONAL, "account": account.id}
        ui.tell_bound(vault, names.get(account.kind, NOBODY), thread)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        _err(f"the thread's page was not told ({type(exc).__name__})")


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

    A hook run as a scope (`_active_scope`) uses the scoped half of
    `_SESSION_HOOKS`; an unknown scope prints the error to stderr and
    nothing to stdout, and the ticket gate allows.

    Hooks resolve config themselves (with $CLAUDE_PROJECT_DIR) instead of
    importing erudition.server, whose import-time config can't see the
    project folder. SystemExit is still caught alongside Exception: the
    "always returns 0" contract is unconditional, not just for the failure
    modes this function already knows about by name. The failure is printed
    to stderr rather than silently vanishing: a silent memory-sync failure
    once ran unnoticed for weeks. A scoped hook's failure shows only what
    `_scoped_error` allows.
    """
    argv, requested = _scope_from_argv(argv)
    subcommand = argv[1] if len(argv) > 1 else None
    if subcommand not in (*_PRE_TOOL_USE_HOOKS, "thread-filter") and os.environ.get("ERU_AUTOMATION") == "1":
        print(json.dumps({}))
        return 0
    if stdin_text is None:
        stdin_text = _read_stdin()
    if subcommand == "git-guard":
        return _run_pre_tool_use(subcommand, stdin_text)
    if subcommand == "thread-filter":
        return _run_thread_filter(requested, stdin_text)
    hook_input = _parse_hook_input(stdin_text)
    if subcommand in ("session-start", "repo-start"):
        _tell_page(requested, hook_input)
    try:
        account = _active_scope(requested, hook_input, subcommand or "<none>")
    except access.AccessRefused as exc:
        if subcommand in _PRE_TOOL_USE_HOOKS:
            return 0
        why = f" ({exc.detail})" if exc.detail != str(exc) else ""
        _err(f"erudition hook {subcommand}: {exc}{why}")
        print(json.dumps({}))
        return 0
    if subcommand in _PRE_TOOL_USE_HOOKS:
        return 0 if account else _run_pre_tool_use(subcommand, stdin_text)
    payload: dict | None = None
    try:
        if subcommand in _SESSION_HOOKS:
            personal, scoped = _SESSION_HOOKS[subcommand]
            payload = scoped(account, hook_input) if account else personal(hook_input)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        if account and isinstance(exc, access.ScopeError):
            _err(f"erudition hook {subcommand}: {exc}")
            return 0
        shown = _scoped_error(exc, account, subcommand or "hook") if account else exc
        _err(f"erudition hook {subcommand or '<none>'} failed: {shown}")
    print(json.dumps(payload or {}))
    return 0
