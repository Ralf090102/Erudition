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

from erudition.manifest import DEFAULT_MANIFEST_PATH
from erudition.taxonomy import MemoryType, load_taxonomy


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
    manifest_path: str = DEFAULT_MANIFEST_PATH
    scope: str | None = None


def _find_config_file() -> Path | None:
    explicit = os.environ.get("ERUDITION_CONFIG")
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_file():
            raise EruditionConfigError(f"ERUDITION_CONFIG points to a missing file: {path}")
        return path

    default = Path.cwd() / "erudition.toml"
    if default.is_file():
        return default

    user_level = user_config_path()
    return user_level if user_level.is_file() else None


def user_config_path() -> Path:
    """The user-level config file `erudition bootstrap` writes: the last
    place Erudition looks, so a set-up machine needs no env vars at all.
    Same location on every OS, so `--home` redirection and tests behave the
    same everywhere.
    """
    return Path.home() / ".config" / "erudition" / "erudition.toml"


def configured_vault_path() -> Path | None:
    """The vault this machine is set up for, from ERUDITION_VAULT_PATH, else
    the file ERUDITION_CONFIG names, else the user-level config file; never an
    `erudition.toml` in the working folder, which a session can write. None
    when none is configured. Raises EruditionConfigError when one is
    configured but missing, so a caller never falls back past it."""
    raw = os.environ.get("ERUDITION_VAULT_PATH")
    if not raw:
        explicit = os.environ.get("ERUDITION_CONFIG")
        source = Path(explicit).expanduser() if explicit else user_config_path()
        if not source.is_file():
            if explicit:
                raise EruditionConfigError(f"ERUDITION_CONFIG points to a missing file: {source}")
            return None
        raw = _load_toml(source).get("vault_path")
        if not raw:
            return None
    vault = Path(raw).expanduser().resolve()
    if not vault.is_dir():
        raise EruditionConfigError(f"Configured vault path does not exist or is not a directory: {vault}")
    return vault


def _load_toml(path: Path) -> dict:
    with path.open("rb") as f:
        return tomllib.load(f)


def _resolve_bool_env(name: str) -> bool | None:
    raw = os.environ.get(name)
    if raw is None:
        return None
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def load_config(project_dir: str | Path | None = None) -> EruditionConfig:
    """Resolve Erudition's configuration. Raises EruditionConfigError with a clear
    message if no vault path is configured or the configured path doesn't exist.

    project_dir is for hooks: they pass Claude Code's $CLAUDE_PROJECT_DIR so a
    vault's own hooks bind to that vault with no env block in settings. It ranks
    below ERUDITION_VAULT_PATH and above every config file. The MCP server never
    passes it.
    """
    config_file = _find_config_file()
    file_data = _load_toml(config_file) if config_file else {}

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
    vault_path = Path(vault_path_raw).expanduser().resolve()
    if not vault_path.is_dir():
        raise EruditionConfigError(
            f"Configured vault path does not exist or is not a directory: {vault_path}"
        )

    env_auto_commit = _resolve_bool_env("ERUDITION_AUTO_COMMIT")
    auto_commit = env_auto_commit if env_auto_commit is not None else bool(
        file_data.get("auto_commit", False)
    )

    taxonomy = load_taxonomy(file_data.get("taxonomy"))

    memory_folder = os.environ.get("ERUDITION_MEMORY_FOLDER") or file_data.get(
        "memory_folder", "Memory"
    )

    local_memory_dir_raw = os.environ.get("ERUDITION_LOCAL_MEMORY_DIR") or file_data.get(
        "local_memory_dir"
    )
    local_memory_dir = (
        Path(local_memory_dir_raw).expanduser().resolve() if local_memory_dir_raw else None
    )

    session_start_note = os.environ.get("ERUDITION_SESSION_START_NOTE") or file_data.get(
        "session_start_note", "Memory/CURRENT.md"
    )

    return EruditionConfig(
        vault_path=vault_path,
        auto_commit=auto_commit,
        taxonomy=taxonomy,
        memory_folder=memory_folder,
        local_memory_dir=local_memory_dir,
        session_start_note=session_start_note,
        manifest_path=file_data.get("manifest_path", DEFAULT_MANIFEST_PATH),
        scope=(os.environ.get("ERUDITION_SCOPE") or "").strip() or None,
    )
