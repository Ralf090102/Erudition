"""The per-vault machine manifest.

A vault can carry one TOML file (default `System/machines.toml`) that says
the lowest Erudition version it takes, holds per-machine values (one section
per host), and lists what `erudition bootstrap` sets up and what
`erudition doctor` checks, and where the vault's note interface lives
(`[notes] interface`, read by `erudition.interface`). Every part is optional: a
vault with no manifest gets defaults and nothing is enabled.
"""

from __future__ import annotations

import functools
import os
import sys
import tomllib
import unicodedata
from pathlib import Path

from erudition.records import field, record

TYPE_CHECKING = False
if TYPE_CHECKING:
    from erudition.access import AccessTable

DEFAULT_MANIFEST_PATH = "System/machines.toml"


class ManifestError(RuntimeError):
    """Raised when a vault's manifest exists but can't be read."""


def text_in(data: bytes) -> str:
    """The text of a file that a person may have saved. A byte order mark
    before it, as PowerShell 5's `Set-Content -Encoding utf8` writes one, is
    no part of it. What Erudition writes back has none: TOML and JSON know
    none, and every release before 0.25.0 stops at it."""
    return data.decode("utf-8-sig")


def not_utf8(exc: UnicodeDecodeError) -> str:
    """What is wrong with the file that `exc` is about, by its line."""
    line = exc.object.count(b"\n", 0, exc.start) + 1
    return f"isn't UTF-8 text (line {line})"


@record(frozen=True)
class BootstrapSpec:
    """What `erudition bootstrap` sets up. Paths are vault-relative.
    `repo_hooks`: personal sessions in any repo sync the vault and are told
    which inputs their project's note declares."""

    mcp: bool = False
    mcp_name: str = "erudition"
    claude_md_import: str | None = None
    skills_dir: str | None = None
    settings_fragment: str | None = None
    repo_hooks: bool = True


DEFAULT_SUMMARIZER = "claude -p --model haiku --no-session-persistence --safe-mode --tools="


@record(frozen=True)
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
        key = same_path_key(folder)
        return next((note for name, note in self.projects.items() if same_path_key(name) == key), None)

    def transcripts_path(self, host_section: dict[str, str] | None) -> Path:
        raw = (host_section or {}).get("transcripts_dir") or self.transcripts_dir
        return Path(raw).expanduser()


@record(frozen=True)
class Manifest:
    """`erudition_version` is the floor under the version `System/pins.toml`
    names; `Vault.pin` weighs the two, and nothing else reads it."""

    erudition_version: str | None = None
    hosts: dict[str, dict[str, str]] = field(default_factory=dict)
    bootstrap: BootstrapSpec = field(default_factory=BootstrapSpec)
    git_sync_enabled: bool = False
    ticket_gate_exempt: list[str] = field(default_factory=list)
    check_commands: dict[str, str] = field(default_factory=dict)
    check_skills: dict[str, str] = field(default_factory=dict)
    check_untracked: list[str] = field(default_factory=list)
    shared_identity: tuple[str, ...] = ()
    notes_interface: str | None = None
    automation: AutomationSpec = field(default_factory=AutomationSpec)
    access_source: dict = field(default_factory=dict, repr=False, compare=False)

    @functools.cached_property
    def access(self) -> AccessTable:
        """The access table (`erudition.access`), from `[access]`, checked by
        `load_manifest`."""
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
        data = tomllib.loads(text_in(path.read_bytes()))
    except UnicodeDecodeError as exc:
        raise ManifestError(f"{manifest_path} {not_utf8(exc)}. Save it as UTF-8.") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ManifestError(f"Can't read the machine manifest {path}: {exc}") from exc
    from erudition.access import PERSONAL, refuse_legacy

    hosts = data.get("hosts", {})
    if not isinstance(hosts, dict) or not all(isinstance(values, dict) for values in hosts.values()):
        raise ManifestError(f"{path}: [hosts] entries must be tables")
    try:
        refuse_legacy(data, hosts)
    except ManifestError as exc:
        raise ManifestError(f"{path}: {exc}") from exc

    boot = data.get("bootstrap", {})
    checks = data.get("checks", {})
    manifest = Manifest(
        erudition_version=data.get("erudition_version"),
        hosts={key: dict(values) for key, values in hosts.items()},
        bootstrap=BootstrapSpec(
            mcp=bool(boot.get("mcp", False)),
            mcp_name=str(boot.get("mcp_name") or "erudition"),
            claude_md_import=boot.get("claude_md_import"),
            skills_dir=boot.get("skills_dir"),
            settings_fragment=boot.get("settings_fragment"),
            repo_hooks=bool(boot.get("repo_hooks", True)),
        ),
        git_sync_enabled=bool(data.get("git_sync", {}).get("enabled", False)),
        ticket_gate_exempt=list(data.get("ticket_gate", {}).get("exempt", [])),
        check_commands=dict(checks.get("commands", {})),
        check_skills=dict(checks.get("skills", {})),
        check_untracked=list(checks.get("untracked", [])),
        shared_identity=_shared_identity(checks.get("shared_identity", [])),
        notes_interface=data.get("notes", {}).get("interface") or None,
        automation=_automation(data.get("automation", {})),
        access_source={key: data[key] for key in ("access", "accounts", "zones", "hosts") if key in data},
    )
    if manifest.access_source.keys() - {"hosts"}:
        _ = manifest.access
    for name in manifest.shared_identity:
        if name == PERSONAL or name not in manifest.access.accounts:
            raise ManifestError(f"{path}: checks.shared_identity: {name!r} isn't an account of this manifest")
    return manifest


def _shared_identity(raw: object) -> tuple[str, ...]:
    """The accounts that push with the personal account's git email and login
    on purpose, which doctor then doesn't warn about."""
    if not isinstance(raw, list) or not all(isinstance(name, str) for name in raw):
        raise ManifestError("checks.shared_identity must be a list of account names")
    return tuple(raw)


def _automation(raw: object) -> AutomationSpec:
    if not isinstance(raw, dict):
        raise ManifestError("automation must be a table")
    projects = raw.get("projects", {})
    if not isinstance(projects, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in projects.items()
    ):
        raise ManifestError("automation.projects must be a table of folder = \"Note\" strings")
    deny = raw.get("deny_terms", [])
    if not isinstance(deny, list) or not all(isinstance(t, str) for t in deny):
        raise ManifestError("automation.deny_terms must be a list of strings")
    from dataclasses import fields

    scalars = {}
    for f in fields(AutomationSpec):
        if f.type in ("bool", "str", "int"):
            scalars[f.name] = value = raw.get(f.name, f.default)
            if type(value).__name__ != f.type:
                raise ManifestError(f"automation.{f.name} must be a {f.type}, got {value!r}")
    return AutomationSpec(projects=dict(projects), deny_terms=tuple(t for t in deny if t.strip()), **scalars)


def same_path_key(rel: str) -> str:
    """The form two vault-relative paths are compared in, equal only for two
    spellings that open one file: case-insensitive where the filesystem is
    (Windows, macOS), and in one Unicode form where it opens a name in either
    (macOS)."""
    if sys.platform == "darwin":
        return folded(rel)
    if sys.platform.startswith("linux"):
        return rel
    return rel.lower() if rel.isascii() else rel.translate(_small_letters())


@functools.cache
def _small_letters() -> dict[int, str]:
    """Each capital letter's small one, where that one's capital is the same
    letter again. Letters newer than Unicode 3.2 are left alone, though NTFS
    knows some of them: a grant is then narrower than the disk, never wider."""
    # platform: NTFS pairs one letter with one (`ß` is no `ss`), none past U+FFFF, by a table older than Python's.
    known = unicodedata.ucd_3_2_0.category
    return {ord(big): small for big in map(chr, range(0x10000))
            if (small := big.lower()) != big and small.upper() == big and "Cn" not in (known(big), known(small))}


def folded(name: str) -> str:
    """`name` without letter case or Unicode form: equal for any two names
    that some system opens as one file."""
    # platform: APFS folds case in full (`ß` is `ss`) and opens a name in composed or decomposed form.
    return unicodedata.normalize("NFD", unicodedata.normalize("NFD", name).casefold())


def path_under(rel: str, folder: str) -> bool:
    """True when vault-relative `rel` is `folder` or inside it."""
    return _under(same_path_key(rel), same_path_key(folder))


def path_refused_under(rel: str, folder: str) -> bool:
    """`path_under` for an entry that refuses access: it covers every form of
    a name that some system takes for the same, on every system that ignores
    case, and both Unicode forms on Linux. Such names look alike, so where
    they are two files a refusal of either means both. An entry that grants
    access uses `path_under`, which never covers the other file."""
    if sys.platform.startswith("linux"):
        return _under(unicodedata.normalize("NFD", rel), unicodedata.normalize("NFD", folder))
    return _under(folded(rel), folded(folder))


def _under(rel: str, folder: str) -> bool:
    return rel == folder or rel.startswith(folder + "/")


def _macos_local_host_name() -> str | None:
    """The LocalHostName set in macOS System Settings, or None off macOS or when unset."""
    if sys.platform != "darwin":
        return None
    import subprocess

    try:
        result = subprocess.run(
            ["/usr/sbin/scutil", "--get", "LocalHostName"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
            timeout=2.0, check=False,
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
    if name := _macos_local_host_name():
        return name
    import socket

    return socket.gethostname()


def host_key() -> str:
    """This machine's key in the manifest's [hosts.*] table.

    ERUDITION_HOST if set, else `machine_name()` cut at its first dot and
    lowercased, so `WinBox11` and `Some-MacBook.local` both give stable keys.
    """
    raw = os.environ.get("ERUDITION_HOST") or machine_name()
    return raw.split(".", 1)[0].strip().lower()
