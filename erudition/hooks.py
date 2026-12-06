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

This is deliberately Claude-Code-specific and optional, layered on top of
the core MCP server, not a change to the client-agnostic MCP surface. See
the README's "Optional: Claude Code hook integration" section for the
ready-to-copy settings.json snippet.
"""

from __future__ import annotations

import json
import os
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


def _sync_vault_memory(config, transcript_path: str | None) -> tuple[bool, str]:
    """The Stop hook's memory sync: the configured local folder, else the
    `memory` folder beside this session's transcript.
    """
    from erudition import memory_sync

    target = memory_sync.destination(config.local_memory_dir, transcript_path, config.vault_path)
    memory_dir = config.vault_path / config.memory_folder
    return memory_sync.mirror(memory_dir, target, config.memory_folder)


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
    return lines


def _inside(child: str, parent: Path) -> bool:
    try:
        return Path(child).resolve().is_relative_to(Path(parent).resolve())
    except (OSError, ValueError):
        return False


def _launch(argv: list[str], vault: Path) -> None:
    """Start a detached digest. A module attribute so tests can swap it."""
    from erudition.launch import launch_detached

    launch_detached(argv, vault)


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
    from erudition.pending import _section

    try:
        lines = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n")
    except OSError:
        return False
    bounds = _section(lines, "Log")
    if bounds is None:
        return False
    return any(
        line.strip() not in ("", "-") and not line.lstrip().startswith("###")
        for line in lines[bounds[0] + 1 : bounds[1]]
    )


def _upgrade_hint(version: str) -> str:
    """How to install `version`. On Windows a running `erudition` (every open
    Claude session holds one) locks its .exe, and the install fails halfway."""
    if sys.platform == "win32":
        return f"close all Claude sessions, then run uv tool install --force erudition-mcp=={version}"
    return f"run uv tool install erudition-mcp=={version}"


def _git_guard(hook_input: dict) -> tuple[int, str]:
    from erudition import guard

    return guard.check(hook_input)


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
    subcommand = argv[1] if len(argv) > 1 else None
    if subcommand in _PRE_TOOL_USE_HOOKS:
        return _run_pre_tool_use(subcommand, stdin_text)
    payload: dict = {}
    if os.environ.get("ERU_AUTOMATION") == "1":
        print(json.dumps(payload))
        return 0

    try:
        if subcommand == "session-start":
            config = _hook_config()
            lines = _session_lines(config)
            note = _render_session_note(config, lines)
            _automation_at_start(config, lines)
            payload = session_start_payload(config.vault_path, note, lines)
        elif subcommand == "session-end":
            hook_input = _parse_hook_input(_read_stdin() if stdin_text is None else stdin_text)
            _session_end(hook_input)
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
