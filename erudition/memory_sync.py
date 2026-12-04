"""Mirror a vault's memory folder into an agent's local memory folder.

Shared by the `sync_memory` MCP tool and the Stop hook. One-way, vault to
local: local markdown files with no vault counterpart are deleted, so the
local folder stays a true mirror.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path


def claude_project_slug(path: Path) -> str:
    """Claude Code's folder name for a project under ~/.claude/projects:
    the absolute path with every non-alphanumeric character turned into `-`
    (`D:\\GitHub\\Eru` → `D--GitHub-Eru`).
    """
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def destination(
    configured: Path | None, transcript_path: str | None, vault_path: Path
) -> Path:
    """Where the mirror goes, most specific first: the configured
    local_memory_dir; else the `memory` folder beside the session transcript
    Claude Code passes to hooks (exactly where it reads auto-memory from);
    else that same folder derived from the vault's path.
    """
    if configured is not None:
        return configured
    if transcript_path:
        return Path(transcript_path).parent / "memory"
    return Path.home() / ".claude" / "projects" / claude_project_slug(vault_path) / "memory"


def mirror(memory_dir: Path, target: Path, memory_folder: str) -> tuple[bool, str]:
    """Copy every markdown file under memory_dir into target, then delete
    target's markdown files that have no source. Returns (ok, message).

    Refuses, changing nothing, when memory_dir itself is missing: mirroring
    "nothing" would wipe the local folder, and a missing source folder means
    a broken clone or a wrong vault path, not an intentional cleanup.
    """
    if not memory_dir.is_dir():
        return False, f"sync refused: {memory_dir} missing"
    target.mkdir(parents=True, exist_ok=True)

    files = sorted(memory_dir.rglob("*.md"))
    vault_rel_paths = {note_path.relative_to(memory_dir) for note_path in files}
    for note_path in files:
        dest_path = target / note_path.relative_to(memory_dir)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(note_path, dest_path)

    for local_path in target.rglob("*.md"):
        if local_path.relative_to(target) not in vault_rel_paths:
            local_path.unlink()

    if not files:
        return True, f"No memory files found in {memory_folder}, nothing to sync."
    return True, f"Synced {len(files)} memory file(s) from {memory_folder} to {target}."
