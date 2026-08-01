"""Best-effort git durability for Erudition writes.

When a vault opts into `auto_commit`, every write is followed by a small,
distinctly-tagged commit — never a blocking or transactional one. A failed
commit (git not installed, vault isn't a repo, index-lock contention with
another auto-committer such as obsidian-git) must never fail or roll back
the write itself; it's surfaced as a warning string appended to the tool's
return value instead. See WHY.md's "Write safety: durability, not locking"
section for the full reasoning.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

_GIT_TIMEOUT_SECONDS = 10


def commit_write(vault_path: Path, vault_relative_path: str, action: str) -> str | None:
    """Best-effort `git add` + `git commit` for a single written note.

    Returns None on success, or a short human-readable warning string on failure.
    Never raises — a broken git setup should never block a write from succeeding.
    """
    message = f"erudition: {action} {vault_relative_path}"
    try:
        add = subprocess.run(
            ["git", "-C", str(vault_path), "add", "--", vault_relative_path],
            capture_output=True,
            text=True,
            timeout=_GIT_TIMEOUT_SECONDS,
        )
        if add.returncode != 0:
            return f"auto-commit skipped: git add failed ({add.stderr.strip() or 'unknown error'})"

        commit = subprocess.run(
            ["git", "-C", str(vault_path), "commit", "-m", message],
            capture_output=True,
            text=True,
            timeout=_GIT_TIMEOUT_SECONDS,
        )
        if commit.returncode != 0:
            stderr = commit.stderr.strip() or commit.stdout.strip() or "unknown error"
            return f"auto-commit skipped: git commit failed ({stderr})"
        return None
    except FileNotFoundError:
        return "auto-commit skipped: git is not installed or not on PATH"
    except subprocess.TimeoutExpired:
        return "auto-commit skipped: git command timed out (possible lock contention)"
    except OSError as exc:
        return f"auto-commit skipped: {exc}"
