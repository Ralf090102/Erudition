# 04 mac-after

A release no longer waits for the full macOS run. It follows by itself, and a red one is told to those who have to know.

## Behaviour

1. **After each release** the Release run's last job, once the tag is made, starts `Daily Mac` on that tag (`gh workflow run daily-mac.yml --ref v<x>`). So the run's commit, what it checks out and what `already_tested.py` finds of it are the released commit, also when `main` has moved on. The daily run stays, and skips a commit whose full run was green.
2. **A release pull request** runs Windows and Linux on both Pythons, and of macOS only `upgrade` (D3).
3. **A part that failed hands in what ran too,** so the names of the failed tests are there. `Tests summary` stays red for it.
4. **The last job of `Daily Mac` reports,** when the run is on `main` or on a release's tag and its tests really ran. It holds `main`'s copy of the script and no other code:
   - **Red:** it opens an issue with the names of the failed tests, the version and a link. While one is open, it adds a comment there. A name that doesn't look like a test's is left out and counted.
   - **Green:** it closes the open issue, naming the run.
   - **Only lost Macs** (`CLAUDE.md`'s signs, a job without any step among them), or a run that somebody ended: it says nothing.
5. **The thread that released** sets a task for itself in T3 Code, once, 80 minutes after the release: read that run. Green: it says nothing. Still going on, or a Mac was lost: it starts the lost parts again, those alone and once, and looks again after 40 minutes. Red: it finds out whether the fault is Erudition's.
6. **A fault of Erudition's on Macs:** the pin goes back to the version before by an edit of `System/pins.toml` (`erudition pin` only raises it), so that no other machine is offered this one, and the fix goes out as the next release. The user hears of both, with `erudition upgrade --back` for a Mac that installed it. **A fault of a test:** it is cured in the next pull request, and the user hears one sentence.
7. **A release started by hand** (`release.yml`'s dispatch) publishes only a commit whose `Tests` run on `main` was green. Today it doesn't ask, and the message after a failed release advises just that dispatch.
8. **`CLAUDE.md`'s rules on releasing** say all of this in place of today's first rule. `pytest -m speed -n 0` on the Mac runs beside the pull request's checks and no longer before it.

## Non-goals

A workflow that starts lost parts again (the critic: it needs a token that can write to all runs, and the thread looks anyway); a message to anywhere but GitHub's issue and the thread; a release that is taken back from PyPI by a workflow; the page telling of a red run.

## Files

**May touch:** `.github/workflows/daily-mac.yml`, `.github/workflows/tests.yml`, `.github/workflows/release.yml` (one job at its end), `scripts/release_check.py` (rule 7 alone), `tests/test_release_check.py`, `scripts/mac_report.py` (new), `tests/test_mac_report.py` (new), `scripts/already_tested.py` and its test, `tests/test_release_workflow.py`, `CLAUDE.md`, `README.md`, `specs/`.
**Must not touch:** `erudition/`, the jobs of `release.yml` that build, publish and tag.

## Depends on

01.
