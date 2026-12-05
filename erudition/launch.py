"""Start `erudition digest` in the background, detached from the hook.

SessionEnd must return quickly, and the summariser takes seconds per
session, so the hooks only launch the digest and leave. The child outlives
the hook (and the Claude Code process): on Windows it gets a hidden console
(shared by the claude and git processes it starts, so no window opens), its
own process group, and breaks away from the hook's job object when the job
allows it; on POSIX it starts a new session. Its output is appended to
`.erudition/digest.log` in the vault, trimmed to the last 200 lines.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from erudition.workdir import ensure as ensure_workdir

LOG_NAME = "digest.log"
_KEEP_LINES = 200


def _trim(log: Path) -> None:
    try:
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
    except OSError:
        return
    if len(lines) > _KEEP_LINES:
        log.write_text("".join(lines[-_KEEP_LINES:]), encoding="utf-8")


def digest_command(*args: str) -> list[str]:
    """`python -m erudition digest ...` with this interpreter: the same
    install the hook runs from, whatever is on PATH."""
    return [sys.executable, "-m", "erudition", "digest", *args]


def launch_detached(argv: list[str], vault: Path) -> None:
    log = Path(vault) / ".erudition" / LOG_NAME
    ensure_workdir(log.parent)
    _trim(log)
    out = log.open("a", encoding="utf-8")
    try:
        kwargs: dict = {
            "stdin": subprocess.DEVNULL,
            "stdout": out,
            "stderr": subprocess.STDOUT,
            "close_fds": True,
            # The vault the hook resolved (maybe from $CLAUDE_PROJECT_DIR),
            # so the digest can't fall back to a different one, or none.
            "env": {**os.environ, "ERUDITION_VAULT_PATH": str(vault)},
        }
        if sys.platform == "win32":
            # A hidden console, not DETACHED_PROCESS: a process with no
            # console makes Windows open a new, visible one for every console
            # program it starts (claude, git), which flashed up on screen.
            flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
            try:
                subprocess.Popen(argv, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, **kwargs)
                return
            except OSError:
                # The hook's job doesn't allow breakaway: still in its own
                # hidden console and process group, but inside the hook's
                # job, so a job that kills on close ends the digest too.
                subprocess.Popen(argv, creationflags=flags, **kwargs)
                return
        subprocess.Popen(argv, start_new_session=True, **kwargs)
    finally:
        out.close()
