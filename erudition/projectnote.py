"""Which project note a folder on this machine belongs to: the one place that
finds it. Hooks ask it too, so it loads nothing of the page."""

from __future__ import annotations

import os
from pathlib import Path

from erudition import access, gate, git_utils
from erudition.hook_account import inside
from erudition.vault import Vault

TYPE_CHECKING = False
if TYPE_CHECKING:
    from erudition import lint
    from erudition.access import AccountView
    from erudition.config import EruditionConfig
    from erudition.vaultscan import Scan


def project_of(config: EruditionConfig, cwd: str, view: AccountView | None, scan: Scan | None = None) -> lint.Note | None:
    """The note of the project a session in `cwd` works on: the one the
    repo's folder is mapped to, else the one whose `repo:` names it. None in
    the vault, outside the projects folder, and for a repo without one.
    `scan`: the vault's notes when the caller has them read."""
    declared = scan.setup.declared if scan else Vault.of(config)
    vault, manifest = config.vault_path, declared.manifest
    repo, _ = repo_of(manifest, cwd)
    code = Path((manifest.current_host()[1] or {}).get("projects_root") or "").expanduser()
    if not repo or inside(cwd, vault) or inside(str(vault), code / repo):
        return None
    interface = declared.interface
    root = interface.folders.projects if interface else access.DEFAULT_PROJECTS_NOTES
    names = view.projects(root) if view else [Path(rel).stem for rel in access._project_notes(vault, root, scan)]
    mapped = manifest.automation.project_for(repo)
    if scan is None:
        name = mapped if mapped in names else project_by_repo(vault, view, root, names, repo)
        return project_note(vault, view, root, name) if name else None
    named = (scan.derived_for(view) if view else scan.derived).once(
        ("named projects", root), None, lambda: {name: note_in(scan, view, root, name) for name in names})
    if mapped in names:
        return named[mapped]
    return next((note for note in named.values() if note and names_repo(note.frontmatter.get("repo"), repo)), None)


def repo_of(manifest, cwd: str) -> tuple[str | None, Path | None]:
    """(folder name, checkout) of the repo under this host's projects_root
    that holds `cwd`, or (None, None). In a linked worktree, the name is its
    main checkout's and the checkout is the worktree."""
    root = (manifest.current_host()[1] or {}).get("projects_root")
    if not root or not cwd:
        return None, None
    judged, worktree = git_utils.in_projects_root(os.path.join(cwd, "x"), Path(root).expanduser())
    found = gate.project_of(str(Path(root).expanduser()), str(judged))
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


def note_in(scan: Scan, view: AccountView | None, root: str, name: str) -> lint.Note | None:
    """`project_note` in the notes the caller has read. Raises
    OSError for one that is there and can't be read, as that does."""
    base = root.strip("/")
    try:
        folders = access._folders_in(scan, Path(base))
    except OSError:
        folders = []
    for folder in (base, *(path.as_posix() for path in folders)):
        rel = f"{folder}/{name}/{name}.md"
        if (view is None or view.may(rel, "read")) and scan.has(rel):
            return scan.note(rel)
    return None


def names_repo(value: object, repo: str) -> bool:
    """Whether a note's `repo:` names this repo folder (its last path part,
    without `.git`, case-insensitive)."""
    last = str(value).strip().replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].removesuffix(".git") if isinstance(value, str) else ""
    return bool(last) and last.casefold() == repo.casefold()


def project_by_repo(vault: Path, view, root: str, projects: list[str], repo: str) -> str | None:
    """The readable project whose note's `repo:` frontmatter names this repo
    folder, or None."""
    for name in projects:
        note = project_note(vault, view, root, name)
        if note and names_repo(note.frontmatter.get("repo"), repo):
            return name
    return None
