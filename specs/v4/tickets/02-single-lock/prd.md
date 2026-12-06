# 02 single-lock (item h)

**Goal:** every Erudition writer to a vault note takes the same per-vault lock, so two Erudition writers never lose each other's update.

**Behavior:**
- `logline._lock(path)` becomes public as `logline.file_lock(path)` (same O_EXCL mechanics, per-thread re-entrancy, stale takeover, 10 s timeout), plus `logline.vault_lock(vault)` = `file_lock(<vault>/.erudition/log.lock)`. Note writers use `vault_lock`; `state.py` keeps its own file through `file_lock(<vault>/.erudition/state.lock)`. `pending.py` and `state.py` stop importing the private name.
- Writers that take it: `server.write_note`, `append_to_note`, `str_replace_in_note` (the whole read-modify-write inside the lock), `server._append_index_entry`, and the existing `append_log_line` and pending paths.
- **Lock scope:** from reading the file through `write_text`. The search-index update and `commit_write` (git) run after the lock is released, so git never runs under it and a slow commit doesn't hold other writers.
- **Timeout:** a writer that can't get the lock catches `TimeoutError` and `PermissionError` (Windows, `logline.py:327-330`) and returns exactly `Nothing written: <vault-relative path> is locked by another Erudition writer (.erudition/log.lock). Try again.`; the note is unchanged.

**Unchanged:** `state.editing` keeps its own `state.lock` (state is `.erudition/` JSON, not a note); renders keep temp + replace without the lock (derived files); `memory_sync` writes outside the vault.

**Edge cases:** nested calls (a writer that calls `append_log_line`) re-enter without deadlock; a lock left by a crashed process is taken over as today; a `dry_run` call takes no lock.

**Non-goals:** obsidian-git, the Obsidian app, git operations under the lock; moving the lock file.

**Tests first (`tdd`):** for each of the three MCP writers, a test that runs it against `append_log_line` on one Daily note with a forced pause inside the read-modify-write (monkeypatched). For `append_to_note` and `str_replace_in_note` both edits must survive. For `write_note` (a whole-file replace) the result must equal one of the two serial orders: the new content alone, or the new content followed by the Log append. Each test fails on HEAD before the change.

**May touch:** `erudition/logline.py`, `server.py`, `pending.py`, `state.py`, their tests. **Must not touch:** `hooks.py`, `git_utils.py`, `digest.py`.

**Depends on:** 01 (its spike may show which writer loses updates first).
