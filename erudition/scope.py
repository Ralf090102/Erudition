"""Scopes: a named slice of the vault for a work or client Claude account.

`ERUDITION_SCOPE` picks the account; unset means personal mode, where
nothing here applies. The MCP server, the hooks and the digest ask every
access question through `AccountView`; `Scope` is the account as the scope
steps of `bootstrap` and `doctor` take it (`bootstrap.approved_scope`).
"""

from __future__ import annotations

import os
import posixpath
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from erudition.access import AccessRefused as ScopeRefused
from erudition.access import AccessTable, Action, Decision, decide, zone_of
from erudition.access import _project_notes as project_notes
from erudition.access import env_config_dir, inside, personal_config_dir, same_folder
from erudition.manifest import ScopeSpec, path_under

DEFAULT_PROJECTS_ROOT = "01-Projects"

__all__ = ["ScopeRefused", "env_config_dir", "inside", "personal_config_dir", "same_folder"]


class ScopeError(RuntimeError):
    """Raised when ERUDITION_SCOPE names a scope the manifest doesn't declare."""


def normalise(rel: str | Path) -> str | None:
    """A vault-relative path in canonical form ("" for the vault root), or
    None when it is absolute or climbs out of the vault."""
    text = str(rel).strip().replace("\\", "/")
    if text.startswith("/") or re.match(r"[A-Za-z]:", text):
        return None
    clean = posixpath.normpath(text) if text else "."
    if clean == ".." or clean.startswith("../"):
        return None
    return "" if clean == "." else clean


@dataclass(frozen=True)
class Scope:
    spec: ScopeSpec
    vault_path: Path

    @property
    def name(self) -> str:
        return self.spec.name

    def writable(self, rel: str | Path) -> bool:
        """True only under a `notes` folder, as written and with links followed."""
        clean = normalise(rel)
        if not clean or not _under_any(clean, self.spec.notes):
            return False
        vault = self.vault_path.resolve()
        try:
            return _under_any((vault / clean).resolve().relative_to(vault).as_posix(), self.spec.notes)
        except (OSError, ValueError, RuntimeError):
            return False

    def projects(self, projects_root: str = DEFAULT_PROJECTS_ROOT) -> list[str]:
        """Project note names the scope may log to: every writable
        `<dir>/<dir>.md` with `type: project`, one or two folders below the
        projects root, whose name no note outside the scope's `notes` folders
        shares (a Log line names its project by `[[name]]` only, so a shared
        name would let the scope see and resolve the other note's lines).
        Read from disk on every call."""
        found = [Path(note).stem for note in project_notes(self.vault_path, projects_root) if self.writable(note)]
        if not found:
            return found
        taken = {stem for rel, stem in _notes(self.vault_path) if not _under_any(rel, self.spec.notes)}
        return [name for name in found if name.casefold() not in taken]


def _under_any(rel: str, entries: tuple[str, ...]) -> bool:
    return any(path_under(rel, entry) for entry in entries)


def _notes(vault: Path) -> Iterator[tuple[str, str]]:
    """(vault-relative path, casefolded stem) of every `.md` file outside
    dot folders."""
    for dirpath, dirnames, filenames in os.walk(vault):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        rel_dir = Path(dirpath).relative_to(vault).as_posix()
        for filename in filenames:
            if filename.endswith(".md"):
                yield filename if rel_dir == "." else f"{rel_dir}/{filename}", filename[:-3].casefold()


def requested_account() -> str | None:
    """The account a process asks to run as: ERUDITION_SCOPE, which only
    narrows (`access.run_as`), or None."""
    return (os.environ.get("ERUDITION_SCOPE") or "").strip() or None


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

    def covers_folder(self, rel: str | Path) -> Literal["inside", "contains", "outside"]:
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
        candidates = project_notes(self.vault_path, projects_root)
        if not candidates:
            return []
        by_stem: dict[str, list[str]] = {}
        for rel, stem in _notes(self.vault_path):
            by_stem.setdefault(stem, []).append(rel)
        stems = [Path(c).stem.casefold() for c in candidates]
        return [
            Path(note).stem
            for note, stem in zip(candidates, stems, strict=True)
            if stems.count(stem) == 1
            and all(zone_of(self.table, rel) == zone_of(self.table, note) for rel in by_stem.get(stem, []))
            and self.may(note, "log")
        ]

    def project_named(self, name: str, projects_root: str = DEFAULT_PROJECTS_ROOT) -> str | None:
        """The loggable project `name` refers to, as its note's own name, or
        None. Names compare case-insensitively, like `access.decide_log`."""
        wanted = name.strip().casefold()
        return next((p for p in self.projects(projects_root) if p.casefold() == wanted), None)

    def deny_count(self) -> int:
        return len(self.table.accounts[self.account].deny)
