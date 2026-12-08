# 07 canary-concurrency: eval

- **Claude-runs:** `pytest tests/test_canary.py tests/test_concurrency_accounts.py` green (paste the sweep counts per account and surface).
- **Claude-runs (bites):** each bite in the PRD, plus: `decide` ignores deny → deny marker reached; `logline.vault_lock` bypassed in `append_to_note` with a 50 ms delay injected between read and write (a subprocess wrapper, so the race happens every run) → a lost line; stamp skipped → `touched_by` assertion fails. Paste each failure. Revert.
- **Claude-runs:** the concurrency test passes 5 local runs in a row (paste timings); CI green on 3 OSes.

**Done when:** all pass and every bite fails.
