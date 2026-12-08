# 02 account-resolver: eval

- **Claude-runs:** `pytest tests/test_access_account.py tests/test_access_lock.py` green (paste). Covers: each resolution branch (env dir, transcript inside a config folder, transcript beats env, lock-recorded custom personal dir → personal, unknown dir → foreign, no lock → only `~/.claude`/unset is personal); live manifest edited to set `[accounts.personal] config_dir` to the work folder → the work env still resolves to tuncarp; narrowing allowed for personal (and it reads tuncarp's table from the lock), refused for tuncarp asking for personal or another account, refused for foreign; an account in the live manifest but not the lock → foreign; the session-start lock line absent on a v5 vault with no lock; `write_lock` raises from a work `CLAUDE_CONFIG_DIR`; each `LockProblem` (missing, conflict markers, edited body, schema 3) → the exact refusal text; live table widened (write on `shared/reference`) with the old lock → `decide` for tuncarp still answers from the lock (write ✗); lock replaced on disk → the cached loader returns the new table after an mtime change.
- **Claude-runs (bite):** load grants from the live manifest instead of the lock → the widened-table test fails (paste). Revert.
- **Claude-runs:** 0.6.5 account tests in `tests/test_hooks_scope.py` pass unchanged.
- **Claude-runs:** ruff, mypy, full `pytest` green.

**Done when:** all pass.
