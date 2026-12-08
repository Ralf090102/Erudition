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

from erudition.config import EruditionConfig
from erudition.lint import parse_frontmatter
from erudition.manifest import Manifest, ScopeSpec, path_under

DEFAULT_PROJECTS_ROOT = "01-Projects"

FolderCover = Literal["inside", "contains", "outside"]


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


AccountKind = Literal["personal", "scope", "foreign"]


class ScopeRefused(ScopeError):
    """Raised when a hook must do nothing: it asks for personal mode, or for
    another scope, from an account that isn't the personal one."""


@dataclass(frozen=True)
class Account:
    """The Claude account a hook runs under. `scope` names the scope whose
    config folder it is; "foreign" is a config folder that is neither the
    personal one nor any scope's."""

    kind: AccountKind
    scope: str | None = None


PERSONAL = Account("personal")


def personal_config_dir() -> Path:
    """Claude Code's default config folder, the personal account's."""
    return Path.home() / ".claude"


def same_folder(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(a.expanduser())) == os.path.normcase(os.path.abspath(b.expanduser()))


def inside(child: Path, parent: Path) -> bool:
    try:
        return child.expanduser().resolve().is_relative_to(parent.expanduser().resolve())
    except (OSError, ValueError):
        return False


def scope_config_dirs(manifest: Manifest, vault_path: Path) -> dict[str, Path]:
    """Every scope's config folder on this host, by scope name."""
    host = manifest.current_host()[1]
    found: dict[str, Path] = {}
    for name, spec in manifest.scopes.items():
        folder = Scope(spec, vault_path).config_dir(host)
        if folder is not None:
            found[name] = folder
    return found


def env_config_dir() -> Path | None:
    raw = (os.environ.get("CLAUDE_CONFIG_DIR") or "").strip()
    return Path(raw).expanduser() if raw else None


def account_of(manifest: Manifest | None, vault_path: Path, transcript_path: str | None = None) -> Account:
    """The account this process runs under: the scope whose config folder
    CLAUDE_CONFIG_DIR names or holds the session transcript; else "foreign"
    when CLAUDE_CONFIG_DIR names a folder other than ~/.claude; else
    personal. With no manifest (unreadable), any non-personal
    CLAUDE_CONFIG_DIR is foreign."""
    env_dir = env_config_dir()
    transcript = Path(transcript_path) if transcript_path else None
    if manifest is not None:
        for name, folder in scope_config_dirs(manifest, vault_path).items():
            if env_dir is not None and same_folder(env_dir, folder):
                return Account("scope", name)
            if transcript is not None and inside(transcript, folder):
                return Account("scope", name)
    if env_dir is not None and not same_folder(env_dir, personal_config_dir()):
        return Account("foreign")
    return PERSONAL


def hook_scope(requested: str | None, account: Account) -> str | None:
    """The scope a hook runs as (None: personal). A requested scope may
    narrow the personal or a foreign account; a scope's account runs only
    as itself. Raises ScopeRefused when the hook must do nothing."""
    if account.kind == "scope":
        if requested == account.scope:
            return requested
        asked = f"scope {requested!r}" if requested else "personal mode"
        raise ScopeRefused(f"{asked} skipped: this Claude account belongs to scope {account.scope}")
    if account.kind == "foreign" and not requested:
        raise ScopeRefused("personal mode skipped: CLAUDE_CONFIG_DIR is not the personal Claude account")
    return requested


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
