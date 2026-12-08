# 03 enforce-everywhere: eval

- **Claude-runs:** `pytest tests/test_server_scope.py tests/test_hooks_scope.py tests/test_digest*.py tests/test_refusals.py` green on the v6 fixture (paste). New cases: write to `shared/reference` refused with exactly `tuncarp has no grant to write this path`; read of `Memory/user_profile.md` and of a path that doesn't exist return the same text; write to a granted `shared/kioku` note allowed; `append_log_line` to an ungranted project refused; digest drops a line for an ungranted project and reports the count; each refusal adds one line to the refusal log with the full rule; the log is trimmed past 1 MB keeping the newest entries; lock deleted between two tool calls → the second refuses.
- **Claude-runs:** personal snapshot and canary snapshot (`scripts/make_snapshot.py`, `--canary`) byte-identical to 0.6.5 (paste the diff command and its empty output).
- **Claude-runs (bite):** remove the `write` check in `str_replace_in_note` → the shared-reference write test fails; put the zone name into the non-personal refusal text → the same-text test fails (paste both). Revert.
- **Claude-runs:** `grep -n "ERUDITION_SCOPE\|readable(\|writable(" erudition/server.py erudition/hooks.py erudition/digest.py erudition/pending.py erudition/search_index.py erudition/memory_sync.py` prints nothing (paste). (`bootstrap.py` keeps writing `ERUDITION_SCOPE` into the MCP env; `doctor.py`/`scope_cli.py` are 05's.)
- **Claude-runs:** scoped Stop with a modified `System/access.lock` in the fixture → no commit, the fixed status line; personal Stop commits it.
- **Claude-runs:** `scope_info` as tuncarp holds a deny count and no deny path.
- **Claude-runs:** ruff, mypy, full `pytest` green.

**Done when:** all pass.
