# 02 account-resolver: eval

- **Claude-runs:** `pytest tests/test_access_account.py` green (paste). Covers: each resolution branch above (env dir, transcript inside a config folder, declared custom personal dir → personal, unknown dir → foreign); narrowing allowed for personal, refused for `tuncarp` asking for personal or another account; no snapshot → refusal text exact; snapshot present + live table widened (a `write` grant added on `shared/reference`) → `decide` still answers from the snapshot (write ✗); snapshot from schema 3 → refusal.
- **Claude-runs (bite):** load grants from the live manifest instead of the snapshot; the widened-table test fails (paste). Revert.
- **Claude-runs:** the 0.6.5 hook tests (`tests/test_hooks_scope.py` account cases) pass unchanged.
- **Claude-runs:** ruff, mypy, full `pytest` green.

**Done when:** all pass.
