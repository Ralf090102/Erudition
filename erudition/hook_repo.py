"""`repo-start` and `repo-stop`: a personal session in any repo but the vault
pulls the vault when it starts and syncs it after each turn."""

from __future__ import annotations

import os
from pathlib import Path

from erudition import hook_inputs, hook_start, syncing
from erudition.config import from_machine
from erudition.hook_account import inside, session_context


def _in_the_vault(hook_input: dict, vault: Path) -> bool:
    """Whether the session's project is the vault, whose own hooks then sync
    it. The project folder decides, not where the session has since gone:
    Claude Code loads a project's hooks once."""
    project = os.environ.get("CLAUDE_PROJECT_DIR") or hook_input.get("cwd") or os.getcwd()
    return inside(project, vault)


REPO_SYNC_WAIT_SECONDS = 5


def repo_start(hook_input: dict) -> dict:
    """A personal session starts in a repo: pull the vault. Says something
    only when the user has to act, about the thread's page, or what the
    project's note, as pulled, declares for every session."""
    config = from_machine()
    if _in_the_vault(hook_input, config.vault_path):
        return {}
    warning = syncing.pull(config, wait=REPO_SYNC_WAIT_SECONDS, back_off=True)
    lines = [f"⚠️ Vault not pulled: {' '.join(warning.split())}"] if warning else []
    lines += hook_start.page_line(config.vault_path, hook_input)
    lines += hook_inputs.at_start(config, hook_input)
    return session_context("\n".join(lines) + "\n") if lines else {}


def repo_stop(hook_input: dict) -> dict:
    """A personal session's turn ends in a repo: sync the vault when it has
    something to send. A problem is one line, said when it is new: not while
    the previous sync already ended with it. A sync that is already running
    carries this change, or the next turn does."""
    config = from_machine()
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


def scope_repo_hook(name: str, hook_input: dict) -> dict:
    """The repo hooks are the personal account's."""
    return {}
