# 02 Session hooks

## Behaviour
`erudition hook session-start` and `erudition hook stop` run on any OS through the `erudition` executable on PATH, with no env block in settings.

1. Read the hook JSON from stdin (`session_id`, `transcript_path`, `cwd`, …). Missing or bad stdin is tolerated.
2. **Vault:** resolved per ticket 01, passing `$CLAUDE_PROJECT_DIR` as the hook-level source.
3. **SessionStart:** inject `session_start_note` (unchanged). If the manifest pins `erudition_version` and `erudition.__version__` differs, append one line to the injected context: `⚠️ Erudition <installed> is installed but this vault pins <pinned>: run uv tool install erudition-mcp==<pinned>`. An unknown host appends `⚠️ Host <key> is not in System/machines.toml: run erudition bootstrap`.
4. **Stop:** sync memory. Destination: `ERUDITION_LOCAL_MEMORY_DIR` / `local_memory_dir` if set; else `dirname(transcript_path)/memory`; else `~/.claude/projects/<slug>/memory`, where slug = the vault's absolute path with every non-alphanumeric character replaced by `-` (`D:\GitHub\Eru` → `D--GitHub-Eru`).
5. **Guard:** if the vault's memory folder is missing, refuse (stderr `sync refused: <path> missing`) and change nothing. A missing destination is created. Deleting local files with no vault counterpart works as today (no deletion threshold; user, 2026-12-04).
6. The `sync_memory` MCP tool uses the same destination rule (minus `transcript_path`) and the same guard.
7. **Fail open:** any exception or `SystemExit` → message on stderr, `{}` on stdout, exit 0.

## Clarifications while building (2026-12-04)
- The unknown-host warning fires only when the manifest lists at least one host, so a vault with no manifest (any public user) never sees it.
- A broken manifest becomes a SessionStart warning line instead of failing the hook.
- New entry point `erudition/cli.py` (+ `python -m erudition`): `erudition hook …` must not import `erudition.server` first, because its import-time config can't see `$CLAUDE_PROJECT_DIR`. Found by the live check. `python -m erudition.server hook …` keeps working for env-based setups.
- The sync logic moved to `erudition/memory_sync.py`, shared by the Stop hook and the `sync_memory` tool.

## Non-goals
No prompts in hooks. No blocking on a version mismatch. No change to which note is injected (rendering `CURRENT.md` is v2).

## Files
May touch: `erudition/hooks.py`, `erudition/server.py` (`_sync_memory_impl`, `main`), new `erudition/memory_sync.py`, new `erudition/cli.py` + `erudition/__main__.py`, `pyproject.toml` (console script), `tests/test_hooks.py`, `tests/test_server.py`, new `tests/test_portable_hooks.py`.
Must not touch: the behavior of the other MCP tools.
