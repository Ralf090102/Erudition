"""The per-vault machine manifest.

A vault can carry one TOML file (default `System/machines.toml`) that says
which Erudition version it expects, holds per-machine values (one section
per host), and lists what `erudition bootstrap` sets up and what
`erudition doctor` checks, and where the vault's note interface lives
(`[notes] interface`, read by `erudition.interface`). Every part is optional: a vault with no manifest
gets defaults and nothing is enabled.
"""

from __future__ import annotations

import os
import socket
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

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
    return Manifest(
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
    )


def host_key() -> str:
    """This machine's key in the manifest's [hosts.*] table.

    ERUDITION_HOST if set, else the hostname cut at its first dot and
    lowercased, so `WinGOAT11` and `Some-MacBook.local` both give stable keys
    (macOS adds and drops the `.local` suffix depending on the network).
    """
    raw = os.environ.get("ERUDITION_HOST") or socket.gethostname()
    return raw.split(".", 1)[0].strip().lower()
