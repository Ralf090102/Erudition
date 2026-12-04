# 01 Config

## Behaviour
Every Erudition entry point (MCP server, hooks, `bootstrap`, `doctor`) finds the vault without env vars once `bootstrap` has run, and reads per-machine values from the vault's manifest.

1. **User-level config file:** `~/.config/erudition/erudition.toml` on every OS (`Path.home()`-based, so `--home` and tests can redirect it). Same keys as today's `erudition.toml`. It becomes the last fallback in config resolution.
2. **Resolution order for `vault_path`:** `ERUDITION_VAULT_PATH` > `$CLAUDE_PROJECT_DIR` (only when the caller is a hook and passes it in explicitly; the MCP server never reads it) > `ERUDITION_CONFIG` > `./erudition.toml` > user config file. The other keys keep their env > file > default order, where "file" is the first config file found in that same order.
3. **Manifest:** `System/machines.toml` in the vault (path configurable via a `manifest_path` key, default `System/machines.toml`). The loader returns a typed object:
   - `erudition_version: str | None`
   - `hosts: dict[key, {eru_files?, projects_root?, …free-form string values}]`
   - `bootstrap: {mcp: bool, claude_md_import: str | None, skills_dir: str | None, settings_fragment: str | None}` (vault-relative paths)
   - `git_sync: {enabled: bool}` (default false)
   - `ticket_gate: {exempt: list[str]}`
   - `checks: {commands: dict[name, install_hint], skills: dict[name, install_hint], untracked: list[str]}` (clarified 2026-12-04 while building: commands need a hint each for bootstrap/doctor, and doctor's P31 check needs the `untracked` list)

   A missing manifest is valid: everything defaults, nothing is enabled.
4. **Host key:** `ERUDITION_HOST` if set, else `socket.gethostname()` → cut at the first `.` → lowercase. `current_host()` returns the key and that host's section, or `None`.
5. **Clear errors:** no vault configured → the message names `erudition bootstrap` and `ERUDITION_VAULT_PATH`. Malformed manifest → error with the file and the TOML error position.

## Non-goals
No config-migration tool, no GUI, no schema versioning of the manifest.

## Decisions
See `plan.md`. Host keys known now: `wingoat11`, `tuncarp001s-macbook-air`.

## Files
May touch: `erudition/config.py`, new `erudition/manifest.py`, `tests/test_config.py`, new `tests/test_manifest.py`, `erudition.example.toml`.
Must not touch: `erudition/taxonomy.py`, MCP tool signatures in `server.py`.
