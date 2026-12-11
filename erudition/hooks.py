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
  digest on, launch its backfill and add nudge lines.
- `stop` (vault): mirror memory, lint, re-render the Dashboard, scan new
  automated Daily lines, commit and push. Stop, not SessionEnd, carries the
  memory mirror because it fires after every turn.
- `session-end` (user level, every repo): launch the digest for the session
  that just ended.
- `git-guard`, `ticket-gate` (PreToolUse): block destructive git commands
  and code edits in unplanned versions.

Every session hook is a no-op under ERU_AUTOMATION=1 (the digest's own
`claude -p` child); the PreToolUse guards stay on.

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

import datetime
import json
import os
import re
import sys
from pathlib import Path
from typing import Callable


def session_start_payload(
    vault_path: Path, session_start_note: str, lines: list[str] | None = None
) -> dict:
    """Build the SessionStart hook envelope: injects session_start_note's
    content as additionalContext so an agent doesn't have to manually read
    it (e.g. CURRENT.md) at the start of every session. Extra lines
    (status and ⚠️ warnings, one each) are appended after it, so the agent
    sees them too.

    A missing note returns an empty envelope rather than an error — a
    session should never fail to start because a checkpoint note doesn't
    exist yet (e.g. a brand-new vault). Extra lines still go out on their own.
    """
    note_path = vault_path / session_start_note
    try:
        content = note_path.read_text(encoding="utf-8")
    except OSError:
        content = ""
    if lines:
        if content and not content.endswith("\n"):
            content += "\n"
        content += "".join(f"\n{line}" for line in lines) + "\n"
    if not content:
        return {}
    return {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": content,
        }
    }


def stop_payload(sync_memory_fn: Callable[[], tuple[bool, str]]) -> dict:
    """Run sync_memory as a side effect of every turn ending, best-effort.

    Stop fires after every turn, not just at clean session end, so this
    keeps the local memory mirror current without anyone having to remember
    to call sync_memory manually. Deliberately never raises or blocks: an
    exception from sync_memory_fn itself (e.g. a filesystem error) is caught,
    matching the same best-effort philosophy as the auto_commit git
    durability toggle.

    Problems are never silent, though: a refusal (ok=False, e.g. the vault's
    memory folder is missing) or an exception is printed to stderr. That
    exact silence once let a real sync-memory misconfiguration run unnoticed
    for weeks (see the project's own history). stderr only, never stdout:
    stdout must stay the clean JSON envelope Claude Code's hook protocol
    parses.
    """
    try:
        ok, message = sync_memory_fn()
        if not ok:
            print(message, file=sys.stderr)
    except Exception as exc:  # noqa: BLE001
        print(f"memory sync failed: {exc}", file=sys.stderr)
    return {}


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
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _hook_config():
    """Config as a hook sees it: Claude Code's $CLAUDE_PROJECT_DIR is the
    vault unless ERUDITION_VAULT_PATH says otherwise, so a vault's own
    settings.json needs no env block.
    """
    from erudition.config import load_config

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
    from erudition.config import configured_vault_path

    vault = configured_vault_path()
    return vault if vault is not None else _hook_config().vault_path


def _sync_vault_memory(config, transcript_path: str | None) -> tuple[bool, str]:
    """The Stop hook's memory sync: the configured local folder, else the
    `memory` folder beside this session's transcript.
    """
    from erudition import memory_sync

    target = memory_sync.destination(config.local_memory_dir, transcript_path, config.vault_path)
    refusal = _mirror_refusal(config, target)
    if refusal:
        return False, refusal
    memory_dir = config.vault_path / config.memory_folder
    return memory_sync.mirror(memory_dir, target, config.memory_folder)


def _mirror_refusal(config, target: Path) -> str | None:
    """Why the memory mirror must not write to `target`: it lies inside a
    non-personal account's Claude config folder (from the live `[accounts]`
    or the approved lock), or inside a CLAUDE_CONFIG_DIR
    other than the personal one. None when the target is fine."""
    from erudition import access, scope
    from erudition.manifest import load_manifest

    folders: dict[str, Path] = {}
    tables: list[access.AccessTable] = []
    try:
        manifest = load_manifest(config.vault_path, config.manifest_path)
        tables.append(manifest.access)
    except Exception as exc:  # noqa: BLE001
        print(f"scope config folders unknown: {exc}", file=sys.stderr)
    lock = access.load_lock(config.vault_path)
    if isinstance(lock, access.AccessTable):
        tables.append(lock)
    for table in tables:
        for account_id in table.accounts:
            folder = access.account_config_dir(table, account_id, access.host_key())
            if account_id != access.PERSONAL and folder is not None:
                folders.setdefault(f"account {account_id}", folder)
    env_dir = scope.env_config_dir()
    if env_dir is not None and not scope.same_folder(env_dir, scope.personal_config_dir()):
        folders["CLAUDE_CONFIG_DIR"] = env_dir
    for label, folder in folders.items():
        if scope.inside(target, folder):
            return f"sync refused: {target} is inside {label}'s Claude config folder, not the personal one"
    return None


def _git_sync_at_stop(config) -> str | None:
    """After the memory sync: commit and push the turn's changes when the
    vault's manifest turns git sync on. Warnings go to stderr. With the
    transcript digest on, automated lines added to Daily notes are scanned
    first; a hit skips the commit and returns a message for the user.
    """
    from erudition.git_utils import is_git_repo, sync_at_stop
    from erudition.manifest import ManifestError, load_manifest

    try:
        manifest = load_manifest(config.vault_path, config.manifest_path)
    except ManifestError as exc:
        print(f"git sync skipped: {exc}", file=sys.stderr)
        return None
    if not (manifest.git_sync_enabled and is_git_repo(config.vault_path)):
        return None
    if manifest.automation.enabled:
        try:
            from erudition.git_utils import unsafe_daily_lines

            interface = _load_interface(config)
            problems = unsafe_daily_lines(config.vault_path, interface, manifest.automation.deny_terms) if interface else []
        except Exception as exc:  # noqa: BLE001
            print(f"daily scan skipped: {exc}", file=sys.stderr)
            problems = []
        if problems:
            message = "\n".join(
                f"⚠️ {problem}; not committed. Fix the line, the next Stop commits it." for problem in problems
            )
            print(message, file=sys.stderr)
            return message
    for warning in sync_at_stop(config.vault_path):
        print(warning, file=sys.stderr)
    return None


def _load_interface(config):
    """The vault's note interface, or None when it declares none. Raises
    ManifestError / InterfaceError for the caller to report."""
    from erudition.interface import load_interface
    from erudition.manifest import load_manifest

    return load_interface(config.vault_path, load_manifest(config.vault_path, config.manifest_path))


def _lint_at_stop(config) -> str | None:
    """Lint the vault when it changed; a message for new findings in changed
    files, else None. Every failure goes to stderr and yields None."""
    try:
        interface = _load_interface(config)
        if interface is None:
            return None
        from erudition.lint import stop_check

        return stop_check(config.vault_path, interface)
    except Exception as exc:  # noqa: BLE001
        print(f"lint skipped: {exc}", file=sys.stderr)
        return None


def _render_session_note(config, lines: list[str]) -> str:
    """The note SessionStart injects. With a note interface: render
    CURRENT.md and inject it; if the render fails, the last render with a
    warning, else the threads file alone. Without one: session_start_note,
    as before. Warnings are appended to `lines`."""
    try:
        interface = _load_interface(config)
    except Exception as exc:  # noqa: BLE001
        lines.append(f"⚠️ {exc}")
        return config.session_start_note
    if interface is None:
        return config.session_start_note

    from erudition import render
    from erudition.manifest import host_key, load_manifest

    target = interface.render.current
    try:
        manifest = load_manifest(config.vault_path, config.manifest_path)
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


def _dashboard_at_stop(config) -> None:
    """Re-render the Dashboard when a note changed since the last render.
    Failures go to stderr."""
    try:
        interface = _load_interface(config)
        if interface is None:
            return
        from erudition import render

        if not render.dashboard_is_stale(config.vault_path, interface):
            return
        from erudition.manifest import host_key, load_manifest

        manifest = load_manifest(config.vault_path, config.manifest_path)
        render.write_dashboard(config.vault_path, interface, manifest, host_key())
    except Exception as exc:  # noqa: BLE001
        print(f"dashboard render skipped: {exc}", file=sys.stderr)


def _session_lines(config) -> list[str]:
    """Lines to append after the session-start note, from the vault's
    manifest: the git sync result, then ⚠️ warnings (version pin, unknown
    host). The pull runs first, so the note injected after it is the pulled
    one. Only a manifest that lists hosts can be missing this one: a vault
    with no [hosts.*] doesn't nag every session. Never raises: a broken
    manifest becomes a warning itself.
    """
    import erudition
    from erudition.git_utils import is_git_repo, sync_at_session_start
    from erudition.manifest import ManifestError, load_manifest

    try:
        manifest = load_manifest(config.vault_path, config.manifest_path)
    except ManifestError as exc:
        return [f"⚠️ {exc}"]

    lines = []
    if manifest.git_sync_enabled and is_git_repo(config.vault_path):
        lines.extend(sync_at_session_start(config.vault_path))

    pinned = manifest.erudition_version
    if pinned and pinned != erudition.__version__:
        lines.append(f"⚠️ Erudition {erudition.__version__} is installed but this vault pins {pinned}: {_upgrade_hint(pinned)}")
    key, section = manifest.current_host()
    if manifest.hosts and section is None:
        lines.append(
            f"⚠️ Host {key} is not in {config.manifest_path}: run erudition bootstrap"
        )
    line = _doctor_line_for(config.vault_path, None, quiet_when_missing=not manifest.hosts)
    if line:
        lines.append(line)
    return lines


def _inside(child: str, parent: Path) -> bool:
    try:
        return Path(child).resolve().is_relative_to(Path(parent).resolve())
    except (OSError, ValueError):
        return False


def _launch(argv: list[str], vault: Path, env: dict[str, str] | None = None) -> None:
    """Start a detached digest. A module attribute so tests can swap it."""
    from erudition.launch import launch_detached

    if env is None:
        launch_detached(argv, vault)
    else:
        launch_detached(argv, vault, env)


def _session_end(hook_input: dict) -> None:
    """Global SessionEnd: launch the digest for the session that just ended,
    then the backfill, detached. Config from the user-level file, never
    $CLAUDE_PROJECT_DIR (this fires in every repo)."""
    if os.environ.get("ERU_AUTOMATION") == "1":
        return
    from erudition.config import load_config
    from erudition.launch import digest_command
    from erudition.manifest import load_manifest

    config = load_config()
    manifest = load_manifest(config.vault_path, config.manifest_path)
    if not manifest.automation.enabled:
        return
    cwd = hook_input.get("cwd") or ""
    if cwd and _inside(cwd, config.vault_path):
        return
    session_id = hook_input.get("session_id")
    if not session_id:
        return
    args = ["--session", str(session_id), "--then-backfill"]
    if hook_input.get("transcript_path"):
        args[2:2] = ["--transcript", str(hook_input["transcript_path"])]
    _launch(digest_command(*args), config.vault_path)


def _automation_at_start(config, lines: list[str], today=None) -> None:
    """Vault SessionStart with the digest on: launch the backfill and add
    nudge lines for pending drafts and an empty Log yesterday."""
    if os.environ.get("ERU_AUTOMATION") == "1":
        return
    import datetime as dt

    from erudition.manifest import load_manifest

    try:
        manifest = load_manifest(config.vault_path, config.manifest_path)
        if not manifest.automation.enabled:
            return
        interface = _load_interface(config)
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
        _nudges(config, interface, lines, today or dt.date.today())
    except Exception as exc:  # noqa: BLE001 - a nudge must never cost the session its context
        lines.append(f"⚠️ digest nudges skipped: {exc}")


def _nudges(config, interface, lines: list[str], today) -> None:
    import datetime as dt

    from erudition import pending, state

    items, errors = pending.list_pending(config.vault_path, interface, 14, today)
    lines.extend(errors)
    if items:
        dates = sorted({item.date for item in items})
        lines.append(
            f"📝 {len(items)} pending Log line{'s' if len(items) != 1 else ''} ({', '.join(dates)}): "
            "review with list_pending / resolve_pending, or in the session-end routine."
        )
    yesterday = today - dt.timedelta(days=1)
    if yesterday.weekday() >= 5:
        return
    active = False
    for entry in state.load(config.vault_path)["sessions"].values():
        seen = state._parse(entry.get("last_seen")) if isinstance(entry, dict) else None
        if seen and seen.astimezone().date() == yesterday:
            active = True
            break
    if active and not _has_log_lines(config.vault_path / interface.daily_path(yesterday)):
        lines.append("📝 Yesterday's Log is empty.")


def _has_log_lines(path: Path) -> bool:
    """Whether a Daily's `## Log` holds a real line. The section ends at the
    next `#`/`##` heading, as in the writers; `###` sub-headings and
    `#tags` stay inside it."""
    from erudition.dailynote import section

    try:
        lines = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n")
    except OSError:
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
}
BRIEF_LIMIT = 4000
_BRIEF_LOG_LINES = 4
_BRIEF_NOW_ITEMS = 5
_BRIEF_DECISIONS = 3
_BRIEF_ITEM_CHARS = 120
_BRIEF_WHERE_ITEMS = 6
_BRIEF_GOTCHA_CHARS = 200
_BRIEF_GOTCHAS_BYTES = 1000
DOCTOR_LINE_BYTES = 200
_DOCTOR_IDS = 3
_DOCTOR_STALE_DAYS = 7
WHERE_LABEL = "Where to look first"


def scope_status(kind: str, **values: str) -> str:
    """One of the fixed scope-mode status lines."""
    return SCOPE_STATUS[kind].format(**values)


def scope_skips_mirror(scope) -> bool:
    """A scoped Stop never mirrors the vault's memory folder."""
    return scope is not None


def _scope_from_argv(argv: list[str]) -> tuple[list[str], str | None]:
    """argv without `--scope <name>`, and the account asked for: the flag,
    else the environment's (scope.requested_account), else None (personal)."""
    rest, name = [], None
    i = 0
    while i < len(argv):
        if argv[i] == "--scope" and i + 1 < len(argv):
            name = argv[i + 1]
            i += 2
            continue
        if argv[i].startswith("--scope="):
            name = argv[i].split("=", 1)[1]
            i += 1
            continue
        rest.append(argv[i])
        i += 1
    from erudition.scope import requested_account

    name = (name or requested_account() or "").strip() or None
    return rest, name


def _load_scope(name: str, surface: str):
    """(config, manifest, AccountView) for hook `surface` run as account
    `name`. The vault comes from ERUDITION_VAULT_PATH or the user config,
    never the project folder; the account's table comes from the approved
    lock. Raises ScopeError, logged as a refusal, when the lock doesn't
    approve the account."""
    from erudition import access, refusals
    from erudition.config import load_config
    from erudition.manifest import load_manifest
    from erudition.scope import AccountView, ScopeError

    config = load_config()
    lock = access.load_lock(config.vault_path)
    if not isinstance(lock, access.AccessTable) or name not in lock.accounts:
        problem = lock.kind if isinstance(lock, access.LockProblem) else "not in access.lock"
        refusals.record(config.vault_path, account=name, action="use", path="", zone=None,
                        rule=f"lock: {problem}", surface=surface)
        raise ScopeError(f"{access.NOT_APPROVED} ({name}: {problem})")
    manifest = load_manifest(config.vault_path, config.manifest_path)
    return config, manifest, AccountView(name, lock, config.vault_path)


def _scope_sync_status(warnings: list[str]) -> list[str]:
    """Git sync warnings as fixed strings. The raw text, which can list any
    zone's note paths, is not shown to the account."""
    out = []
    for warning in warnings:
        if not warning.startswith("⚠️"):
            continue
        kind = "conflict" if "onflict" in warning else "sync"
        if scope_status(kind) not in out:
            out.append(scope_status(kind))
    return out


def doctor_line(result, account: str | None, now: datetime.datetime | None = None) -> str | None:
    """The one session-start line about doctor's cached `result` (what
    `doctor.read_cached` returned), at most DOCTOR_LINE_BYTES. Only IDs that
    `read_cached` checked against `doctor.CHECK_IDS` and the two marks are
    printed, never a record's detail or fix. None when nothing is wrong
    and the result is fresh."""
    from erudition import doctor

    named = f"erudition doctor --scope {account} from the personal account" if account else "erudition doctor"
    short = "erudition doctor --scope <this scope> from the personal account" if account else "erudition doctor"
    now = now or datetime.datetime.now(datetime.timezone.utc)
    age = ""
    shown: list[str] = []
    stale = False
    if isinstance(result, dict):
        made = datetime.datetime.strptime(result["generated_at"], doctor.CACHE_TIME).replace(
            tzinfo=datetime.timezone.utc)
        days = max((now - made).days, 0)
        stale = days > _DOCTOR_STALE_DAYS
        age = ("today" if days == 0 else f"{days}d ago") + (", stale" if stale else "")
        for status, mark in (("fail", "❌"), ("warn", "⚠️")):
            for record in result["checks"]:
                item = f"{mark} {record['id']}"
                if record["status"] == status and item not in shown:
                    shown.append(item)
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

    line = ""
    for run in (named, short):
        for count in range(min(len(shown), _DOCTOR_IDS), -1, -1):
            line = build(run, count)
            if len(line.encode("utf-8")) <= DOCTOR_LINE_BYTES:
                return line
    return line


def _doctor_line_for(vault: Path, account: str | None, quiet_when_missing: bool = False) -> str | None:
    """`doctor_line` for `account`'s cache on this host (None is the
    personal account); no line for a missing file when `quiet_when_missing`.
    Fails open: no line and one fixed stderr string."""
    from erudition import doctor
    from erudition.manifest import host_key

    try:
        result = doctor.read_cached(vault, host_key(), account or "personal")
        return None if result == "missing" and quiet_when_missing else doctor_line(result, account)
    except Exception:  # noqa: BLE001
        print("doctor line skipped", file=sys.stderr)
        return None


def _scope_session_lines(config, manifest) -> list[str]:
    import erudition
    from erudition.git_utils import is_git_repo, sync_at_session_start

    lines = []
    if manifest.git_sync_enabled and is_git_repo(config.vault_path):
        lines.extend(_scope_sync_status(sync_at_session_start(config.vault_path)))
    pinned = manifest.erudition_version
    if pinned and pinned != erudition.__version__:
        lines.append(scope_status("version", installed=erudition.__version__, pin=pinned))
    key, section = manifest.current_host()
    if manifest.hosts and section is None:
        lines.append(scope_status("host", host=key))
    return lines


def _scope_session_start(name: str, hook_input: dict) -> dict:
    config, manifest, scope = _load_scope(name, "session-start")
    lines = _scope_session_lines(config, manifest)
    _refresh_deny_rules(config.vault_path, scope.name)
    if _refresh_claude_md(config.vault_path, manifest, scope.name):
        lines.append(CLAUDE_MD_REFRESHED)
    try:
        interface = _load_interface(config)
        brief = scope_brief(config.vault_path, interface, manifest, scope, hook_input.get("cwd") or os.getcwd())
    except Exception as exc:  # noqa: BLE001
        print(f"scope brief skipped: {_scoped_error(exc, scope.name, 'session-start', config.vault_path)}",
              file=sys.stderr)
        brief = f"Scope {scope.name}"
    content = brief + "".join(f"\n{line}" for line in lines) + "\n"
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": content}}


def scope_brief(vault: Path, interface, manifest, scope, cwd: str) -> str:
    """The scoped session-start brief, at most BRIEF_LIMIT bytes: a header
    naming the repo's project, its open `### Now` objectives, the
    `**Where to look first:**` list in its `## State`, its `## Gotchas`
    (clipped to _BRIEF_GOTCHAS_BYTES with a link to the rest), its last
    Decisions, the repo board's first ready ticket and the scope's recent
    Log lines. A section the note lacks is left out; sections are dropped
    from the bottom to fit."""
    from erudition import logline
    root = interface.folders.projects if interface else "01-Projects"
    projects = scope.projects(root)
    repo, repo_dir = _repo_of(manifest, cwd)
    mapped = manifest.automation.project_for(repo) if repo else None
    if mapped not in projects:
        mapped = _project_by_repo(vault, scope, root, projects, repo) if repo else None
    project = mapped if mapped in projects else _index_project(scope, root, projects)

    header = f"Scope {scope.name} · repo {repo or Path(cwd).name or cwd} → [[{project or scope.name}]]"
    status_line = _doctor_line_for(vault, scope.name)
    head = [header, status_line] if status_line else [header]
    sections: list[list[str]] = []
    note = _project_note(vault, scope, root, project) if project else None
    if note is not None:
        now = _now_items(note)
        if now:
            sections.append(["Now:"] + [f"- {_clip(item, _BRIEF_ITEM_CHARS)}" for item in now])
        where = _where_to_look(note)
        if where:
            sections.append([f"{WHERE_LABEL}:"] + where)
        gotchas = _gotchas(note)
        if gotchas:
            sections.append(["Gotchas:"] + gotchas)
        decisions = _last_decisions(note)
        if decisions:
            sections.append(["Recent decisions:"] + decisions)
    ticket = _ready_ticket(repo_dir) if repo_dir else None
    if ticket:
        sections.append([f"Next ticket: {ticket}"])
    if interface is not None and projects:
        entries = logline.read_log_lines(vault, interface, set(projects), 30, "newest")[:_BRIEF_LOG_LINES]
        if entries:
            sections.append(["Recent Log:"] + [f"- {e.date:%m-%d} {_clip(e.line[2:])}" for e in entries])

    def text(parts: list[list[str]]) -> str:
        return "\n\n".join(["\n".join(part) for part in [head, *parts]])

    while sections and len(text(sections).encode("utf-8")) > BRIEF_LIMIT:
        sections.pop()
    out = text(sections)
    if len(out.encode("utf-8")) > BRIEF_LIMIT:
        out = out.encode("utf-8")[:BRIEF_LIMIT].decode("utf-8", errors="ignore")
    return out


def _clip(text: str, limit: int = 120) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _repo_of(manifest, cwd: str) -> tuple[str | None, Path | None]:
    """(folder name, checkout) of the repo under this host's projects_root
    that holds `cwd`, or (None, None). In a linked worktree, the name is its
    main checkout's and the checkout is the worktree."""
    from erudition.gate import project_of
    from erudition.worktree import in_projects_root

    root = (manifest.current_host()[1] or {}).get("projects_root")
    if not root or not cwd:
        return None, None
    judged, worktree = in_projects_root(os.path.join(cwd, "x"), Path(root).expanduser())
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
        name = entry[len(prefix):] if entry.startswith(prefix) else ""
        if name and "/" not in name and name in projects:
            return name
    return projects[0] if projects else None


def _project_note(vault: Path, scope, root: str, name: str):
    from erudition.lint import parse_note

    base = root.strip("/")
    candidates = [f"{base}/{name}/{name}.md"] + [
        f"{p.relative_to(vault).as_posix()}/{name}/{name}.md"
        for p in sorted((vault / base).glob("*")) if p.is_dir()
    ]
    for rel in candidates:
        path = vault / rel
        if scope.may(rel, "read") and path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
            return parse_note(rel, text, len(text.encode("utf-8")))
    return None


def _project_by_repo(vault: Path, scope, root: str, projects: list[str], repo: str) -> str | None:
    """The readable project whose note's `repo:` frontmatter names this repo
    folder (its last path part, without `.git`, case-insensitive), or None."""
    for name in projects:
        note = _project_note(vault, scope, root, name)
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
        elif not raw.strip() or (out and raw.startswith((" ", "\t"))):
            continue
        else:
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
            items = _bullets_after(note, indexes[n + 1:])
            shown = [_clip(item, _BRIEF_ITEM_CHARS) for item in items[:_BRIEF_WHERE_ITEMS]]
            return shown + _more_line(items, shown, f"{Path(note.rel).stem}#State") if shown else []
    return []


def _gotchas(note) -> list[str]:
    """`## Gotchas` bullets, each clipped, at most _BRIEF_GOTCHAS_BYTES; when
    any is clipped or left out, a last line links to the full section."""
    items = [line.strip() for line in (note.lines[i] for i, _ in note.section("Gotchas"))
             if line.startswith(("- ", "* "))]
    shown: list[str] = []
    size = 0
    for item in items:
        clipped = _clip(item, _BRIEF_GOTCHA_CHARS)
        if size + len(clipped.encode("utf-8")) + 1 > _BRIEF_GOTCHAS_BYTES:
            break
        shown.append(clipped)
        size += len(clipped.encode("utf-8")) + 1
    return shown + _more_line(items, shown, f"{Path(note.rel).stem}#Gotchas") if shown else []


def _now_items(note) -> list[str]:
    from erudition.render import _tasks

    return [t.text for t in _tasks(note, "Objectives") if not t.done and t.bucket == "Now"][:_BRIEF_NOW_ITEMS]


def _last_decisions(note) -> list[str]:
    lines = [note.lines[i].strip() for i, _ in note.section("Decisions")]
    items = [_clip(line) for line in lines if line.startswith(("- ", "* "))]
    return items[-_BRIEF_DECISIONS:]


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
    then commit and push. No memory mirror, no Dashboard."""
    from erudition.git_utils import is_git_repo, sync_at_stop
    from erudition.lint import stop_check

    config, manifest, scope = _load_scope(name, "stop")
    _refresh_deny_rules(config.vault_path, scope.name)
    payload: dict = {}
    if not scope_skips_mirror(scope):
        stop_payload(lambda: _sync_vault_memory(config, hook_input.get("transcript_path")))
    messages: list[str] = []
    try:
        interface = _load_interface(config)
        if interface is not None:
            message = stop_check(config.vault_path, interface, only=scope.zone_notes("write"),
                                 state_name=f"lint-{scope.name}", visible=lambda rel: scope.may(rel, "read"))
            if message:
                messages.append(message)
    except Exception as exc:  # noqa: BLE001
        print(f"lint skipped: {_scoped_error(exc, scope.name, 'stop', config.vault_path)}", file=sys.stderr)
        interface = None
    if manifest.git_sync_enabled and is_git_repo(config.vault_path):
        held = False
        if manifest.automation.enabled and interface is not None:
            from erudition.git_utils import unsafe_daily_lines

            try:
                problems = unsafe_daily_lines(config.vault_path, interface, manifest.automation.deny_terms)
            except Exception as exc:  # noqa: BLE001
                print(f"daily scan skipped: {_scoped_error(exc, scope.name, 'stop', config.vault_path)}",
                      file=sys.stderr)
                problems = []
            if problems:
                held = True
                messages.append(scope_status("held"))
        if not held and _access_files_changed(config):
            held = True
            messages.append(scope_status("access"))
        if not held:
            messages.extend(_scope_sync_status(sync_at_stop(config.vault_path)))
    if messages:
        payload["systemMessage"] = "\n".join(messages)
    return payload


def _access_files_changed(config) -> bool:
    """True when the manifest or the access lock differs from what the
    personal account last pushed (uncommitted, or committed locally and not
    yet upstream), or git can't tell: a non-personal Stop then leaves the
    tree for the personal account to review instead of pushing a forged
    access table. A manifest outside the vault is not the vault's to push."""
    from erudition.access import LOCK_PATH
    from erudition.git_utils import run_git
    from erudition.scope import inside

    paths = [LOCK_PATH]
    manifest = Path(config.vault_path) / config.manifest_path
    if inside(manifest, Path(config.vault_path)):
        paths.insert(0, str(manifest))
    try:
        result = run_git(config.vault_path, "status", "--porcelain", "--", *paths)
        if result.returncode == 0 and not result.stdout.strip():
            upstream = run_git(config.vault_path, "rev-parse", "--verify", "-q", "@{upstream}")
            if upstream.returncode != 0:
                return False
            result = run_git(config.vault_path, "diff", "--name-only", "@{upstream}...HEAD", "--", *paths)
    except Exception as exc:  # noqa: BLE001
        print(f"access file check failed: {exc}", file=sys.stderr)
        return True
    if result.returncode != 0:
        print(f"access file check failed: {result.stderr}", file=sys.stderr)
        return True
    return bool(result.stdout.strip())


def _scope_session_end(name: str, hook_input: dict) -> None:
    """A scoped SessionEnd: digest this session from the scope's own
    transcripts folder, then backfill it. The digest (and the summarizer it
    starts) runs without CLAUDE_CONFIG_DIR, on the personal login."""
    from erudition.launch import digest_command

    config, manifest, scope = _load_scope(name, "session-end")
    _refresh_deny_rules(config.vault_path, scope.name)
    if not manifest.automation.enabled:
        return
    cwd = hook_input.get("cwd") or ""
    if cwd and _inside(cwd, config.vault_path):
        return
    session_id = hook_input.get("session_id")
    if not session_id:
        return
    args = ["--session", str(session_id), "--then-backfill", "--scope", scope.name]
    if hook_input.get("transcript_path"):
        args[2:2] = ["--transcript", str(hook_input["transcript_path"])]
    env = {key: value for key, value in os.environ.items() if key != "CLAUDE_CONFIG_DIR"}
    _launch(digest_command(*args), config.vault_path, env)


def _scoped_error(exc: BaseException, account: str | None = None, surface: str = "hook",
                  vault: Path | None = None) -> str:
    """What a hook's failure shows a non-personal session: never the error
    text, which can quote the live manifest, a note or another account. The
    full error goes to the vault's refusal log (when the vault is known),
    which `erudition access show <account>` shows the personal account."""
    from erudition import access, refusals
    from erudition.interface import InterfaceError
    from erudition.manifest import ManifestError

    where = vault
    if where is None:
        try:
            where = _access_vault()
        except Exception as lookup:  # noqa: BLE001
            print(f"erudition hook: {type(exc).__name__}; no vault to record it in ({type(lookup).__name__})",
                  file=sys.stderr)
    if where is not None:
        refusals.record(where, account=account or "unknown", action="hook", path="", zone=None,
                        rule=f"{type(exc).__name__}: {exc}", surface=f"hook {surface}")
    if isinstance(exc, (ManifestError, InterfaceError)):
        return access.CONFIG_ERROR
    return f"{type(exc).__name__} (the full error is in `erudition access show`, from the personal account)"


def _run_scoped(subcommand: str | None, name: str, stdin_text: str | None) -> int:
    """A hook run as scope `name`. An unknown scope prints the error to
    stderr and nothing to stdout; a PreToolUse hook then allows."""
    from erudition.scope import ScopeError

    if subcommand in _PRE_TOOL_USE_HOOKS:
        if subcommand == "ticket-gate":
            return 0
        return _run_pre_tool_use(subcommand, stdin_text)
    if os.environ.get("ERU_AUTOMATION") == "1":
        print(json.dumps({}))
        return 0
    try:
        hook_input = _parse_hook_input(_read_stdin() if stdin_text is None else stdin_text)
        if subcommand == "session-start":
            payload = _scope_session_start(name, hook_input)
        elif subcommand == "stop":
            payload = _scope_stop(name, hook_input)
        elif subcommand == "session-end":
            _scope_session_end(name, hook_input)
            payload = {}
        else:
            payload = {}
    except ScopeError as exc:
        print(f"erudition hook {subcommand}: {exc}", file=sys.stderr)
        return 0
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        print(f"erudition hook {subcommand or '<none>'} failed: {_scoped_error(exc, name, subcommand or 'hook')}",
              file=sys.stderr)
        payload = {}
    print(json.dumps(payload))
    return 0


def _upgrade_hint(version: str) -> str:
    """How to install `version`. On Windows a running `erudition` (every open
    Claude session holds one) locks its .exe, so `erudition upgrade` refuses
    inside a session and the hint is the raw uv line. `erudition upgrade`
    also refuses outside a uv tool install, so the POSIX hint names that line."""
    if sys.platform == "win32":
        return f"close all Claude sessions, then run uv tool install --force erudition-mcp=={version}"
    return f"run erudition upgrade (or, outside a uv tool install: uv tool install erudition-mcp=={version})"


def _git_guard(hook_input: dict) -> tuple[int, str]:
    """The destructive-command check (fails open), then, for a non-personal
    account, the repo and access checks (fail closed)."""
    from erudition import guard

    try:
        code, message = guard.check(hook_input)
    except Exception as exc:  # noqa: BLE001
        print(f"erudition hook git-guard failed (allowing): {exc}", file=sys.stderr)
        code, message = guard.ALLOW, ""
    if code != guard.ALLOW:
        return code, message
    tool_input = hook_input.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if command == "":
        return guard.ALLOW, ""
    if not isinstance(command, str):
        print("erudition hook git-guard: no readable command in the hook input", file=sys.stderr)
        command = None
    try:
        return _account_guard(hook_input, command)
    except Exception as exc:  # noqa: BLE001
        return guard.BLOCK, f"BLOCKED: git-guard couldn't check this command ({_scoped_error(exc, None, 'git-guard')})."


def _account_guard(hook_input: dict, command: str | None) -> tuple[int, str]:
    """Allow for the personal account; otherwise judge the command with
    `guard.account_block`. The account comes from `transcript_path`, which a
    shell can't unset; a hook never uses the live manifest's access table."""
    from erudition import access, denyrules, guard

    vault: Path | None = None
    lock: access.AccessTable | access.LockProblem
    try:
        vault = _access_vault()
        lock = access.load_lock(vault)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        lock = access.LockProblem("unreadable", f"no vault: {exc}")
    transcript = hook_input.get("transcript_path")
    account = access.current_account(vault or Path("."), transcript if isinstance(transcript, str) else None,
                                     lock=lock)
    if account.kind == "personal":
        return guard.ALLOW, ""
    if command is None:
        return guard.BLOCK, "BLOCKED: git-guard couldn't read this command."
    table = lock if isinstance(lock, access.AccessTable) else None
    host = access.host_key()

    def projects_root() -> Path | None:
        if table is not None:
            return table.projects_root(host)
        if vault is None:
            raise RuntimeError("no vault, so no projects_root to judge the repo against")
        from erudition.manifest import load_manifest

        raw = (load_manifest(vault).host(host) or {}).get("projects_root")
        return Path(raw).expanduser() if raw else None

    def can_write(repo: Path) -> str | None:
        from erudition.worktree import in_projects_root

        root = projects_root()
        if root is None:
            return (f"{account.id} can't commit or push on {host}: the approved access has no projects_root for "
                    f"{host}, so no repo can be judged (ask the user to add [hosts.{host}] and approve)")
        repo = in_projects_root(repo, root)[0]
        top = access._top_folder(repo, root)
        if top is None:
            return None
        if table is None:
            assert isinstance(lock, access.LockProblem)
            return f"{access.NOT_APPROVED} ({account.id}: access.lock {lock.kind}); no commit or push under {root}"
        hints, notes = denyrules.live_hints(vault) if vault is not None else ({}, access.DEFAULT_PROJECTS_NOTES)
        folder = root / top
        zone = access.repo_zone(table, folder, denyrules.origin_of(folder), root, automation_projects=hints,
                                vault=vault, projects_notes=notes)
        spec = table.accounts.get(account.id)
        if zone is None or (zone != access.PERSONAL and spec is not None and spec.allows(zone, "write")):
            return None
        return f"{account.id} can't commit to {top}: it is not in a zone {account.id} can write"

    cwd = hook_input.get("cwd")
    reason = guard.account_block(command, cwd if isinstance(cwd, str) else None, account.id, can_write)
    if reason is None:
        return guard.ALLOW, ""
    return guard.BLOCK, f"BLOCKED: {reason}."


CLAUDE_MD_REFRESHED = "CLAUDE.md re-rendered for the approved access"


def _refresh_claude_md(vault: Path, manifest, account: str) -> bool:
    """Re-render `account`'s CLAUDE.md when the render from the approved lock
    differs from the file; returns whether it wrote. Claude Code has already
    read the old file for this session, so the caller tells the agent. Fails
    open: the error goes to the refusal log, a fixed line to stderr."""
    from erudition import bootstrap

    try:
        return bootstrap.refresh_scope_claude_md(vault, manifest, account)
    except Exception as exc:  # noqa: BLE001
        print(f"CLAUDE.md not refreshed: {_scoped_error(exc, account, 'claude-md', vault)}", file=sys.stderr)
        return False


def _refresh_deny_rules(vault: Path, account: str | None = None) -> None:
    """Rewrite the work accounts' deny rules from the approved lock; a
    no-op when the lock and the repos under projects_root haven't changed.
    Run by `account`'s scoped hook, it reports only how many of that
    account's rules changed: the rules name other accounts and their repos."""
    import contextlib
    import io

    from erudition import access, denyrules

    quiet = io.StringIO()
    try:
        with contextlib.redirect_stderr(quiet) if account else contextlib.nullcontext():
            changes = denyrules.refresh(vault)
    except Exception as exc:  # noqa: BLE001
        shown = _scoped_error(exc, account, "deny rules", vault) if account else exc
        print(f"deny rules not refreshed: {shown}", file=sys.stderr)
        return
    if account:
        mine = [c for c in changes if c.account == account]
        if mine:
            print(f"deny rules: {len(mine)} change(s) for {account}", file=sys.stderr)
        if f"deny rules for {account} not updated" in quiet.getvalue():
            print(f"deny rules for {account} not updated: {access.CONFIG_ERROR}", file=sys.stderr)
        return
    for change in changes:
        print(f"deny rule {'added' if change.added else 'removed'} for {change.account}: {change.rule}", file=sys.stderr)


def _ticket_gate(hook_input: dict) -> tuple[int, str]:
    from erudition import gate

    return gate.check(hook_input)


_PRE_TOOL_USE_HOOKS = {"git-guard": _git_guard, "ticket-gate": _ticket_gate}


def _run_pre_tool_use(subcommand: str, stdin_text: str | None) -> int:
    """PreToolUse hooks speak in exit codes: 0 allows the tool call, 2 blocks
    it and shows stderr to Claude. Their own failures always allow: a broken
    guard must never stop work. Nothing goes to stdout.
    """
    try:
        hook_input = _parse_hook_input(_read_stdin() if stdin_text is None else stdin_text)
        exit_code, message = _PRE_TOOL_USE_HOOKS[subcommand](hook_input)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        print(f"erudition hook {subcommand} failed (allowing): {exc}", file=sys.stderr)
        return 0
    if message:
        print(message, file=sys.stderr)
    return exit_code


def _active_scope(requested: str | None, hook_input: dict, surface: str) -> str | None:
    """The scope hook `surface` runs as (None: personal), decided by the
    account it runs under (access.current_account) and narrowed by
    `--scope`. Raises ScopeRefused, logged as a refusal when the vault is
    known, when the hook must do nothing."""
    from erudition import access, refusals

    vault: Path | None = None
    lock: access.AccessTable | access.LockProblem
    try:
        vault = _access_vault()
        lock = access.load_lock(vault)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        print(f"account check without a vault: {exc}", file=sys.stderr)
        lock = access.LockProblem("unreadable", f"no vault: {exc}")
    transcript = hook_input.get("transcript_path")
    account = access.current_account(vault or Path("."), transcript if isinstance(transcript, str) else None,
                                     lock=lock)
    try:
        return access.run_as(account, requested, lock, hook=True)
    except access.AccessRefused as exc:
        if vault is not None:
            rule = f"lock: {lock.kind}" if isinstance(lock, access.LockProblem) else exc.detail
            refusals.record(vault, account=requested or account.id, action="use", path="", zone=None,
                            rule=rule, surface=surface)
        raise


def run_hook_cli(argv: list[str], stdin_text: str | None = None) -> int:
    """Dispatch `erudition hook <subcommand>`, print the resulting JSON
    envelope to stdout, and always return 0 — a hook that fails to run
    should never block a session or a turn.

    argv is the subcommand tail, e.g. ["hook", "session-start"].

    The guards run even in automation runs. Every other hook does nothing
    in the digest's own `claude -p` child (ERU_AUTOMATION=1): no render,
    sync, pull or commit, whatever settings level installed the hook. The
    session-start lines come before the note, since they may pull.

    stdin_text is the hook JSON Claude Code sends (session_id,
    transcript_path, cwd, …); None means read it from stdin.

    Hooks resolve config themselves (with $CLAUDE_PROJECT_DIR) instead of
    importing erudition.server, whose import-time config can't see the
    project folder. SystemExit is still caught alongside Exception: the
    "always returns 0" contract is unconditional, not just for the failure
    modes this function already knows about by name. The failure is printed
    to stderr rather than silently vanishing, for the same observability
    reason as stop_payload above.
    """
    from erudition.scope import ScopeRefused

    argv, requested = _scope_from_argv(argv)
    subcommand = argv[1] if len(argv) > 1 else None
    if subcommand == "git-guard":
        return _run_pre_tool_use(subcommand, stdin_text)
    if subcommand not in _PRE_TOOL_USE_HOOKS and os.environ.get("ERU_AUTOMATION") == "1":
        print(json.dumps({}))
        return 0
    if stdin_text is None:
        stdin_text = _read_stdin()
    try:
        scope_name = _active_scope(requested, _parse_hook_input(stdin_text), subcommand or "<none>")
    except ScopeRefused as exc:
        if subcommand in _PRE_TOOL_USE_HOOKS:
            return 0
        why = f" ({exc.detail})" if exc.detail != str(exc) else ""
        print(f"erudition hook {subcommand}: {exc}{why}", file=sys.stderr)
        print(json.dumps({}))
        return 0
    if scope_name:
        return _run_scoped(subcommand, scope_name, stdin_text)
    if subcommand in _PRE_TOOL_USE_HOOKS:
        return _run_pre_tool_use(subcommand, stdin_text)
    payload: dict = {}
    try:
        if subcommand == "session-start":
            config = _hook_config()
            lines = _session_lines(config)
            _refresh_deny_rules(config.vault_path)
            note = _render_session_note(config, lines)
            _automation_at_start(config, lines)
            payload = session_start_payload(config.vault_path, note, lines)
        elif subcommand == "session-end":
            hook_input = _parse_hook_input(_read_stdin() if stdin_text is None else stdin_text)
            _session_end(hook_input)
            _refresh_deny_rules(_hook_config().vault_path)
        elif subcommand == "stop":
            config = _hook_config()
            hook_input = _parse_hook_input(_read_stdin() if stdin_text is None else stdin_text)
            payload = stop_payload(
                lambda: _sync_vault_memory(config, hook_input.get("transcript_path"))
            )
            message = _lint_at_stop(config)
            if message:
                payload["systemMessage"] = message
            _dashboard_at_stop(config)
            _refresh_deny_rules(config.vault_path)
            scan_message = _git_sync_at_stop(config)
            if scan_message:
                payload["systemMessage"] = "\n".join(x for x in (payload.get("systemMessage"), scan_message) if x)
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        print(f"erudition hook {subcommand or '<none>'} failed: {exc}", file=sys.stderr)
        payload = {}

    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(run_hook_cli(sys.argv[1:]))
