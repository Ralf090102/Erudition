"""Scopes: a named slice of the vault for a work or client Claude account.

A scope (`[scopes.<name>]` in the machine manifest) can read and write its
`notes` folders and read its `shared` entries; nothing else in the vault
exists for it. `ERUDITION_SCOPE` picks the scope; unset means personal mode,
where nothing here applies. Every scope question the rest of Erudition asks
(may this path be read, written, which projects may be logged to, where the
scope's Claude config folder is) is answered by `Scope`.
"""

from __future__ import annotations

import os
import posixpath
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from erudition.access import (
    AccessRefused,
    AccessTable,
    Action,
    Decision,
    decide,
    env_config_dir,
    inside,
    personal_config_dir,
    same_folder,
    zone_of,
)
from erudition.access import _project_notes as project_notes
from erudition.config import EruditionConfig
from erudition.lint import parse_frontmatter
from erudition.manifest import Manifest, ScopeSpec, path_under

DEFAULT_PROJECTS_ROOT = "01-Projects"

FolderCover = Literal["inside", "contains", "outside"]

__all__ = [
    "AccessRefused", "AccountView", "Scope", "requested_account", "ScopeError", "ScopeRefused", "env_config_dir", "inside",
    "personal_config_dir", "resolve_scope", "same_folder", "scope_config_dirs",
]


class ScopeError(RuntimeError):
    """Raised when ERUDITION_SCOPE names a scope the manifest doesn't declare."""


def normalise(rel: str | Path) -> str | None:
    """A vault-relative path in canonical form ("" for the vault root), or
    None when it is absolute or climbs out of the vault."""
    text = str(rel).strip().replace("\\", "/")
    if text.startswith("/") or re.match(r"[A-Za-z]:", text):
        return None
    clean = posixpath.normpath(text) if text else "."
    if clean == "..":
        return None
    if clean.startswith("../"):
        return None
    return "" if clean == "." else clean


@dataclass(frozen=True)
class Scope:
    spec: ScopeSpec
    vault_path: Path

    @property
    def name(self) -> str:
        return self.spec.name

    def readable(self, rel: str | Path) -> bool:
        """True for a path under a `notes` folder or at/under a `shared` entry,
        both as written and with links followed."""
        return self._passes(rel, self.spec.notes + self.spec.shared)

    def writable(self, rel: str | Path) -> bool:
        """True only under a `notes` folder, as written and with links followed."""
        return self._passes(rel, self.spec.notes)

    def covers_folder(self, rel: str | Path) -> FolderCover:
        """How a folder argument relates to what the scope can read:
        "inside" a readable entry, "contains" one (an ancestor such as
        `01-Projects`, or the vault root), or wholly "outside"."""
        clean = normalise(rel)
        if clean is None:
            return "outside"
        if self.readable(clean):
            return "inside"
        entries = self.spec.notes + self.spec.shared
        if clean == "" or any(path_under(entry, clean) for entry in entries):
            return "contains"
        return "outside"

    def projects(self, projects_root: str = DEFAULT_PROJECTS_ROOT) -> list[str]:
        """Project note names the scope may log to: every writable
        `<dir>/<dir>.md` with `type: project`, one or two folders below the
        projects root, whose name no note outside the scope's `notes` folders
        shares (a Log line names its project by `[[name]]` only, so a shared
        name would let the scope see and resolve the other note's lines).
        Read from disk on every call."""
        root = self.vault_path / projects_root
        if not root.is_dir():
            return []
        found: list[str] = []
        for first in sorted(p for p in root.iterdir() if p.is_dir()):
            candidates = [first] + sorted(p for p in first.iterdir() if p.is_dir())
            for folder in candidates:
                note = folder / f"{folder.name}.md"
                rel = note.relative_to(self.vault_path).as_posix()
                if note.is_file() and self.writable(rel) and _is_project(note):
                    found.append(folder.name)
        if not found:
            return found
        taken = self._names_outside()
        return [name for name in found if name.casefold() not in taken]

    def _names_outside(self) -> set[str]:
        """Casefolded stems of the vault's `.md` files the scope can't write."""
        vault = Path(self.vault_path)
        names: set[str] = set()
        for dirpath, dirnames, filenames in os.walk(vault):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            rel_dir = Path(dirpath).relative_to(vault).as_posix()
            for filename in filenames:
                if not filename.endswith(".md"):
                    continue
                rel = filename if rel_dir == "." else f"{rel_dir}/{filename}"
                if not _under_any(rel, self.spec.notes):
                    names.add(filename[:-3].casefold())
        return names

    def config_dir(self, host_section: dict | None) -> Path | None:
        """This scope's Claude config folder: the host's
        `scope_config_dir.<name>` if set, else the scope's `config_dir`."""
        overrides = (host_section or {}).get("scope_config_dir") or {}
        raw = overrides.get(self.name) if isinstance(overrides, dict) else None
        raw = raw or self.spec.config_dir
        return Path(raw).expanduser() if raw else None

    def _passes(self, rel: str | Path, entries: tuple[str, ...]) -> bool:
        clean = normalise(rel)
        if clean is None or clean == "":
            return False
        if not _under_any(clean, entries):
            return False
        resolved = self._resolved(clean)
        return resolved is not None and _under_any(resolved, entries)

    def _resolved(self, clean: str) -> str | None:
        """The vault-relative path with symlinks and junctions followed, or
        None when it lands outside the vault."""
        vault = self.vault_path.resolve()
        try:
            return (vault / clean).resolve().relative_to(vault).as_posix()
        except (OSError, ValueError, RuntimeError):
            return None


def _under_any(rel: str, entries: tuple[str, ...]) -> bool:
    return any(path_under(rel, entry) for entry in entries)


def _is_project(note: Path) -> bool:
    try:
        text = note.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    return parse_frontmatter(text)[0].get("type") == "project"


ScopeRefused = AccessRefused


def scope_config_dirs(manifest: Manifest, vault_path: Path) -> dict[str, Path]:
    """Every scope's config folder on this host, by scope name."""
    host = manifest.current_host()[1]
    found: dict[str, Path] = {}
    for name, spec in manifest.scopes.items():
        folder = Scope(spec, vault_path).config_dir(host)
        if folder is not None:
            found[name] = folder
    return found


def requested_account() -> str | None:
    """The account a process asks to run as: ERUDITION_SCOPE, which only
    narrows (`access.run_as`), or None."""
    return (os.environ.get("ERUDITION_SCOPE") or "").strip() or None


def resolve_scope(config: EruditionConfig, manifest: Manifest) -> Scope | None:
    """The active scope, or None in personal mode (ERUDITION_SCOPE unset or
    empty). An undeclared name raises ScopeError listing the known ones."""
    if not config.scope:
        return None
    spec = manifest.scopes.get(config.scope)
    if spec is None:
        known = ", ".join(sorted(manifest.scopes)) or "(none declared)"
        raise ScopeError(
            f"Unknown scope {config.scope!r} (ERUDITION_SCOPE). Known scopes: {known}"
        )
    return Scope(spec=spec, vault_path=config.vault_path)


@dataclass(frozen=True)
class AccountView:
    """What one non-personal account may see and do in the vault, from its
    approved table (`access.table_for`). The MCP server, the hooks and the
    digest ask it every access question through `access.decide`."""

    account: str
    table: AccessTable
    vault_path: Path

    @property
    def name(self) -> str:
        return self.account

    def decision(self, rel: str | Path, action: Action) -> Decision:
        return decide(self.table, self.account, rel, action, self.vault_path)

    def may(self, rel: str | Path, action: Action) -> bool:
        return self.decision(rel, action).allowed

    def visible(self, paths: list[str]) -> list[str]:
        return [p for p in paths if self.may(p, "read")]

    def zone_notes(self, action: Action) -> tuple[str, ...]:
        """The `notes` entries of every zone the account holds `action` on."""
        account = self.table.accounts[self.account]
        return tuple(
            entry for zone in self.table.zones.values() if account.allows(zone.id, action) for entry in zone.notes
        )

    def covers_folder(self, rel: str | Path) -> FolderCover:
        """How a folder argument relates to what the account may read:
        "inside" a readable path, "contains" one (an ancestor, or the vault
        root), or wholly "outside"."""
        clean = normalise(rel)
        if clean is None:
            return "outside"
        if self.may(clean, "read"):
            return "inside"
        if clean == "" or any(path_under(entry, clean) for entry in self.zone_notes("read")):
            return "contains"
        return "outside"

    def projects(self, projects_root: str = DEFAULT_PROJECTS_ROOT) -> list[str]:
        """Project note names the account may log to (`access.decide_log`'s
        rule), found with one walk of the vault. Read from disk on every call."""
        vault = Path(self.vault_path)
        candidates = project_notes(vault, projects_root)
        if not candidates:
            return []
        by_stem: dict[str, list[str]] = {}
        for dirpath, dirnames, filenames in os.walk(vault):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            rel_dir = Path(dirpath).relative_to(vault).as_posix()
            for filename in filenames:
                if filename.endswith(".md"):
                    rel = filename if rel_dir == "." else f"{rel_dir}/{filename}"
                    by_stem.setdefault(filename[:-3].casefold(), []).append(rel)
        stems = [Path(c).stem.casefold() for c in candidates]
        found: list[str] = []
        for note, stem in zip(candidates, stems, strict=True):
            if stems.count(stem) != 1:
                continue
            zone = zone_of(self.table, note)
            if any(zone_of(self.table, rel) != zone for rel in by_stem.get(stem, [])):
                continue
            if self.may(note, "log"):
                found.append(Path(note).stem)
        return found

    def project_named(self, name: str, projects_root: str = DEFAULT_PROJECTS_ROOT) -> str | None:
        """The loggable project `name` refers to, as its note's own name, or
        None. Names compare case-insensitively, like `access.decide_log`."""
        wanted = name.strip().casefold()
        return next((p for p in self.projects(projects_root) if p.casefold() == wanted), None)

    def deny_count(self) -> int:
        return len(self.table.accounts[self.account].deny)
