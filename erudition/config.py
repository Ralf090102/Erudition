"""Configuration resolution for Erudition.

Replaces eru-mcp's hardcoded `VAULT_PATH` with env var / config file resolution,
per Erudition's Phase 1 milestone. Resolution order:

    vault_path         ERUDITION_VAULT_PATH env var  >  project_dir (hooks only)  >  `vault_path` in the config file
    auto_commit        ERUDITION_AUTO_COMMIT env var        >  `auto_commit` in the config file  >  False
    taxonomy           `[taxonomy.*]` in the config file     >  DEFAULT_TAXONOMY
    memory_folder      ERUDITION_MEMORY_FOLDER env var      >  `memory_folder` in the config file  >  "Memory"
    local_memory_dir   ERUDITION_LOCAL_MEMORY_DIR env var   >  `local_memory_dir` in the config file  >  None
    session_start_note ERUDITION_SESSION_START_NOTE env var >  `session_start_note` in the config file  >  "Memory/CURRENT.md"
    manifest_path      `manifest_path` in the config file    >  "System/machines.toml"
    scope              ERUDITION_SCOPE env var only (never a config file)  >  None (personal mode)

The config file is the first one found of: ERUDITION_CONFIG (explicit path),
`erudition.toml` in the current working directory, and the user-level file
`~/.config/erudition/erudition.toml` that `erudition bootstrap` writes. None
is required: an env-var-only setup is valid, matching how MCP clients like
Claude Desktop/Code typically launch a server with an env block.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from erudition.manifest import DEFAULT_MANIFEST_PATH, not_utf8, text_in


@dataclass(frozen=True)
class MemoryType:
    """One memory type. The default four-type taxonomy (`user` / `feedback` /
    `project` / `reference`), once CLAUDE.md prose, is a structured,
    tool-readable schema here; a vault's `erudition.toml` can override or
    extend it, and one that defines none keeps the default unchanged."""

    description: str


DEFAULT_TAXONOMY: dict[str, MemoryType] = {
    "user": MemoryType(
        "Information about the user's role, goals, responsibilities, and knowledge, "
        "used to tailor future behavior to who the user is."
    ),
    "feedback": MemoryType(
        "Guidance the user has given about how to approach work, both corrections and "
        "confirmed approaches, used to avoid repeating mistakes or re-litigating settled calls."
    ),
    "project": MemoryType(
        "Ongoing work, goals, decisions, and context within a project that isn't otherwise "
        "derivable from the code or git history, used to understand the motivation behind requests."
    ),
    "reference": MemoryType(
        "Pointers to where information lives in external systems, used to know where to "
        "look for up-to-date information outside the vault."
    ),
}


def load_taxonomy(raw: dict | None) -> dict[str, MemoryType]:
    """Build a taxonomy from a config file's `[taxonomy.*]` table, or fall back to the default.

    `raw` is the parsed `taxonomy` table from erudition.toml, shaped like:

        [taxonomy.user]
        description = "..."

    Each entry must have a `description`. A vault that defines no `[taxonomy.*]` table
    at all keeps Erudition's default four-type schema.
    """
    if not raw:
        return DEFAULT_TAXONOMY

    taxonomy: dict[str, MemoryType] = {}
    for type_name, entry in raw.items():
        if not isinstance(entry, dict) or "description" not in entry:
            raise ValueError(
                f"Invalid taxonomy entry for '{type_name}' in erudition.toml: "
                "expected a table with a 'description' key."
            )
        taxonomy[type_name] = MemoryType(entry["description"])
    return taxonomy


class EruditionConfigError(RuntimeError):
    """Raised when Erudition's configuration cannot be resolved."""


@dataclass(frozen=True)
class EruditionConfig:
    vault_path: Path
    auto_commit: bool
    taxonomy: dict[str, MemoryType]
    memory_folder: str
    local_memory_dir: Path | None
    session_start_note: str
    manifest_path: str
    scope: str | None
    memory_mirror: str = "vault"


def _file_data(in_cwd: bool) -> dict:
    """The config file's contents ({} without one): the file ERUDITION_CONFIG
    names, which must exist; else `erudition.toml` in the working folder when
    `in_cwd`; else the user-level file `erudition bootstrap` writes, the last
    place Erudition looks, so a set-up machine needs no env vars at all. That
    one is in the same location on every OS, so `--home` redirection and
    tests behave the same everywhere. Raises EruditionConfigError for a file
    that isn't valid, which says where."""
    explicit = os.environ.get("ERUDITION_CONFIG")
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_file():
            raise EruditionConfigError(f"ERUDITION_CONFIG points to a missing file: {path}")
    elif not (in_cwd and (path := Path.cwd() / "erudition.toml").is_file()):
        path = Path.home() / ".config" / "erudition" / "erudition.toml"
        if not path.is_file():
            return {}
    try:
        return tomllib.loads(text_in(path.read_bytes()))
    except UnicodeDecodeError as exc:
        raise EruditionConfigError(f"{path} {not_utf8(exc)}. Save it as UTF-8.") from exc
    except tomllib.TOMLDecodeError as exc:
        raise EruditionConfigError(f"Can't read {path}: {exc}") from exc


def _vault_dir(raw: object) -> Path:
    if not isinstance(raw, str):
        raise EruditionConfigError(f"vault_path must be a path in quotes, not {raw!r}")
    vault = Path(raw).expanduser().resolve()
    # platform: `Path.is_dir` raises PermissionError for what lies under a closed folder before Python 3.14.
    if not os.path.isdir(vault):
        raise EruditionConfigError(f"Configured vault path does not exist or is not a directory: {vault}")
    return vault


def configured_vault_path() -> Path | None:
    """The vault this machine is set up for, from ERUDITION_VAULT_PATH, else
    the file ERUDITION_CONFIG names, else the user-level config file; never an
    `erudition.toml` in the working folder, which a session can write. None
    when none is configured. Raises EruditionConfigError when one is
    configured but missing, so a caller never falls back past it."""
    raw = os.environ.get("ERUDITION_VAULT_PATH") or _file_data(in_cwd=False).get("vault_path")
    return _vault_dir(raw) if raw else None


def from_working_folder() -> EruditionConfig:
    """The config for what a person or their MCP client starts in a folder: an
    `erudition.toml` there, which a session can write, counts before the user-level file."""
    return load_config()


def from_project_folder() -> EruditionConfig:
    """The config for a vault's own session hooks: Claude Code's $CLAUDE_PROJECT_DIR is
    the vault unless ERUDITION_VAULT_PATH says otherwise, so the vault's settings.json
    needs no env block. An `erudition.toml` in the working folder counts here too."""
    return load_config(project_dir=os.environ.get("CLAUDE_PROJECT_DIR") or None)


def from_machine(vault: Path | None = None) -> EruditionConfig:
    """The config this machine is set up with, never the working folder's, which a
    session can write. A caller that already has its `vault` passes it, and then a
    machine with no vault configured is no error; ERUDITION_VAULT_PATH still outranks it."""
    return load_config(vault, in_cwd=False)


def load_config(project_dir: str | Path | None = None, in_cwd: bool = True) -> EruditionConfig:
    """Resolve Erudition's configuration. A caller picks one of the three sources above
    instead (R6). Raises EruditionConfigError with a clear
    message if no vault path is configured or the configured path doesn't exist.

    project_dir ranks below ERUDITION_VAULT_PATH and above every config file.
    `in_cwd=False` skips `erudition.toml` in the working folder.
    """
    file_data = _file_data(in_cwd)

    vault_path_raw = (
        os.environ.get("ERUDITION_VAULT_PATH")
        or (str(project_dir) if project_dir else None)
        or file_data.get("vault_path")
    )
    if not vault_path_raw:
        raise EruditionConfigError(
            "No vault path configured. Run `erudition bootstrap` from your vault, set the "
            'ERUDITION_VAULT_PATH environment variable, or add `vault_path = "..."` to '
            "erudition.toml."
        )
    auto_commit = os.environ.get("ERUDITION_AUTO_COMMIT")
    memory_mirror = os.environ.get("ERUDITION_MEMORY_MIRROR") or file_data.get("memory_mirror", "vault")
    if memory_mirror not in ("vault", "everywhere"):
        raise EruditionConfigError(f'memory_mirror is {memory_mirror!r}; it must be "vault" or "everywhere"')
    local_memory_dir = os.environ.get("ERUDITION_LOCAL_MEMORY_DIR") or file_data.get("local_memory_dir")
    return EruditionConfig(
        vault_path=_vault_dir(vault_path_raw),
        auto_commit=bool(file_data.get("auto_commit"))
        if auto_commit is None
        else auto_commit.strip().lower() in {"1", "true", "yes", "on"},
        taxonomy=load_taxonomy(file_data.get("taxonomy")),
        memory_folder=os.environ.get("ERUDITION_MEMORY_FOLDER") or file_data.get("memory_folder", "Memory"),
        local_memory_dir=Path(local_memory_dir).expanduser().resolve() if local_memory_dir else None,
        session_start_note=os.environ.get("ERUDITION_SESSION_START_NOTE")
        or file_data.get("session_start_note", "Memory/CURRENT.md"),
        manifest_path=file_data.get("manifest_path", DEFAULT_MANIFEST_PATH),
        scope=(os.environ.get("ERUDITION_SCOPE") or "").strip() or None,
        memory_mirror=memory_mirror,
    )
