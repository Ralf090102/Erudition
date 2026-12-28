# 16 daily-mac

The whole suite runs on a Mac each day that `main` changed, so a fault on macOS shows the day after it came and not at the release (D16).

## Why

Tests runs on macOS for a release pull request alone. At v22's release, on 2026-12-28, that was the first Mac to see three days of work. The day took ten runs. They named two true faults of Erudition on a Mac, one setting that `erudition upgrade` didn't hand on, and over ten tests that a slow machine turns red. Each run costs about 50 minutes, since GitHub gives this repo about five Macs at once.

## Behaviour

1. `tests.yml` starts once a day by `schedule` and by hand (`workflow_dispatch`, on any branch). Such a run has macOS alone: the 12 shards of `test`, `upgrade`, and `Tests summary`, which proves as ever that each cell's shards ran every collected test once. No other job of it takes a machine: `locked`, `smoke`, `walks`, `lint`, `bootstrap-smoke` and `release-check` are skipped, and the summary counts a skipped job as passed in these two kinds of run alone.
2. The run is at 04:17 UTC, when it is night in America: on 2026-12-28 five Mac jobs asked for between 15:21 and 16:07 UTC never got a machine.
3. **Nothing new, nothing run:** a scheduled run whose `main` has no commit of the last 26 hours ends green after one small job on Ubuntu that says so. One by hand always runs.
4. A push and a pull request have the same jobs as before, under the same names. Release takes no notice of the daily run: it asks for a run of a push (`release.yml`, `release_check.py`), and a test holds both.
5. A Mac job that GitHub lost is no fault. `CLAUDE.md`'s three signs count here too, and the sentence gets the form of 2026-12-28: no machine took the job, so it has no steps at all.
6. **Who hears of it:** GitHub writes to whoever last changed the schedule. `CLAUDE.md` says: the last daily run is read before a ticket that changes `erudition/` or `tests/` begins, and a release pull request is opened only when the last one is green on `main`'s head or on nothing but `specs/` before it; else it is started by hand first. A red one is cured at its cause in the next pull request.
7. The comments at the top of `tests.yml` that say when macOS runs are put right.

## Non-goals

macOS on ordinary pull requests; dropping macOS from the release pull request; a rerun of lost jobs by a workflow, which would need a token that can write; a message to anywhere but GitHub's own mail; arm64 Macs.

## Files

**May touch:** `.github/workflows/tests.yml`, `tests/test_release_workflow.py`, `tests/test_release_check.py`, `CLAUDE.md`, `README.md`.
**Must not touch:** `erudition/`, `.github/workflows/release.yml`, `scripts/release_check.py`, `scripts/dependency_check.py`.

## Depends on

06 (05 and 06 change `tests/test_release_workflow.py` and `CLAUDE.md` too).
