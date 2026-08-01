"""Configuration resolution for Erudition.

Replaces eru-mcp's hardcoded `VAULT_PATH` with env var / config file resolution,
per Erudition's Phase 1 milestone. Resolution order:

    vault_path         ERUDITION_VAULT_PATH env var         >  `vault_path` in erudition.toml
    auto_commit        ERUDITION_AUTO_COMMIT env var        >  `auto_commit` in erudition.toml  >  False
    taxonomy           `[taxonomy.*]` in erudition.toml      >  DEFAULT_TAXONOMY
    memory_folder      ERUDITION_MEMORY_FOLDER env var      >  `memory_folder` in erudition.toml  >  "Memory"
    local_memory_dir   ERUDITION_LOCAL_MEMORY_DIR env var   >  `local_memory_dir` in erudition.toml  >  None
    session_start_note ERUDITION_SESSION_START_NOTE env var >  `session_start_note` in erudition.toml  >  "Memory/CURRENT.md"

The config file itself is located via ERUDITION_CONFIG (explicit path), or
`erudition.toml` in the current working directory if present. Neither is
required — an env-var-only setup is valid, matching how MCP clients like
Claude Desktop/Code typically launch a server with an env block.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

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


def _find_config_file() -> Path | None:
    explicit = os.environ.get("ERUDITION_CONFIG")
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_file():
            raise EruditionConfigError(f"ERUDITION_CONFIG points to a missing file: {path}")
        return path

    default = Path.cwd() / "erudition.toml"
    return default if default.is_file() else None


def _load_toml(path: Path) -> dict:
    with path.open("rb") as f:
        return tomllib.load(f)


def _resolve_bool_env(name: str) -> bool | None:
    raw = os.environ.get(name)
    if raw is None:
        return None
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def load_config() -> EruditionConfig:
    """Resolve Erudition's configuration. Raises EruditionConfigError with a clear
    message if no vault path is configured or the configured path doesn't exist.
    """
    config_file = _find_config_file()
    file_data = _load_toml(config_file) if config_file else {}

    vault_path_raw = os.environ.get("ERUDITION_VAULT_PATH") or file_data.get("vault_path")
    if not vault_path_raw:
        raise EruditionConfigError(
            "No vault path configured. Set the ERUDITION_VAULT_PATH environment variable, "
            'or add `vault_path = "..."` to erudition.toml.'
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
    )
