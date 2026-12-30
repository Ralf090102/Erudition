# 01 once

A run asks first what is left to test. The same files are never tested twice.

## Behaviour

1. **A first job, `look`,** in `tests.yml` runs `scripts/what_to_test.py` and gives one answer, with its reason in the run's summary. A pull request gets `texts` (ticket 02) or `everything`. A push to `main` gets one of four:
   - `texts`: every file that changed is a text
   - `nothing`: a green run had these very files, on Windows and Linux with both Pythons
   - `the rest`: a green run had these very files, and of those four cells the ones it lacked are left
   - `everything`
   macOS is none of the four: 04 sees to it.
2. **Which files were tested** is told by git's tree, the one that was checked out (for a pull request GitHub's merge with `main`, not the branch's head). `Tests summary` of a run that was asked for `everything` hands in a file: that tree and the cells that ran. On a push the script takes the merge's second parent, finds the newest `Tests` run on it, and compares that file's tree with the push's own.
3. **What counts:** the run belongs to `tests.yml`, is complete and green, and its head lies in this repo and in no fork. A push that is no merge, anything else, and any answer that can't be read is `everything`.
4. **`Tests summary` proves it again.** When `look` names a run, the summary fetches that run's file itself and compares its tree with its own checkout. It is red when they differ, when a part ran that wasn't asked for, and when one is missing that was.
5. **After an ordinary merge** `main` runs `the rest`: Windows on Python 3.15, which pull requests leave out. Nobody waits for it.
6. **After a release's merge** it is `nothing`: `Tests` ends green within a minute, and the Release run follows as today.
7. **A release that was merged when `main` had moved** has another tree and runs everything first. So does any push that changes `__version__` and isn't covered, and then `upgrade` on macOS is part of everything (D3).
8. **`Speed`** hands in a file of its own, and only when it measured: on an ordinary pull request it is green without having measured anything. On `main` it takes over a release pull request's result by rules 2 and 3.
9. The required checks keep their names and always report (D6).

## Non-goals

Taking over a result from one pull request to another; tests chosen by touched file; a change to what a pull request runs, but for 02 and 03.

## Files

**May touch:** `scripts/what_to_test.py` (new), `tests/test_what_to_test.py` (new), `.github/workflows/tests.yml`, `.github/workflows/speed.yml`, `.github/workflows/daily-mac.yml` (it calls `tests.yml`, and has to grant what `look` needs: `actions: read`), `scripts/already_tested.py` and its test, `tests/test_release_workflow.py`, `tests/test_release_check.py`, `CLAUDE.md`, `README.md`, `specs/`.
**Must not touch:** `erudition/`, `.github/workflows/release.yml`, `scripts/release_check.py`.

## Depends on

Nothing.
