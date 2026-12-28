# 17 stalls

A run in which the machine stops for a moment here and there, on purpose and in a way that can be played again, finds the tests that only a fast machine passes before CI does by chance (D17).

## Why

At v22's release nearly every red run came from a pause at the wrong moment. Load doesn't find these: on 2026-12-28 one of the tests passed nine times out of nine under a load of 40 and failed at once when the one program it waits for answered 1.2 s late. A pause has to come where one part waits for another. Two further ones were found by a run in which no file counts as freshly written.

## What is known: four tests that must be found

All four are red on some machine at 714997bf and cured in 0.25.0.

| Test | The pause that fails it |
|---|---|
| `test_ui_accounts.py::test_home_says_to_the_owner_alone_that_the_machine_pages_changed` | more than 0.1 s between a file's change and the next question |
| `test_threadgroups.py::test_a_thread_that_joins_leaves_or_renames_a_group_shows_so_in_a_page_that_is_open` | 1 s in the third round of T3 Code's threads, before it knows whom to ask |
| `test_walks.py::test_a_saved_path_of_the_server_holds[group-of-a-thread-that-the-account-took-over]` | an answer of the stand-in for T3 Code that takes over 1 s |
| `test_changes.py::test_documents_of_one_look_are_what_each_is_alone` | over 0.5 s until the inputs are read |

## Behaviour

1. `tests/stalls.py`, a plugin that only `pytest -p stalls --stalls=<seed>` loads. Without it nothing changes. It pauses the process at four places:
   - a thread that is started begins late;
   - whoever waited for another (`Event.wait`, `Condition.wait`, `Thread.join`, `queue.get`) goes on late;
   - a program that was started, a test's stand-in among them, gives its answer late;
   - no file counts as freshly written (`vaultscan`'s two ticks are 0).
2. Most places get no pause, one in twenty one of 0.05 to 1.5 s, and one test at most 5 s of pauses in all. Which ones comes from the seed, the test's ID and how many places of that kind were passed before. The pauses are real time, by the clock as it was before a test moved it.
3. The walks' own server is a process apart (`scripts/walks/child.py`): it loads the same pauses when the run has them. Any other process that a test starts has none inside, and the docstring says so.
4. Left out are the tests with the markers `speed`, `wheels` and `smoke`, and those with a new one, `own_clock`: a test that is about the length of a pause itself, as the six of `test_vaultscan.py` on two writes in one tick are. Each `own_clock` gives its reason in the mark.
5. **What a red test says:** the seed, the pauses it had (place, length, file and line), and the command that plays it again. Two threads can still swap places from one run to the next, so a test that falls isn't bound to fall each time.
6. **Where it runs:** a workflow of its own, `Stalls` (`.github/workflows/stalls.yml`), daily on `main` under 16's rule of 26 hours and by hand: Ubuntu, Python 3.15, three shards, the run's number as the seed, 40 minutes at most. No pull request waits for it, and it is no required check.
7. **What it finds** is handled as `CLAUDE.md` says of flaky tests: cured at its cause, the test or Erudition (D7), never by a longer limit alone. The seed goes into the pull request.
8. **What it finds at the start:** five seeds on the ticket's own branch. Up to ten tests, those that fell for the most seeds, are cured here; the rest goes to `specs/backlog.md` with test and seed, and carries the mark `falls_when_stalled`, which `Stalls` counts and doesn't run. A test is given that mark in this ticket only.
9. `CLAUDE.md`: how to play a seed at home, and that a test which waits is run with three seeds before its pull request.

## Non-goals

Load; pauses inside Erudition's hooks and programs that a test starts; Windows and macOS (16 has the real Mac); a check that blocks; pauses in the page checks and in the walks that click through a browser.

## Files

**May touch:** `tests/stalls.py` (new), `tests/test_stalls.py` (new), `.github/workflows/stalls.yml` (new), `scripts/walks/child.py`, `pyproject.toml` (the two marks), `tests/test_release_workflow.py`, `tests/ui_world.py`, `CLAUDE.md`, `specs/backlog.md`, the tests that rule 8 cures or marks, and `erudition/` for a fault under D7, never `guard.py`, `access.py` or `hook_guard.py`.
**Must not touch:** `.github/workflows/tests.yml`, `tests/pace.py`.

## Depends on

05 (the marker `speed`), 16 (the rule of 26 hours).
