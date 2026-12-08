# 03 enforce-everywhere: eval

- **Claude-runs:** `pytest tests/test_server_scope.py tests/test_hooks_scope.py tests/test_digest*.py` green on the v6 fixture (paste), with new cases: write to `shared/reference` refused with the rule in the message; write to a granted `shared/kioku` note allowed; `append_log_line` to a non-loggable project refused; digest drops a line for an ungranted project and reports the count.
- **Claude-runs:** the v5 canary snapshot (`scripts/make_snapshot.py --canary`) and the personal snapshot are byte-identical to 0.6.5 (paste the diff command and its empty output).
- **Claude-runs (bite):** remove the `write` check in `str_replace_in_note`; the shared-reference write test fails (paste). Revert.
- **Claude-runs:** `grep -n "ERUDITION_SCOPE\|readable(\|writable(" erudition/` shows only `access.py`/`config.py` compatibility lines (paste).
- **Claude-runs:** ruff, mypy, full `pytest` green.

**Done when:** all pass.
