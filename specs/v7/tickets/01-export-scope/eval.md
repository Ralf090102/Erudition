# 01 export-scope: eval

- **Claude-runs:** a new test fails on the old code, and its failing output is pasted. The fixture is an account granted on `shared/a` and `shared/b`, with a note in `shared/b` that has `touched_by: [that account]`. `access export shared/a` does not contain that note, and still contains:
  - a personal note with the same `touched_by`
  - every note of `shared/a`
  - `shared/a`'s Log lines
- **Claude-runs:** `test_export_takes_the_zone_its_log_and_notes_the_account_touched` in `tests/test_access_cli.py` asserts today that the `professional/tuncarp` export contains a note of the fixture's `shared/*` zone. That is the leak.
  - The assertion flips to "not in the export", and the flipped test is the one shown failing on the old code.
  - A personal note the account touched stays in the export. If the fixture has none, add one and assert it.
  - Every other export test passes unchanged (`tests/test_access_cli.py`, `tests/test_scope_cli.py`).
  - Then the full suite, ruff and mypy.
- **Claude-runs (08):** on the real vault, export a `shared/*` zone whose account is also granted on another shared zone. No note of the other zone appears.

**Done when:** the new test fails before the change and passes after, the suite is green, and the change is merged into `v7/build`.
