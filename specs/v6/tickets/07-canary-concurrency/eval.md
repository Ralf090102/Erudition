# 07 canary-concurrency: eval

- **Claude-runs:** `pytest tests/test_canary.py tests/test_concurrency_accounts.py` green (paste the sweep counts per account).
- **Claude-runs (bites):** one per surface, as v5/07 did (each must leak its marker or lose a line): `decide` ignores deny → deny marker reached; snapshot ignored → widened-grant marker reached; lock skipped in `append_to_note` → a lost line under concurrency; stamp skipped → `touched_by` assertion fails. Paste each failure.
- **Claude-runs:** the concurrency test passes 5 runs in a row locally (paste timings); CI green on 3 OSes.

**Done when:** all pass and every bite fails.
