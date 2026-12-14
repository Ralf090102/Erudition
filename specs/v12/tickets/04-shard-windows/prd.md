# 04 shard-windows (conditional)

Runs only if, after 03, a Windows `test` job's median over at least 3 PR runs is still over 5 minutes (D10). Otherwise this ticket is marked `done: not needed` on the board with those medians, and nothing below is built.

## Behaviour (if it runs)

1. First, locally: `pytest-split` (or its maintained fork `pytest-split-ng` if `pytest-split` fails on the pytest that `pytest>=7.0` resolves today) runs both groups of `--splits 2` under `-n 4 --dist loadgroup`, and the union check passes on the two report logs. If neither works with xdist, stop and bring it to the user. The one that works joins the `dev` group with `pytest-reportlog`. A `.test_durations` file is generated once with `pytest --store-durations -m "not smoke"` (serial, Mac or the Windows runner; say which) and committed. It is refreshed by hand only; a stale file costs balance, never coverage.
2. The `test` matrix gains a real `shard: [1, 2]` axis, with `exclude` entries removing `shard: 2` for macOS and Ubuntu (not `include`, which would overwrite `shard: 1` on the same cell). Windows cells run `--splits 2 --group ${{ matrix.shard }}`; macOS and Ubuntu (shard 1 only) run unsplit, chosen by a step-level `if: runner.os == 'Windows'` on the split arguments (no job-level `if`, 02 step 7). Every cell still runs `-n auto --dist loadgroup --max-worker-restart 0 --timeout 300`. `pytest-split` applies before xdist distributes, so a `serial` group's tests may land in either shard, each shard keeping them on one worker.
3. Each Windows shard writes the node IDs it ran with `pytest-reportlog` (`--report-log`, which records each test's `nodeid` and outcome, skipped included; not junitxml, whose classname/name don't map back to node IDs) as an artifact, and the cell's full ID list from `pytest --collect-only -q -m "not smoke"`.
4. A new job `Tests summary` (`needs: [test]`, `if: ${{ !cancelled() }}`, so a superseded run doesn't leave it red; ubuntu) downloads the artifacts and runs `scripts/shard_union.py`: per Windows × Python cell it fails unless the shards together hold exactly the collected IDs, with no ID missing and none run twice, and it fails if any `test` job's result isn't `success`. It prints both counts.
5. If a shard is still over 5 minutes (median of 3), go to `--splits 3` the same way and log it under Amendments.
6. The job count stays under GitHub's 20-concurrent-job cap; the ticket states the new total.

## Non-goals

No sharding on macOS or Ubuntu. No hash-based split. No change to Release or the merge gate (both already need every job green).

## Data, state, persistence

`.test_durations` (committed), `scripts/shard_union.py`, artifacts per run.

## UI states

n/a: CI only.

## Edge cases

- A new test absent from `.test_durations`: `pytest-split` still assigns it (average duration); the union check proves it ran.
- A shard that collects 0 tests: the union check fails on the missing IDs.
- A skipped shard job (e.g. a matrix typo): `Tests summary` fails because a `test` result isn't `success` and IDs are missing.
- Two shards both running a test: fails as "run twice".

## Files

**May touch:** `.github/workflows/tests.yml`, `pyproject.toml` (`dev` group only), `uv.lock`, `.test_durations`, `scripts/shard_union.py`, a test for it under `tests/`, `specs/board.md`, `specs/v12/plan.md` (Amendments).

**Must not touch:** `erudition/`, `release.yml`, the workflow's name and path, existing test bodies.

## Depends on

03.
