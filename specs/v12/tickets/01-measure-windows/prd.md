# 01 measure-windows

Where the Windows test job's ~700 s of pytest goes, what fails under xdist on a real Windows runner, and whether moving temp files off the scanned system drive helps. Numbers decide 02's disk step (D5), 03's `serial` group (D8) and the first estimate for 04 (D10).

## Behaviour

1. Branch `v12/measure` from `main` adds one file, `.github/workflows/measure.yml` (`on: pull_request`, `paths: [.github/workflows/measure.yml]` so it runs only there; `name: Measure`, so the `Tests` workflow is not involved beyond its normal run). Open it as a **draft PR** titled `v12 measure (do not merge)`.
2. Jobs, all `windows-latest`, Python 3.13, installed the way `tests.yml` installs today (`pip install -e . --group dev`) plus `pip install pytest-xdist pytest-timeout` inside the job (no `pyproject.toml` change). Each job records `Get-Date` before and after pytest:
   - `serial`: `pytest --durations=50 -p no:cacheprovider` once.
   - `xdist` (matrix `run: [1..5]`): `pytest -n auto --timeout 300 -p no:cacheprovider` with `-rfE` so every failure is named.
   - `temp-d` (matrix `run: [1..3]`): as `xdist`, with `TEMP`, `TMP` and pytest's `--basetemp` on `D:\t`. A first step runs `Test-Path D:\`; with no `D:` drive the job records "no D:" and stops, and that is the verdict for this option.
   - `devdrive` (matrix `run: [1..3]`): as `xdist`, after `samypr100/setup-dev-drive` pinned by full commit SHA, with `TEMP`, `TMP` and `--basetemp` on the Dev Drive.
   - `py311`: one `xdist` run on Python 3.11, since the matrix holds both.
3. Write `specs/v12/evidence/measure.md` (committed in 02's PR, not on `v12/measure`): per job the pytest seconds and job seconds (jobs API), the 50 slowest tests from `serial` with the tests in each `serial`-group file marked, worker count (the `N workers [M items]` line), every failure under xdist with its node ID and message, and the verdict for D5 (TEMP on `D:` and Dev Drive each: median pytest seconds vs the `xdist` median; kept if ≥15% faster, else dropped). Also record the per-cell passed/skipped counts from the latest green `main` run's `test` jobs as the count baseline for 03–05.
4. Close the draft PR unmerged and delete `v12/measure`.

## Non-goals

No change reaches `main`. No fix to a flaky test here; flakes are listed for 03.

## Data, state, persistence

Only `specs/v12/evidence/measure.md` persists. GitHub keeps the run logs.

## UI states

n/a: CI only.

## Edge cases

- The Dev Drive action fails to set up: recorded with its error; the Dev Drive option is dropped (D5) rather than debugged.
- An xdist run fails: its failures go on the flake list with the run number; the other runs still count for timing.
- Fewer than 4 workers reported: recorded; 04's estimate uses the real count.
- `--basetemp` on a path that doesn't exist: the job creates it first.
- No `D:` drive on the runner image: recorded as the `temp-d` verdict (GitHub has removed and restored it before).

## Files

**May touch:** `.github/workflows/measure.yml` on `v12/measure` only; `specs/v12/evidence/measure.md`; `specs/board.md` (evidence).

**Must not touch:** `erudition/`, `tests/`, `pyproject.toml`, `uv.lock`, `tests.yml`, `release.yml`, `main`.

## Depends on

None.
