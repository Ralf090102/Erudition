# 02 account-resolver

**Goal:** every process (MCP server, each hook, every CLI command) learns its account from one resolver, and a non-personal account runs on `System/access.lock`, never on the live manifest.

## Behaviour

- `access.current_account(vault, transcript_path=None) -> Account(id, kind)` replaces `scope.account_of`. **Identities come from the lock, never the live manifest**, so editing `machines.toml` can't turn the work account into the personal one: the account whose lock-recorded `config_dir` (per host) equals `CLAUDE_CONFIG_DIR` or holds the transcript; else `personal` when `CLAUDE_CONFIG_DIR` is unset, equals `~/.claude`, or equals the personal `config_dir` the lock records; else `foreign`. With no usable lock, only an unset `CLAUDE_CONFIG_DIR` or `~/.claude` is personal; everything else is `foreign`. A transcript path, when given, wins over the env (hooks get one; it can't be unset from a shell).
- `ERUDITION_SCOPE` and `--scope` only **narrow**: the personal account may run as a named account (tests, `access show`), and then uses that account's table **from the lock**; a non-personal account may name only itself; a `foreign` account may not narrow at all (**deliberate change from 0.6.5**, where foreign + `--scope` ran as that scope, `scope.py` `hook_scope`; the 0.6.5 test is updated and the change logged in Amendments). The MCP server stops trusting `ERUDITION_SCOPE` alone.
- `projects_root` per host, used by repo checks for non-personal accounts, also comes from the lock.
- **Lock file** `System/access.lock` (TOML): `schema = 2`, `approved_at`, `approved_on` (host key), `sha256` of the canonical table, then the table itself. Library functions:
  - `write_lock(vault, table, host)`: temp file + rename, under the vault writer lock. Callable only when `current_account` is personal; else raises.
  - `load_lock(vault) -> AccessTable | LockProblem`: `LockProblem` is one of `missing`, `unreadable` (includes git conflict markers), `hash_mismatch`, `newer_schema`.
- **Non-personal accounts** take their table from `load_lock`. Any `LockProblem`, or an account missing from the lock, → fail closed (Q22): every vault access and every repo check refuses. The text a non-personal account sees is `access not approved for this account: ask the user` (no command, so the work model isn't invited to run one); the problem name goes to stderr and the refusal log.
- **Personal account** always uses the live manifest; `doctor` and the personal session-start show one line, `access table changed: run "erudition access approve"` or `access.lock <problem>: run "erudition access approve"`, **only when the manifest has an `[access]` table or a lock exists**, so a v5 vault's personal output stays byte-identical to 0.6.5.
- The lock hash detects edits; it does not prove who wrote the file. Authorship is protected by 03 (a scoped Stop hook won't commit a changed lock) and 06 (git-guard blocks the work shell from the access files and the access-changing CLI).
- **Reload (Q23):** the MCP server caches the lock with its mtime and size, `stat`s it on every tool call, and reloads on change. Hooks and CLI read it fresh.
- `foreign` accounts get nothing, as in 0.6.5.

## Non-goals

Signing the lock; per-machine approval; a lock outside the vault.

## Data and state

`System/access.lock`, tracked in git, one per vault.

## Edge cases

- `CLAUDE_CONFIG_DIR` with a trailing slash, `~`, different case on Windows/macOS: same folder.
- Lock edited by hand (hash mismatch) → fail closed.
- Account present in the live manifest but not yet in the lock (added, not approved) → `foreign` for identity, so it gets nothing.
- Lock deleted mid-session → next tool call refuses.
- obsidian-git conflict markers in the lock → `unreadable` → fail closed.

## Files

**May touch:** `erudition/access.py`, `erudition/scope.py`, `erudition/config.py`, `tests/test_access_account.py`, `tests/test_access_lock.py`, `tests/conftest.py`.
**Must not touch:** `server.py` and `hooks.py` beyond swapping the `account_of` import (03 owns the call sites and the server's reload hook), `digest.py`, `guard.py`.

**Depends on:** 01.
