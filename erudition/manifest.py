"""The per-vault machine manifest.

A vault can carry one TOML file (default `System/machines.toml`) that says
which Erudition version it expects, holds per-machine values (one section
per host), and lists what `erudition bootstrap` sets up and what
`erudition doctor` checks, and where the vault's note interface lives
(`[notes] interface`, read by `erudition.interface`). Every part is optional: a vault with no manifest
gets defaults and nothing is enabled.
"""

from __future__ import annotations

import functools
import os
import posixpath
import re
import socket
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from erudition.access import AccessTable

DEFAULT_MANIFEST_PATH = "System/machines.toml"


class ManifestError(RuntimeError):
    """Raised when a vault's manifest exists but can't be read."""


@dataclass(frozen=True)
class BootstrapSpec:
    """What `erudition bootstrap` sets up. Paths are vault-relative."""

    mcp: bool = False
    mcp_name: str = "erudition"
    claude_md_import: str | None = None
    skills_dir: str | None = None
    settings_fragment: str | None = None


DEFAULT_SUMMARIZER = "claude -p --model haiku --no-session-persistence --safe-mode --tools="


@dataclass(frozen=True)
class AutomationSpec:
    """The transcript digest's settings (`[automation]`). Off unless enabled."""

    enabled: bool = False
    projects: dict[str, str] = field(default_factory=dict)
    deny_terms: tuple[str, ...] = ()
    summarizer: str = DEFAULT_SUMMARIZER
    transcripts_dir: str = "~/.claude/projects"
    backfill_days: int = 2
    quiet_minutes: int = 15

    def project_for(self, folder: str) -> str | None:
        """The project note for a folder under projects_root, or None when it
        isn't allowlisted. Case-insensitive where the filesystem is (Windows,
        macOS)."""
        if folder in self.projects:
            return self.projects[folder]
        if sys.platform.startswith("linux"):
            return None
        lowered = folder.casefold()
        for name, note in self.projects.items():
            if name.casefold() == lowered:
                return note
        return None

    def transcripts_path(self, host_section: dict[str, str] | None) -> Path:
        raw = (host_section or {}).get("transcripts_dir") or self.transcripts_dir
        return Path(raw).expanduser()


@dataclass(frozen=True)
class ScopeDefaults:
    """`[scopes]` keys every named scope inherits unless it sets its own."""

    shared: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()
    claude_md: str | None = None


@dataclass(frozen=True)
class ScopeSpec:
    """One `[scopes.<name>]` block with the defaults already applied. Paths
    are vault-relative, forward slashes, no trailing slash."""

    name: str
    notes: tuple[str, ...]
    shared: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()
    claude_md: str | None = None
    config_dir: str | None = None


@dataclass(frozen=True)
class Manifest:
    erudition_version: str | None = None
    hosts: dict[str, dict[str, str]] = field(default_factory=dict)
    bootstrap: BootstrapSpec = field(default_factory=BootstrapSpec)
    git_sync_enabled: bool = False
    ticket_gate_exempt: list[str] = field(default_factory=list)
    check_commands: dict[str, str] = field(default_factory=dict)
    check_skills: dict[str, str] = field(default_factory=dict)
    check_untracked: list[str] = field(default_factory=list)
    notes_interface: str | None = None
    automation: AutomationSpec = field(default_factory=AutomationSpec)
    scope_defaults: ScopeDefaults = field(default_factory=ScopeDefaults)
    scopes: dict[str, ScopeSpec] = field(default_factory=dict)
    access_source: dict = field(default_factory=dict, repr=False, compare=False)

    @functools.cached_property
    def access(self) -> AccessTable:
        """The access table (`erudition.access`), from `[access]` or a v5
        `[scopes]` block. A v6 table is checked by `load_manifest`; one read
        from v5 is built here, so a v5 block v6 can't express fails only the
        callers that ask for access."""
        from erudition.access import load_access

        hosts = self.access_source.get("hosts", {})
        return load_access(self.access_source, hosts if isinstance(hosts, dict) else {})

    def host(self, key: str) -> dict[str, str] | None:
        """The [hosts.<key>] section, or None for a machine the manifest doesn't know."""
        return self.hosts.get(key)

    def current_host(self) -> tuple[str, dict[str, str] | None]:
        """(this machine's key, its section or None)."""
        key = host_key()
        return key, self.host(key)


def load_manifest(vault_path: Path, manifest_path: str = DEFAULT_MANIFEST_PATH) -> Manifest:
    """Read the vault's manifest. A missing file is valid and gives defaults."""
    path = Path(vault_path) / manifest_path
    if not path.is_file():
        return Manifest()
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as exc:
        raise ManifestError(f"Can't read the machine manifest {path}: {exc}") from exc

    boot = data.get("bootstrap", {})
    checks = data.get("checks", {})
    manifest = Manifest(
        erudition_version=data.get("erudition_version"),
        hosts={key: dict(values) for key, values in data.get("hosts", {}).items()},
        bootstrap=BootstrapSpec(
            mcp=bool(boot.get("mcp", False)),
            mcp_name=str(boot.get("mcp_name") or "erudition"),
            claude_md_import=boot.get("claude_md_import"),
            skills_dir=boot.get("skills_dir"),
            settings_fragment=boot.get("settings_fragment"),
        ),
        git_sync_enabled=bool(data.get("git_sync", {}).get("enabled", False)),
        ticket_gate_exempt=list(data.get("ticket_gate", {}).get("exempt", [])),
        check_commands=dict(checks.get("commands", {})),
        check_skills=dict(checks.get("skills", {})),
        check_untracked=list(checks.get("untracked", [])),
        notes_interface=data.get("notes", {}).get("interface") or None,
        automation=_automation(data.get("automation", {})),
        **parse_scopes(data.get("scopes", {})),
        access_source={key: data[key] for key in ("access", "accounts", "zones", "scopes", "hosts") if key in data},
    )
    if any(key in data for key in ("access", "accounts", "zones")):
        _ = manifest.access
    return manifest


def _automation(raw: object) -> AutomationSpec:
    if not isinstance(raw, dict):
        raise ManifestError("automation must be a table")
    defaults = AutomationSpec()

    def typed(key: str, kind: type, default):
        value = raw.get(key, default)
        if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
            raise ManifestError(f"automation.{key} must be a {kind.__name__}, got {value!r}")
        return value

    projects = raw.get("projects", {})
    if not isinstance(projects, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in projects.items()
    ):
        raise ManifestError("automation.projects must be a table of folder = \"Note\" strings")
    deny = raw.get("deny_terms", [])
    if not isinstance(deny, list) or not all(isinstance(t, str) for t in deny):
        raise ManifestError("automation.deny_terms must be a list of strings")
    return AutomationSpec(
        enabled=typed("enabled", bool, False),
        projects=dict(projects),
        deny_terms=tuple(t for t in deny if t.strip()),
        summarizer=typed("summarizer", str, defaults.summarizer),
        transcripts_dir=typed("transcripts_dir", str, defaults.transcripts_dir),
        backfill_days=typed("backfill_days", int, defaults.backfill_days),
        quiet_minutes=typed("quiet_minutes", int, defaults.quiet_minutes),
    )


_SCOPE_NAME = re.compile(r"[a-z0-9-]+")
_DEFAULT_KEYS = {"shared", "skills", "claude_md"}
_SCOPE_KEYS = _DEFAULT_KEYS | {"notes", "config_dir"}


def same_path_key(rel: str) -> str:
    """The form two vault-relative paths are compared in: case-insensitive
    where the filesystem is (Windows, macOS)."""
    return rel if sys.platform.startswith("linux") else rel.casefold()


def path_under(rel: str, folder: str) -> bool:
    """True when vault-relative `rel` is `folder` or inside it."""
    rel, folder = same_path_key(rel), same_path_key(folder)
    return rel == folder or rel.startswith(folder + "/")


def _scope_path(raw: object, where: str) -> str:
    """A `notes`/`shared` entry as a clean vault-relative path, or ManifestError."""
    if not isinstance(raw, str) or not raw.strip():
        raise ManifestError(f"{where}: entries must be non-empty strings, got {raw!r}")
    text = raw.strip().replace("\\", "/")
    if text.startswith("/") or re.match(r"[A-Za-z]:", text):
        raise ManifestError(f"{where}: {raw!r} must be vault-relative, not absolute")
    clean = posixpath.normpath(text)
    if clean == ".":
        raise ManifestError(f"{where}: {raw!r} is the vault root")
    if clean == ".." or clean.startswith("../") or text.startswith(".."):
        raise ManifestError(f"{where}: {raw!r} points outside the vault")
    return clean


def _scope_list(raw: object, where: str, paths: bool) -> tuple[str, ...]:
    if not isinstance(raw, list):
        raise ManifestError(f"{where} must be a list, got {raw!r}")
    if paths:
        return tuple(_scope_path(item, where) for item in raw)
    if not all(isinstance(item, str) and item.strip() for item in raw):
        raise ManifestError(f"{where} must be a list of names, got {raw!r}")
    return tuple(item.strip() for item in raw)


def _scope_str(raw: object, where: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ManifestError(f"{where} must be a non-empty string, got {raw!r}")
    return raw.strip()


def parse_scopes(raw: object) -> dict:
    """`scope_defaults` and `scopes` for Manifest, validated."""
    if not isinstance(raw, dict):
        raise ManifestError("scopes must be a table")
    named = {k: v for k, v in raw.items() if isinstance(v, dict)}
    unknown = sorted(set(raw) - set(named) - _DEFAULT_KEYS)
    if unknown:
        raise ManifestError(f"scopes: unknown key(s) {', '.join(unknown)}")
    defaults = ScopeDefaults(
        shared=_scope_list(raw.get("shared", []), "scopes.shared", paths=True),
        skills=_scope_list(raw.get("skills", []), "scopes.skills", paths=False),
        claude_md=_scope_str(raw["claude_md"], "scopes.claude_md") if "claude_md" in raw else None,
    )
    scopes: dict[str, ScopeSpec] = {}
    for name, block in named.items():
        where = f"scopes.{name}"
        if not _SCOPE_NAME.fullmatch(name):
            raise ManifestError(f"{where}: scope names are lowercase letters, digits and '-'")
        bad = sorted(set(block) - _SCOPE_KEYS)
        if bad:
            raise ManifestError(f"{where}: unknown key(s) {', '.join(bad)}")
        notes = _scope_list(block.get("notes", []), f"{where}.notes", paths=True)
        if not notes:
            raise ManifestError(f"{where}: a scope needs at least one `notes` folder")
        scopes[name] = ScopeSpec(
            name=name,
            notes=notes,
            shared=(
                _scope_list(block["shared"], f"{where}.shared", paths=True)
                if "shared" in block else defaults.shared
            ),
            skills=(
                _scope_list(block["skills"], f"{where}.skills", paths=False)
                if "skills" in block else defaults.skills
            ),
            claude_md=(
                _scope_str(block["claude_md"], f"{where}.claude_md")
                if "claude_md" in block else defaults.claude_md
            ),
            config_dir=(
                _scope_str(block["config_dir"], f"{where}.config_dir")
                if "config_dir" in block else None
            ),
        )
    _check_scope_overlaps(scopes)
    return {"scope_defaults": defaults, "scopes": scopes}


def _check_scope_overlaps(scopes: dict[str, ScopeSpec]) -> None:
    specs = list(scopes.values())
    for i, a in enumerate(specs):
        for b in specs[i + 1:]:
            for fa in a.notes:
                for fb in b.notes:
                    if path_under(fa, fb) or path_under(fb, fa):
                        raise ManifestError(
                            f"scopes.{a.name} and scopes.{b.name}: notes folders "
                            f"{fa!r} and {fb!r} overlap"
                        )
    for a in specs:
        for b in specs:
            if a is b:
                continue
            for entry in a.shared:
                for folder in b.notes:
                    if path_under(entry, folder) or path_under(folder, entry):
                        raise ManifestError(
                            f"scopes.{a.name}: shared entry {entry!r} overlaps "
                            f"scope {b.name}'s notes folder {folder!r}"
                        )


_SCUTIL_TIMEOUT_SECONDS = 2.0


def _macos_local_host_name() -> str | None:
    """The LocalHostName set in macOS System Settings, or None off macOS or when unset."""
    if sys.platform != "darwin":
        return None
    try:
        result = subprocess.run(
            ["/usr/sbin/scutil", "--get", "LocalHostName"],
            capture_output=True, text=True, encoding="utf-8",
            timeout=_SCUTIL_TIMEOUT_SECONDS, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


@functools.cache
def machine_name() -> str:
    """This machine's name, stable across networks, read once per process.

    On macOS, `gethostname()` follows the network (DHCP or reverse DNS can turn
    `Some-MacBook-Air` into `Mac.client20.example.com`), so the LocalHostName
    from System Settings wins there. Everywhere else, and when it's unset,
    the hostname.
    """
    return _macos_local_host_name() or socket.gethostname()


def host_key() -> str:
    """This machine's key in the manifest's [hosts.*] table.

    ERUDITION_HOST if set, else `machine_name()` cut at its first dot and
    lowercased, so `WinGOAT11` and `Some-MacBook.local` both give stable keys.
    """
    raw = os.environ.get("ERUDITION_HOST") or machine_name()
    return raw.split(".", 1)[0].strip().lower()
