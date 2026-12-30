# 01 once

A run asks first what is left to test. The same files are never tested twice.

## Behaviour

1. **A first job, `look`,** in `tests.yml` runs `scripts/what_to_test.py` and gives one of four answers, with its reason in the run's summary:
   - `everything`
   - `texts`: every changed file is a text (ticket 02 says which those are)
   - `the rest`: a green run had these very files, and these cells of Windows, Linux or macOS are still missing
   - `nothing`: a green run had them all
2. **Which files were tested** is told by git's tree. `Tests summary` of a run in which everything ran hands in a small file: the tree, and the cells that ran. On a push to `main` the script finds the merged pull request of the commit and its newest `Tests` run on its last head, and compares that file's tree with the commit's own.
3. **What counts:** the run belongs to `tests.yml`, is complete and green, and its head lies in this repo and in no fork. Anything else, and any answer that can't be read, is `everything`.
4. **After an ordinary merge** `main` runs `the rest`: Windows on Python 3.15, which pull requests leave out. Nobody waits for it.
5. **After a release's merge** it is `nothing`: `Tests` ends green within a minute, and `release.yml` goes on as today, unchanged. A release that was merged when `main` had moved has another tree, so it runs everything first.
6. **`Speed`** on `main` takes over the release pull request's result by the same rule.
7. `Tests summary` is green for exactly what `look` asked for: a part that ran and wasn't asked for is as red as one that is missing.
8. The required checks keep their names and always report (D6).

## Non-goals

Taking over a result from one pull request to another; tests chosen by touched file; a change to `release.yml` or to what `release_check.py` decides.

## Files

**May touch:** `scripts/what_to_test.py` (new), `tests/test_what_to_test.py` (new), `.github/workflows/tests.yml`, `.github/workflows/speed.yml`, `scripts/already_tested.py` and its test, `tests/test_release_workflow.py`, `scripts/dependency_check.py`, `tests/test_dependency_check.py`, `CLAUDE.md`, `README.md`, `specs/`.
**Must not touch:** `erudition/`, `.github/workflows/release.yml`, `scripts/release_check.py`.

## Depends on

Nothing.
