# 02 sync

Personal sessions in any repo sync the vault, and one function does every sync outside the existing hooks.

## Behaviour

1. **New module `erudition/syncing.py`**, which the page (07) and the new hooks call:
   ```python
   @dataclass(frozen=True)
   class SyncResult:
       state: Literal["synced", "failed", "conflict", "held", "off"]
       lines: list[str]      # details, for the personal page only
       files: list[str]      # for "held": the access files that differ
       at: str               # ISO, local with timezone
       version: str          # for "held": a digest of those files' bytes, else ""
   def sync(config: EruditionConfig, *, push_access: str | None = None, wait: float = 30) -> SyncResult
   def last(vault: Path) -> SyncResult | None
   ```
   **Order:** conflict markers, Daily scan and access check, commit, fetch and merge, push. Commit always comes before the merge: notes written over MCP sit uncommitted, and git refuses to merge over them. It never raises. `off`: git sync isn't enabled or the vault is no git repo. `conflict`: files with conflict markers, or a merge that conflicted: it is aborted, nothing is pushed, the local commit stays. A failed fetch keeps the local commit, state `failed`, and the next run pushes it. A branch without an upstream is `failed` with "The vault's branch has no upstream", whatever `push_access` says. `held`: an unsafe Daily line, a scan that couldn't run, or access files that differ from the pushed ones (today's `hooks._access_hold`), unless `push_access` equals `version` as it is now, checked under the lock: what is pushed is what the person saw. A held sync still fetches and merges when the tree allows it; a merge git refuses leaves it `held`.
2. One sync at a time per vault (`logline.file_lock` on a file in `.erudition/`); a second caller waits up to `wait` seconds (looping over `file_lock`, whose own limit is fixed), then returns `failed` with "another sync is running". The existing session-start and stop hooks, personal and scoped, hold the same lock around their git steps, messages unchanged. The merge step alone, not fetch or push, also holds `logline.vault_lock`, so no note writer reads before it and writes after. The result is kept in `.erudition/sync.json` (atomic write) for `last`.
3. `_access_hold` and `_daily_problems` move from `hooks.py` to `syncing.py`; the hooks call them there. The personal vault hook and the scoped Stop keep their behaviour and messages to the byte. (A session in the vault pushes access files as before; D10's hold covers repo sessions and the page. Plan, A1.)
4. **Two new hook subcommands for the personal account, in any repo:** `erudition hook repo-start` and `erudition hook repo-stop`. Config comes from `load_config(in_cwd=False)`, never `$CLAUDE_PROJECT_DIR`. Each does nothing when the session is in the vault (its own hooks do the work), when run by a non-personal or foreign account, or under `ERU_AUTOMATION=1`.
   - `repo-start`: pull. Output only when something needs the user: one `additionalContext` line for a warning ("⚠️ …"), nothing for a clean or uneventful pull.
   - `repo-stop`: a clean tree with nothing ahead ends at once, without network or output. Else `syncing.sync(config, wait=5)`; a lock still held says nothing, since the running sync or the next turn carries the change. `synced` and `off` say nothing. `held`, `failed` and `conflict` give one `systemMessage` line, and the same line isn't repeated each turn: only when the state or text differs from the previous result.
5. **`erudition bootstrap`** (personal) adds both to `~/.claude/settings.json` as a step named `hooks`, by default; `[bootstrap] repo_hooks = false` in the manifest leaves them out and removes them if they are there. Both entries carry an explicit `timeout` that the git limits fit in. Everything else in the file stays. Running it twice changes nothing.
6. **Doctor**, personal: a check that the two hooks are in the settings when they should be; warning, fix `erudition bootstrap`. Reuse the existing `hooks` check id if it fits, else add one with a name in `CHECK_IDS`.

## Non-goals

The page's button and text (07, 08). Resolving a conflict. Syncing on a timer.

## Edge cases

Offline (the fetch fails): `failed`, and nothing is committed half-way; the next run pushes it. Vault with no upstream. A session in a worktree of the vault counts as in the vault if the existing code treats it so. Two sessions stopping at once. A repo with its own `erudition.toml`. A vault with no lock and one account.

## Files

**May touch:** `erudition/syncing.py` (new), `erudition/git_utils.py` (new functions only), `erudition/hooks.py`, `erudition/bootstrap.py`, `erudition/doctor.py`, `erudition/manifest.py`, `tests/test_syncing.py` (new), `tests/test_hooks*.py`, `tests/test_bootstrap*.py`, `tests/test_doctor*.py`, `tests/test_git_sync.py`, `tests/test_manifest*.py`, `tests/test_config.py`.
**Must not touch:** `ui.py`, `home.py`, `ui_static/`, `access.py`, the behaviour of `git_utils.py`'s existing functions.
