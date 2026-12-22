"""Which project note a folder on this machine belongs to."""

from __future__ import annotations

import os
from pathlib import Path

from erudition import git_utils


def repo_of(manifest, cwd: str) -> tuple[str | None, Path | None]:
    """(folder name, checkout) of the repo under this host's projects_root
    that holds `cwd`, or (None, None). In a linked worktree, the name is its
    main checkout's and the checkout is the worktree."""
    from erudition.gate import project_of

    root = (manifest.current_host()[1] or {}).get("projects_root")
    if not root or not cwd:
        return None, None
    judged, worktree = git_utils.in_projects_root(os.path.join(cwd, "x"), Path(root).expanduser())
    found = project_of(str(Path(root).expanduser()), str(judged))
    if found is None:
        return None, None
    return found[1], worktree or Path(found[0])


def index_project(view, root: str, projects: list[str]) -> str | None:
    """The account's top-level project: the depth-1 project among the
    folders it may log to, its professional zones first."""
    prefix = root.strip("/") + "/"
    professional = [z for z in view.table.zones.values() if z.kind == "professional"]
    ordered = [e for z in professional for e in z.notes] + list(view.zone_notes("log"))
    for entry in ordered:
        if entry not in view.zone_notes("log"):
            continue
        name = entry[len(prefix) :] if entry.startswith(prefix) else ""
        if name and "/" not in name and name in projects:
            return name
    return projects[0] if projects else None


def project_note(vault: Path, view, root: str, name: str):
    from erudition import lint

    base = root.strip("/")
    candidates = [f"{base}/{name}/{name}.md"] + [
        f"{p.relative_to(vault).as_posix()}/{name}/{name}.md" for p in sorted((vault / base).glob("*")) if p.is_dir()
    ]
    for rel in candidates:
        path = vault / rel
        if (view is None or view.may(rel, "read")) and path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
            return lint.parse_note(rel, text, len(text.encode("utf-8")))
    return None


def project_by_repo(vault: Path, view, root: str, projects: list[str], repo: str) -> str | None:
    """The readable project whose note's `repo:` frontmatter names this repo
    folder (its last path part, without `.git`, case-insensitive), or None."""
    for name in projects:
        note = project_note(vault, view, root, name)
        value = note.frontmatter.get("repo") if note else None
        if not isinstance(value, str):
            continue
        last = value.strip().replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].removesuffix(".git")
        if last and last.casefold() == repo.casefold():
            return name
    return None
