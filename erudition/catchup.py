"""`catch-up`, the program behind a session's start: it fetches what the other
machines pushed and merges it, so that no start waits for the network (v23 D14).

A start merges what was fetched before, writes down its wish and only then
looks whether a program runs (`at_start`). The program serves every wish that
it finds with a fetch that begins after it looked, and looks again once it has
let go of its lock, until there is none: so no start goes without a fetch that
began after it, and one program at a time is enough. Its lock is the outermost,
and nobody waits for a program that runs. The lock of one that was killed is
no reason to leave a wish: it is waited for until it can be taken over.

It outlives the session and is started once for any number of them. A wish
whose program was killed is served by the next one.
"""

from __future__ import annotations

import contextlib
import secrets
import subprocess
import time
from collections.abc import Callable, Iterator
from pathlib import Path

from erudition import arrivals, dailynote, git_utils, hook_account, launch, syncing
from erudition.config import EruditionConfig, from_machine
from erudition.vault import Vault

LOCK = "catch-up.lock"
START_WAIT_SECONDS = 1.0
WAIT_SECONDS = 120.0
LEFT_LOCK_SECONDS = 45.0
"""Longer than any lock outlasts its holder: it is taken over once nobody touched it for 30 seconds."""
_LOOK_SECONDS = 0.05
LEFT_UNDONE = "⚠️ git fetch failed: the program behind an earlier start ended before it was done"


def at_start(vault: Path, account: str | None = None) -> list[str]:
    """What the merge of what was fetched before says; the rest is left to
    the program, unless the branch follows none. Nothing when another sync
    holds the vault for longer than a moment: then the program merges that
    too."""
    lines = _merged(vault, account, START_WAIT_SECONDS)
    if not git_utils.has_upstream(vault):
        return lines
    wish = None
    try:
        was_left = arrivals.left_undone(vault)
        wish = _wish(vault)
        if syncing.holder(vault, LOCK) != "at work":
            lasting, is_all = arrivals.troubles(vault) if was_left else ([], False)
            if is_all and all(trouble.step != "fetch" for trouble in lasting):
                arrivals.keep(vault, "fetch", LEFT_UNDONE)
            launch.launch_catch_up(vault, account)
    except OSError as exc:
        arrivals.keep(vault, "fetch", f"⚠️ git fetch failed: it couldn't be started ({exc})")
        if wish:
            _served(wish)
    return lines


def catch_up(hook_input: dict) -> dict:
    """What it says goes into a file that any account may read, and an error
    may name another one, so only its kind is told."""
    try:
        return _serve(from_machine(), None)
    except Exception as exc:  # noqa: BLE001
        hook_account.err(f"erudition hook catch-up failed: {type(exc).__name__}")
        return {}


def scope_catch_up(name: str, hook_input: dict) -> dict:
    return _serve(from_machine(), name)


def _wish(vault: Path) -> Path:
    folder = arrivals.folder(vault)
    dailynote.ensure_workdir(folder.parent)
    folder.mkdir(exist_ok=True)
    wish = folder / f"{arrivals.WISH}{secrets.token_hex(8)}"
    wish.touch()
    return wish


def _served(wish: Path) -> None:
    with contextlib.suppress(OSError):
        wish.unlink()


def _serve(config: EruditionConfig, account: str | None) -> dict:
    """Until no wish is left. One that can't be deleted is served once."""
    vault = config.vault_path
    served: set[Path] = set()
    with contextlib.suppress(syncing.SyncBusy):
        while arrivals.wishes(vault) - served:
            with _only_one(vault):
                while wishes := arrivals.wishes(vault) - served:
                    _pull(config, account)
                    served |= wishes
                    for wish in wishes:
                        _served(wish)
    return {}


@contextlib.contextmanager
def _only_one(vault: Path) -> Iterator[None]:
    """Hold the program's lock. Raises SyncBusy as soon as another program is
    at work, since that one looks for wishes again. A lock that a killed one
    left is waited for."""
    until = time.monotonic() + LEFT_LOCK_SECONDS
    with contextlib.ExitStack() as held:
        while True:
            try:
                held.enter_context(syncing.lock(vault, 0, LOCK))
                break
            except syncing.SyncBusy:
                if syncing.holder(vault, LOCK) == "at work" or time.monotonic() >= until:
                    raise
                time.sleep(_LOOK_SECONDS)
        yield


def _pull(config: EruditionConfig, account: str | None) -> None:
    """One fetch, which holds no lock, and the merge of what is there then."""
    vault = config.vault_path
    if not Vault.of(config).manifest.git_sync_enabled:
        return
    warning = syncing.fetch(vault)
    if not vault.is_dir():
        return
    arrivals.keep(vault, "fetch", warning)
    _merged(vault, account, WAIT_SECONDS, hook_account.follow_the_lock_unseen)


def _merged(vault: Path, account: str | None, wait: float, follow_the_lock: Callable[[Path], None] | None = None) -> list[str]:
    """Merge what was fetched and keep what stood in the way for the sessions
    to come. Notes that nobody has committed yet are no news: the Stop that
    commits them merges too. `follow_the_lock`: as `syncing.merge_fetched`
    takes it."""
    said: list[str] = []
    try:
        with syncing.lock(vault, wait):
            said = git_utils.undo_cut_off_merge(vault)
            for line in said:
                arrivals.keep(vault, "cut-off", line)
            merge = git_utils.merge_unless_open(vault, account, follow_the_lock)
    except syncing.SyncBusy:
        return said
    except (OSError, subprocess.TimeoutExpired) as exc:
        merge = git_utils.Merge("refused", f"⚠️ git sync skipped: {git_utils._not_run(exc, 'a git command timed out')}")
    if merge.uncommitted:
        return said
    arrivals.keep(vault, "merge", merge.detail or None)
    return said + merge.lines
