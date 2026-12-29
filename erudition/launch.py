"""Start `erudition digest`, the page's server, or the pull behind a session's
start, detached from the hook.

SessionEnd must return quickly, and the summariser takes seconds per
session, so the hooks only launch the digest and leave. The child outlives
the hook (and the Claude Code process): on Windows it gets a hidden console
(shared by the claude and git processes it starts, so no window opens), its
own process group, and breaks away from the hook's job object when the job
allows it; on POSIX it starts a new session. Its output is appended to
`.erudition/digest.log` (the server's to `ui.log`, the pull's to
`catch-up.log`) in the vault, trimmed to the last 200 lines.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from erudition.dailynote import ensure_workdir

LOG_NAME = "digest.log"
SERVER_LOG_NAME = "ui.log"
CATCH_UP_LOG_NAME = "catch-up.log"
_KEEP_LINES = 200


def _trim(log: Path) -> None:
    try:
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
    except OSError:
        return
    if len(lines) > _KEEP_LINES:
        log.write_text("".join(lines[-_KEEP_LINES:]), encoding="utf-8")


def _this_install() -> list[str]:
    """How the install that runs now is started. A version with a folder of
    its own goes by its path there, by which an upgrade sees that it is in
    use. `-P`, because a hook runs in a repo, whose own `erudition` folder
    must not be the one that is imported."""
    from erudition import versions

    folder = Path(sys.prefix)
    return versions.command(folder) if versions.home_of(folder) is not None else [sys.executable, "-P", "-m", "erudition"]


def digest_command(*args: str) -> list[str]:
    """`erudition digest ...` of the same install the hook runs from,
    whatever is on PATH."""
    return [*_this_install(), "digest", *args]


def launch_server(vault: Path) -> None:
    """Start the page's server. It prints no link. The vault is its folder: a
    worktree the server sits in could not be removed on Windows."""
    argv = [*_this_install(), "ui", "--background"]
    launch_detached(argv, vault, log_name=SERVER_LOG_NAME, cwd=vault)


def launch_catch_up(vault: Path, account: str | None) -> None:
    """Start the program that `catchup` describes, as `account` when that isn't
    the personal one. In the vault's folder, as the page's server is."""
    scope = ["--scope", account] if account else []
    if seen := os.environ.get("CATCHUP_SEEN"):
        with open(seen, "a") as out:
            out.write(os.environ.get("PYTEST_CURRENT_TEST", "?") + "\n")
    launch_detached([*_this_install(), "hook", "catch-up", *scope], vault, log_name=CATCH_UP_LOG_NAME, cwd=vault)


def launch_detached(
    argv: list[str], vault: Path, env: dict[str, str] | None = None, log_name: str = LOG_NAME, cwd: Path | None = None,
) -> subprocess.Popen[bytes]:
    """Start `argv` so it outlives the hook, logging to `.erudition/`. It gets
    the vault the hook resolved (maybe from $CLAUDE_PROJECT_DIR) as
    ERUDITION_VAULT_PATH, so the digest can't fall back to another one.
    `env` replaces the hook's environment when given. Gives the process, for
    which nobody waits here."""
    log = Path(vault) / ".erudition" / log_name
    ensure_workdir(log.parent)
    _trim(log)
    out = log.open("a", encoding="utf-8")
    try:
        kwargs: dict = {
            "stdin": subprocess.DEVNULL,
            "stdout": out,
            "stderr": subprocess.STDOUT,
            "close_fds": True,
            "cwd": cwd,
            "env": {**(os.environ if env is None else env), "ERUDITION_VAULT_PATH": str(vault)},
        }
        if sys.platform == "win32":
            # platform: DETACHED_PROCESS has no console, so Windows opens a visible one for each child (claude, git)
            flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
            try:
                return subprocess.Popen(argv, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, **kwargs)
            except OSError:
                # platform: the hook's Windows job forbids breakaway; a kill-on-close job then ends the digest too
                return subprocess.Popen(argv, creationflags=flags, **kwargs)
        else:
            return subprocess.Popen(argv, start_new_session=True, **kwargs)
    finally:
        out.close()
