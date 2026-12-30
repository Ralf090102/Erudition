# 04 mac-after

A release no longer waits for the full macOS run. It follows by itself, and a red one is told to those who have to know.

## Behaviour

1. **After each release** `Daily Mac` starts by itself, on exactly the commit that was released, also when `main` has moved on since. The daily run stays, and skips a commit whose full run was green.
2. **A release pull request** runs Windows and Linux on both Pythons, and of macOS only `upgrade` (D3).
3. **When a macOS run ends,** a workflow of its own reads it. It holds `main`'s copy only and checks out no other code:
   - **Lost Macs alone** (`cancelled`, the step without a result, no log): those parts are started again, once. Nothing else is ever started again.
   - **Red:** it opens an issue with the names of the tests that failed, the released version and a link. While one is open, it adds a comment there.
   - **Green:** it closes the open issue, naming the run.
4. **The thread that released** sets a task for itself in T3 Code, once, 80 minutes after the release: read that run. Green: it says nothing. Still going on: it looks again after 40 minutes. Red: it finds out whether the fault is Erudition's.
5. **A fault of Erudition's on Macs:** the pin goes back to the version before, so that no other machine is offered this one, and the fix goes out as the next release. The user hears of both, with `erudition upgrade --back` for a Mac that installed it. **A fault of a test:** it is cured in the next pull request, and the user hears one sentence.
6. **`CLAUDE.md`'s rules on releasing** say all of this in place of today's first rule. `pytest -m speed -n 0` on the Mac runs beside the pull request's checks and no longer before it.

## Non-goals

A message to anywhere but GitHub's issue and the thread; a release that is taken back from PyPI by a workflow; the page telling of a red run.

## Files

**May touch:** `.github/workflows/daily-mac.yml`, `.github/workflows/mac-report.yml` (new), `.github/workflows/tests.yml`, `scripts/mac_report.py` (new), `tests/test_mac_report.py` (new), `scripts/already_tested.py` and its test, `tests/test_release_workflow.py`, `CLAUDE.md`, `README.md`, `specs/`.
**Must not touch:** `erudition/`, `.github/workflows/release.yml`, `scripts/release_check.py`.

## Depends on

01, 03.
