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

## Clarifications (build, 2026-12-08)

- **Lock body** is the manifest's own shape (`[access]`, `[accounts.*]`, `[zones.*]`, `[hosts.*]` with `projects_root` and `account_config_dir`) under the header `schema`, `approved_at`, `approved_on`, `sha256`, so `load_access` checks it. `AccessTable.projects_roots` joins the canonical form, so a `projects_root` change marks the lock stale.
- **A transcript decides only when it lies inside a folder the lock knows** (an account's, `~/.claude`, the recorded personal folder); otherwise `CLAUDE_CONFIG_DIR` decides. Personal-mode tests and tools pass transcripts from arbitrary paths.
- **First approval** runs from `~/.claude` or with `CLAUDE_CONFIG_DIR` unset: a custom personal folder is personal only once a lock records it.
- **Narrowing** is `run_as(account, requested, lock, hook=False)`. With `hook=True`, a non-personal account asked for personal mode does nothing (its own narrowed hooks run), as in 0.6.5. A personal `--scope` naming an account the lock lacks is refused with the approved account list (the personal account may see it).
- **`table_for(run_as_id, manifest, lock)`** is the one place that picks the live table (personal) or the lock (everyone else); 03's call sites use it. `LockCache` is the stat-per-call loader the server will use in 03; `approval_line(vault, manifest)` is the line 03 (session-start) and 05/06 (doctor) print.
- `scope.account_of`, `scope.hook_scope` and `scope.Account` are gone; `scope.ScopeRefused` is `access.AccessRefused`; the folder helpers moved to `access` and `scope` re-exports them for the mirror guard.
- **Test files outside the list:** `tests/test_hooks_scope.py` and `tests/test_canary.py` approve a lock in their fixtures (a vault after the 09 cutover has one), the canary's account bite now patches `access.current_account`, and three 0.6.5 tests change to the v6 contract: a test that edits a config folder in the manifest approves again; a foreign account with `--scope` is refused; a personal `--scope nope` prints `{}` (hook refusals print an empty envelope) instead of nothing. New: a manifest edit never changes the account.
- From the PR #52 review: `LockCache` retries a lock read the OS refused and stamps the file by inode, mtime, ctime and size; `write_lock` reads its own text back and refuses a table the lock reader would reject (a v5 scope covering `System`); `approved_at` is converted to UTC; `inside`/`same_folder` treat a NUL-byte path as no match; a refused hook prints the problem on stderr; a hook with no vault config trusts no lock from its cwd.
