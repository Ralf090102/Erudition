"""`session-end` and the digest's part of a vault session's start: launch the
digest for the session that just ended, the backfill, and the nudge lines."""

from __future__ import annotations

import datetime
import os
from pathlib import Path

from erudition.config import from_machine
from erudition.hook_account import err, inside, load_scope, refresh_deny_rules
from erudition.vault import Vault


def _launch(argv: list[str], vault: Path, env: dict[str, str] | None = None) -> None:
    """Start a detached digest, in the vault: an `erudition.toml` of the repo
    the hook runs in could name another manifest, and with it the
    summarizer's command line. A module attribute so tests can swap it."""
    from erudition.launch import launch_detached

    launch_detached(argv, vault, env, cwd=vault)


def _digest_session(hook_input: dict, config, manifest, account: str | None = None) -> None:
    """Launch the digest for the session that just ended, then the backfill,
    detached. For `account`, from its own transcripts folder; the digest
    (and the summarizer it starts) then runs without CLAUDE_CONFIG_DIR, on
    the personal login."""
    if not manifest.automation.enabled:
        return
    cwd = hook_input.get("cwd") or ""
    if cwd and inside(cwd, config.vault_path):
        return
    session_id = hook_input.get("session_id")
    if not session_id:
        err("erudition hook session-end: no session_id in the hook input; nothing digested")
        return
    from erudition.launch import digest_command

    transcript = hook_input.get("transcript_path")
    args = ["--session", str(session_id), *(["--transcript", str(transcript)] if transcript else []), "--then-backfill"]
    if account:
        env = {key: value for key, value in os.environ.items() if key != "CLAUDE_CONFIG_DIR"}
        _launch(digest_command(*args, "--scope", account), config.vault_path, env)
    else:
        _launch(digest_command(*args), config.vault_path)


def session_end(hook_input: dict) -> None:
    """Global SessionEnd. This fires in every repo, so the config is the
    machine's, never the repo's or $CLAUDE_PROJECT_DIR's."""
    config = from_machine()
    _digest_session(hook_input, config, Vault.of(config).manifest)
    refresh_deny_rules(config.vault_path)


def automation_at_start(config, lines: list[str], today=None) -> None:
    """Vault SessionStart with the digest on: launch the backfill and add
    nudge lines for pending drafts and an empty Log yesterday."""
    declared = Vault.of(config)
    try:
        if not declared.manifest.automation.enabled:
            return
        interface = declared.interface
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


def scope_session_end(name: str, hook_input: dict) -> None:
    """A scoped SessionEnd: digest this session from the scope's own
    transcripts folder, then backfill it."""
    config, manifest, _ = load_scope(name, "session-end")
    refresh_deny_rules(config.vault_path, name)
    _digest_session(hook_input, config, manifest, name)
