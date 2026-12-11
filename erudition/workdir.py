"""The vault's `.erudition/` folder: everything Erudition derives per machine
(search index, lint and render caches, locks, digest state and log).

Nothing in it may be committed: it differs per machine and would conflict
the moment two machines share the vault. `ensure` creates the folder with a
`.gitignore` of `*`, so that holds even in a vault whose own `.gitignore`
doesn't list it and whose git sync runs `git add -A`.
"""

from __future__ import annotations

from pathlib import Path

NAME = ".erudition"


def ensure(folder: Path) -> Path:
    """Create `folder` (and parents). When it is a `.erudition` folder, also
    its `.gitignore`. Returns `folder`."""
    folder.mkdir(parents=True, exist_ok=True)
    ignore = folder / ".gitignore"
    if folder.name == NAME and not ignore.exists():
        try:
            ignore.write_text("# Derived, per machine: never commit.\n*\n", encoding="utf-8")
        except OSError:
            pass
    return folder
