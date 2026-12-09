# 02 doctor-json: eval

- **Claude-runs: text unchanged.** Every existing test that asserts on doctor text passes with its assertions untouched:
  - `tests/test_doctor.py`
  - `tests/test_bootstrap_scope.py`
  - `tests/test_review_fixes.py`
  - `tests/test_bug_sweep_v6.py`
  - `tests/test_denyrules.py`
  - `tests/test_canary_v6.py`
  - `tests/test_canary.py`

  Before the change, capture one normal run and one `--scope` run on the existing fixtures as a golden file:
  - normalise the temp path to `<tmp>`
  - stub `claude`, `gh` and `git` identity lookups the way the existing tests do, so login, gh and email lines are deterministic

  The new code reproduces both captures byte for byte.
- **Claude-runs: JSON shape.** On a fixture with a missing command, a broken skill link and a stale lock, `doctor --json` gives:
  - one `commands` record with `subject` = the command
  - `skills` with `fail` and a non-null `fix`
  - `access` with `warn`
  - `failed` true, exit 1

  On a healthy fixture: `failed` false, exit 0. Show each test failing once on a deliberately broken variant: drop `fix`, or leave `failed` false.
- **Claude-runs: registry.**
  - A test compares `CHECK_IDS` with a frozen copy kept in the test. A rename or removal fails it; an addition only needs the copy updated.
  - A second test runs both doctor modes on fixtures and asserts every emitted ID is in `CHECK_IDS`.
- **Claude-runs: early exits.** All are valid JSON:
  - no vault: one `vault` fail, `"vault": null`, exit 1
  - bad manifest: `vault` fail
  - scope-shell refusal: `scope` fail, and no cache file written
- **Claude-runs: cache.**
  - A personal run writes `.erudition/doctor/<host>/personal.json`, and `--scope acme` writes `…/acme.json`. Each equals the `--json` stdout apart from `generated_at`.
  - `.erudition/.gitignore` exists afterwards.
  - A `--home` run writes nothing, and neither does `--scope ../x` or an unknown account.
  - With the writer monkeypatched to raise `OSError`: one stderr line, same exit code. Use the monkeypatch, not a read-only folder, because that doesn't block writes on Windows.
- **Claude-runs: `notes`.** A writable zone whose entry is a file passes `notes` (fails on the `is_dir()` code).
- **Claude-runs: work account.** As a work account, `erudition doctor --json` still refuses with exit 1.
- **Claude-runs:** `pytest -m smoke` (the venv's installed entry point, as the smoke suite runs it), then the full suite, ruff and mypy.
- **Claude-runs (08, personal-account session on the Mac):** `erudition doctor --json` and `doctor --scope tuncarp --json` parse, and their IDs match the registry. With one skill link removed, `skills` is `fail` and the exit code is 1; restore the link. **User-checks (wingoat11, personal account):** the same two commands parse.

**Done when:** every check above passes and the change is merged into `v7/build`.
