# 16 daily-mac

The whole suite runs on a Mac each day that `main` changed, so a fault on macOS shows the day after it came and not at the release (D16).

## Why

Tests runs on macOS for a release pull request alone. At v22's release, on 2026-12-28, that was the first Mac to see three days of work. The day took ten runs. They named two true faults of Erudition on a Mac, one setting that `erudition upgrade` didn't hand on, and over ten tests that a slow machine turns red. Each run costs about 50 minutes, since GitHub gives this repo about five Macs at once.

## Behaviour

1. **A workflow of its own,** `Daily Mac` (`.github/workflows/daily-mac.yml`), started by `schedule` and by hand (`workflow_dispatch`). It calls `tests.yml`, which gets `workflow_call`, so no step is copied. Its jobs have names of their own there (`mac / test (…)`), so a run by hand puts none of the required checks' names on a commit.
2. **What runs:** the 12 macOS shards of `test`, `upgrade` on macOS, and `Tests summary`. `smoke`, `locked`, `walks`, `lint`, `bootstrap-smoke` and `release-check` are skipped. In a daily run the summary is green only when `test` and `upgrade` are `success` and exactly `smoke`, `locked` and `walks` are `skipped`; it proves as ever that each cell's shards ran every collected test once.
3. **Nothing new, nothing run:** a first small job asks GitHub whether a full run of `Daily Mac` on exactly `main`'s head has ended green, and only then is the rest skipped, saying which run that was. It alone has `actions: read`. A run that skipped the rest isn't a full one and never counts as "the last daily run". One by hand always runs.
4. **When:** GitHub starts this repo's scheduled runs hours late (`dependencies.yml`, set to 05:23 UTC, began between 11:46 and 14:30 on the days before 2026-12-29), and five Mac jobs asked for between 15:21 and 16:07 UTC on 2026-12-28 never got a machine. The run should really begin between 02:00 and 11:00 UTC. The hour in the file starts at 20:17 and is put right by when the first five runs began.
5. A push and a pull request have the same jobs as before, under the same names. Release takes no notice of the daily run: it asks for a run of a push (`release.yml`, `release_check.py`), and a test holds both.
6. The daily run has a concurrency group of its own, so it neither waits for a push's run nor ends one.
7. A Mac job that GitHub lost is no fault: `CLAUDE.md`'s three signs count here too.
8. **Who hears of it:** GitHub writes to whoever last changed the schedule. `CLAUDE.md` says: the last daily run is read before a ticket that changes `erudition/` or `tests/` begins, and a release pull request is opened only when the last full one is green on `main`'s head, or on a commit from which `main` differs in nothing but `specs/`; else it is started by hand first. A red one is cured at its cause in the next pull request.
9. The comments at the top of `tests.yml` that say when macOS runs are put right.

## Non-goals

macOS on ordinary pull requests; dropping macOS from the release pull request; a rerun of lost jobs by a workflow, which would need a token that can write; a message to anywhere but GitHub's own mail; arm64 Macs.

## Files

**May touch:** `.github/workflows/daily-mac.yml` (new), `.github/workflows/tests.yml`, `tests/test_release_workflow.py` (the new file's rights; that a `uses:` of a file in this repo needs no pinned commit), `tests/test_release_check.py`, `CLAUDE.md`, `README.md`.
**Must not touch:** `erudition/`, `.github/workflows/release.yml`, `scripts/release_check.py`, `scripts/dependency_check.py`.

## Depends on

06 (05 and 06 change `tests/test_release_workflow.py` and `CLAUDE.md` too).
