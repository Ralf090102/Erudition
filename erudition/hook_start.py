"""`session-start`: what a session in the vault, or a work account's session in
any repo, is told first. What was fetched before is merged first, and
everything is then read as it is after that; what is newer comes in behind the
start (`catchup`), and the session's next message says so."""

from __future__ import annotations

import json
import os
from pathlib import Path

import erudition
from erudition import access, arrivals, brief, catchup, git_utils, hook_account, hook_digest, hook_inputs
from erudition.config import EruditionConfig, EruditionConfigError, configured_vault_path, from_project_folder
from erudition.hook_account import err, load_scope, one_at_a_time, refresh_deny_rules, scoped_error, session_context
from erudition.manifest import ManifestError, host_key, text_in
from erudition.pins import older
from erudition.vault import Vault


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
    return session_context(content) if content else {}


def _render_session_note(config, lines: list[str]) -> str:
    """The note SessionStart injects. With a note interface: render
    CURRENT.md and inject it; if the render fails, the last render with a
    warning, else the threads file alone. Without one: session_start_note,
    as before. Warnings are appended to `lines`."""
    interface = None
    try:
        interface = Vault.of(config).interface
    except Exception as exc:  # noqa: BLE001
        lines.append(f"⚠️ {exc}")
    if interface is None:
        return config.session_start_note

    from erudition import render

    target = interface.render.current
    try:
        manifest = Vault.of(config).manifest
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


def _pin_now(config) -> str | None:
    """The version the vault wants, by the files a pull may have just
    brought. A manifest that no longer loads is told where the note is rendered."""
    try:
        return Vault.of(config).pin.version
    except Exception as exc:  # noqa: BLE001
        err(f"the pin wasn't read: {type(exc).__name__}")
        return None


def arrived(config: EruditionConfig, hook_input: dict, view: access.AccountView | None = None, is_for_a_repo: bool = False) -> list[str]:
    """Merge what was fetched before and leave the network to the program
    behind the start, or, in a vault that has to wait for it, pull. Gives what
    the session is told of the other machines' notes: one that goes on,
    resumed or compacted, of all that came in since its last message, a new
    one in the vault of what this start brought.

    Whatever was read before counts for nothing afterwards, also when it says
    nothing: this start may have waited for another one's merge."""
    vault, account = config.vault_path, view.account if view else None
    if not Vault.of(config).manifest.git_sync_enabled:
        return []
    if not (git_utils.is_top_folder(vault) if is_for_a_repo else git_utils.is_git_repo(vault)):
        return []
    is_own = _is_the_machines(vault)
    waits = not is_own or (view is None and not is_for_a_repo and _tracks_a_render(config))
    said = one_at_a_time(vault, git_utils.sync_at_session_start, vault, account) if waits else catchup.at_start(vault, account)
    warnings = [line for line in said if line.startswith("⚠️")]
    if waits and not warnings:
        for step in ("fetch", "merge"):
            arrivals.keep(vault, step, None)
    here = hook_inputs.at_arrival(vault, hook_input if is_own else {}, view, warnings)
    pulled = here.news if here.goes_on else [] if view or is_for_a_repo else [line for line in said if line not in warnings]
    return [*pulled, *hook_inputs.said_of(here.troubles, view, not is_for_a_repo), *([] if view else here.tried_again)]


def _is_the_machines(vault: Path) -> bool:
    """Whether the vault is the one this machine is set up for: a session's
    messages ask that one, so in another its start has to bring the notes.
    So it has when that one is gone."""
    try:
        own = configured_vault_path()
    except EruditionConfigError:
        return False
    return own is not None and access.same_folder(own, vault)


def _tracks_a_render(config: EruditionConfig) -> bool:
    """Whether git tracks a file that the start renders. Its first line holds
    the minute and the machine, so one rendered before the merge conflicts
    each time another machine was first."""
    try:
        interface = Vault.of(config).interface
    except Exception:  # noqa: BLE001
        return False
    if interface is None:
        return False
    renders = [interface.render.current, interface.render.dashboard, interface.render.installed]
    return bool(git_utils.git_output(config.vault_path, "ls-files", "--", *filter(None, renders)))


def _status_lines(config, manifest, scoped: bool) -> list[str]:
    """The version pin and unknown host warnings. Only a manifest that lists
    hosts can be missing this one: a vault with no [hosts.*] doesn't nag
    every session. A scoped session gets the fixed SCOPE_STATUS strings
    instead of the details."""
    lines = []
    installed, pinned = erudition.__version__, _pin_now(config)
    if pinned and older(installed, pinned):
        from erudition.doctor import UPGRADE
        from erudition.updates import this_install
        from erudition.versions import held_back

        if held := held_back(pinned):
            lines.append(
                hook_account.scope_status("held_back", held=held, installed=installed)
                if scoped
                else f"↷ Erudition {held} is held back on this machine; {installed} is in use"
            )
        elif this_install().home is not None:
            ready = hook_account.scope_status("ready", installed=installed, pin=pinned)
            lines.append(ready if scoped else f"⚠️ {ready.rstrip('.')}, or {UPGRADE}.")
        else:
            lines.append(
                hook_account.scope_status("version", installed=installed, pin=pinned)
                if scoped
                else f"⚠️ Erudition {installed} is installed but this vault pins {pinned}: {UPGRADE}"
            )
    key, section = manifest.current_host()
    if manifest.hosts and section is None:
        lines.append(
            hook_account.scope_status("host", host=key)
            if scoped
            else f"⚠️ Host {key} is not in {config.manifest_path}: run erudition bootstrap"
        )
    return lines


def _session_lines(config, hook_input: dict) -> list[str]:
    """Lines to append after the session-start note: what the start's merge
    says, then `_status_lines` by the manifest as it is after it, then the
    doctor line. Never raises: a broken manifest becomes a warning itself.
    """
    lines: list[str] = []
    try:
        lines += arrived(config, hook_input)
        manifest = Vault.of(config).manifest
    except ManifestError as exc:
        return [*lines, f"⚠️ {exc}"]
    lines += _status_lines(config, manifest, scoped=False)
    from erudition import doctor

    line = doctor.doctor_line_for(config.vault_path, None, quiet_when_missing=not manifest.hosts)
    return lines + [line] if line else lines


def session_start(hook_input: dict) -> dict:
    """The session-start lines come before the note, since they may merge."""
    config = from_project_folder()
    lines = _session_lines(config, hook_input)
    refresh_deny_rules(config.vault_path)
    note = _render_session_note(config, lines)
    hook_digest.automation_at_start(config, lines)
    page = page_line(config.vault_path, hook_input)
    return session_start_payload(config.vault_path, note, [*lines, *page])


def page_line(vault: Path, hook_input: dict, account: str = access.PERSONAL) -> list[str]:
    """What a session in a T3 Code thread is told about its page."""
    from erudition import threadpage

    def report(exc: BaseException) -> None:
        err(f"page not opened: {exc if account == access.PERSONAL else scoped_error(exc, account, 'session-start', vault)}")

    said = threadpage.at_start(vault, hook_input, account, report)
    return [said] if said else []


def scope_session_start(name: str, hook_input: dict) -> dict:
    config, _, view = load_scope(name, "session-start")
    said = arrived(config, hook_input, view)
    config, manifest, view = load_scope(name, "session-start")
    lines = [*said, *_status_lines(config, manifest, scoped=True)]
    refresh_deny_rules(config.vault_path, name)
    _learn_t3_project(config.vault_path, name, hook_input)
    lines += _saved_answers(config.vault_path, name, view)
    if _hooks_out_of_date(view):
        lines.append(f"Erudition's hooks for this account are out of date: run `erudition bootstrap --yes --scope {name}` "
                     "from the personal account.")
    if _refresh_claude_md(config.vault_path, manifest, name):
        lines.append("CLAUDE.md re-rendered for the approved access")
    try:
        interface = Vault.with_manifest(config.vault_path, manifest).interface
        told = brief.scope_brief(config.vault_path, interface, manifest, view, hook_input.get("cwd") or os.getcwd())
    except Exception as exc:  # noqa: BLE001
        err(f"scope brief skipped: {scoped_error(exc, name, 'session-start', config.vault_path)}")
        told = f"Scope {name}"
    lines += page_line(config.vault_path, hook_input, name)
    lines += hook_inputs.at_start(config, hook_input, view)
    return session_context(told + "".join(f"\n{line}" for line in lines) + "\n")


def _learn_t3_project(vault: Path, name: str, hook_input: dict) -> None:
    """Fails open: the thread filter then hides this project's other threads."""
    from erudition import threads

    try:
        folder = os.environ.get("CLAUDE_PROJECT_DIR") or hook_input.get("cwd") or os.getcwd()
        threads.learn_own_thread(vault, Path(folder))
    except Exception as exc:  # noqa: BLE001
        err(f"T3 Code project not learned: {scoped_error(exc, name, 'session-start', vault)}")


def _saved_answers(vault: Path, name: str, view: access.AccountView) -> list[str]:
    """Filter what T3 Code answered that was saved before `thread-filter` could
    run. Fails open: the start goes on."""
    def report(exc: BaseException) -> None:
        err(f"saved answers not cleared: {scoped_error(exc, name, 'session-start', vault)}")

    try:
        from erudition import threads

        return threads.look_through_saved(view, report)
    except Exception as exc:  # noqa: BLE001
        report(exc)
        return []


def _hooks_out_of_date(view: access.AccountView) -> bool:
    """Whether the account's settings lack a hook this version installs, or
    have it in an older form. False when they can't be read: doctor says that."""
    from erudition import bootstrap

    folder = access.account_config_dir(view.table, view.account, host_key())
    try:
        settings = json.loads(text_in((folder / "settings.json").read_bytes())) if folder else None
    except (OSError, ValueError, RecursionError):
        return False
    return isinstance(settings, dict) and bool(bootstrap.scope_hooks_missing(settings, view.account, older_too=True))


def _refresh_claude_md(vault: Path, manifest, account: str) -> bool:
    """Re-render `account`'s CLAUDE.md when the render from the approved lock
    differs from the file; returns whether it wrote. Claude Code has already
    read the old file for this session, so the caller tells the agent. Fails
    open: the error goes to the refusal log, a fixed line to stderr."""
    from erudition import bootstrap

    try:
        return bootstrap.refresh_scope_claude_md(vault, manifest, account)
    except Exception as exc:  # noqa: BLE001
        err(f"CLAUDE.md not refreshed: {scoped_error(exc, account, 'claude-md', vault)}")
        return False
