"""`repo-start` and `repo-stop`: a personal session in any repo but the vault
has the vault pulled when it starts and syncs it after each turn."""

from __future__ import annotations

from erudition import hook_inputs, hook_start, syncing
from erudition.config import from_machine
from erudition.hook_account import is_in_the_vault, session_context


REPO_SYNC_WAIT_SECONDS = 5


def repo_start(hook_input: dict) -> dict:
    """A personal session starts in a repo: the vault gets what was fetched,
    and what is newer behind the start (`catchup`). Says something only when
    the user has to act, when a session that goes on has newer notes, about
    the thread's page, or what the project's note declares for every session."""
    config = from_machine()
    if is_in_the_vault(hook_input, config.vault_path):
        return {}
    try:
        lines = hook_start.arrived(config, hook_input, is_for_a_repo=True).lines
    except Exception as exc:  # noqa: BLE001
        lines = [f"⚠️ Vault not pulled: {' '.join(syncing._failure(exc).split())}"]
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
    if is_in_the_vault(hook_input, vault) or syncing.nothing_to_send(vault):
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
