# 17 stalls

A run in which the machine stops for a moment here and there, on purpose and in a way that can be played again, finds the tests that only a fast machine passes before CI does by chance (D17).

## Why

At v22's release nearly every red run came from a pause at the wrong moment. Load doesn't find these: on 2026-12-28 the walk of row 3 passed nine times out of nine under a load of 40, and failed at once when the program it asks answered 1.2 s late. A pause has to come where one part waits for another.

## What is known: four tests that must be found

All four are red on some machine at 714997bf and cured in 0.25.0.

| | Test | What fails it |
|---|---|---|
| 1 | `test_ui_accounts.py::test_home_says_to_the_owner_alone_that_the_machine_pages_changed` | no file counts as freshly written: more than 0.05 s (`vaultscan._FINE_TICK`) went by between a file's change and the next question |
| 2 | `test_threadgroups.py::test_a_thread_that_joins_leaves_or_renames_a_group_shows_so_in_a_page_that_is_open` | 1 s in the third round of T3 Code's threads, between a round's beginning and its first question. Only locks are taken there |
| 3 | `test_walks.py::test_a_saved_path_of_the_server_holds[group-of-a-thread-that-the-account-took-over]` | every answer of the stand-in for T3 Code takes over 1 s, inside the caller's time limit. One late answer alone doesn't do it |
| 4 | `test_changes.py::test_documents_of_one_look_are_what_each_is_alone` | over 0.5 s until the inputs are read |

**A fifth, open in 0.25.0:** with pauses in the walker and its server the walk of row 3 falls there too, by the rule that the account isn't told the private group's name. It was judged on 2026-12-29 and is the walk's fault: the account sees its own thread alone, with the group that T3 Code named last for it (v22/07, rule 12), while the made-up T3 Code takes the thread out of that group in the moment of the takeover. Cured in the walk, with 16 (its first full run on macOS was red by it): an answer is held to what the server had heard when it was asked.

**Five more, from 03's runs under load** (2026-12-29, five copies of two files at once on GitHub's Windows: one machine red in 8 of 25 runs, the other in none; Linux green 200 of 200 times). None has turned an ordinary run red so far, and none is judged yet:

- `test_ui_live.py::test_what_a_transcript_shows_is_asked_of_t3_code_at_once` (3 times), `test_a_question_waits_a_moment_for_t3_code_and_no_longer` (2), `test_a_thread_that_only_writes_on_is_left_to_the_round` (2: "words" and "words before a tool") and `test_t3_code_that_knows_later_is_asked_again_a_few_times_and_not_too_often` (1). The one message that was kept has T3 Code asked about both threads in one moment, so a round ran after the test took the first for over. Lead: the helper `settle` stops waiting for the first round after 100 looks and says nothing.
- `test_vaultscan.py::test_a_note_changed_under_its_second_name_is_seen_after_fifteen_seconds` (2 times).

**A first form was tried** ([evidence/stalls-trial.md](../../evidence/stalls-trial.md)): it finds rows 2 and 4 in 4 of 24 and 3 of 8 seeds at 714997bf and in none after the cures, and a seed that failed fails again in 13 of 15 tries.

## Behaviour

1. `tests/stalls.py`, a plugin that only `pytest -p stalls --stalls=<seed>` loads (`pythonpath = ["tests"]` in `pyproject.toml`, else pytest doesn't find it that early). Without it nothing changes.
2. **No file counts as freshly written** (`vaultscan`'s two ticks are 0) for the whole run, in every test without the mark of rule 6. That is no pause and isn't drawn.
3. **Pauses** come at five places:
   - a thread that is started begins late;
   - whoever waited for another (`Event.wait`, `Condition.wait`, `Thread.join`, `queue.get`) goes on late; of those that call one another only the outermost counts;
   - whoever takes a lock that Erudition made gets it late;
   - a program that was started begins late itself, inside the time limit of whoever called it, with the same process number, and the test sees the arguments it gave;
   - a program can be slow for a whole test: then each start of it from one line is late by the same time.
4. **How they are drawn:** a place is a kind, a file and a line. The seed, the test's ID and the place say whether it gets a pause (one in ten), at the how-manieth pass of that line (1 to 20, the early ones more often) and how long (0.05 to 1.5 s). So a pause doesn't hang on how many others came before it. A process has at most 5 s of them for one test; the starts of a slow program don't count, since only their caller waits. The pauses are real time, by the clock as it was before a test moved it.
5. **The walks' own server** is a process apart (`scripts/walks/child.py`), started once for many tests: the order it is given (`scripts/walks/ground.py`) carries the seed and the test's ID, and it writes its pauses to a file that the message reads. Any other process that a test starts has none inside, and the docstring says so.
6. **Left out** are the tests with the markers `speed`, `wheels` and `smoke`, and those with a new one, `own_clock`, which gives its reason: a test that is about the length of a pause itself (six cases of `test_vaultscan.py` on two writes in one tick), or one in which Erudition rightly gives up after a time that it promises, as the guard does after 3 s; the mark names that limit.
7. **What a red test says:** the seed, the pauses it had (place, pass, length), and the command that plays it again. Two threads can still swap places from one run to the next, so a test that falls isn't bound to fall each time.
8. **Where it runs:** a workflow of its own, `Stalls` (`.github/workflows/stalls.yml`), by schedule under 16's rule 3 (its own last full green run of `main`'s head) and by hand: Ubuntu, Python 3.15, three shards, the run's number as the seed, 40 minutes at most. Its hour in the file is 22:17 UTC; GitHub is short of no Ubuntu machine, so when it really starts doesn't matter. No pull request waits for it, and it is no required check.
9. **What it finds** is first judged: is a loss, or something shown to an account, true of Erudition as it is released? Then `plan.md`'s rule on such faults counts. Else it is handled as `CLAUDE.md` says of flaky tests: cured at its cause, the test or Erudition (D7), never by a longer limit alone. The seed goes into the pull request.
10. **What it finds at the start:** five seeds on the ticket's own branch. Up to ten tests, those that fell for the most seeds, are cured here. The rest, and whatever five further seeds find, goes to `specs/backlog.md` with test and seed and carries the mark `falls_when_stalled`, which `Stalls` counts and doesn't run. Then the ticket ends: a fault that needs one certain pause shows in few seeds, so later runs will find new ones. A test is given that mark in this ticket only.
11. `CLAUDE.md`: how to play a seed at home, and that a test which waits is run with three seeds before its pull request.

## Non-goals

Load; pauses inside Erudition's hooks and programs that a test starts; Windows and macOS (16 has the real Mac); a check that blocks; pauses in the page checks and in the walks that click through a browser.

## Files

**May touch:** `tests/stalls.py` (new), `tests/test_stalls.py` (new), `.github/workflows/stalls.yml` (new), `scripts/walks/child.py`, `scripts/walks/ground.py`, `scripts/walks/server.py` and `scripts/walks/around.py` (the fifth), `pyproject.toml` (the two marks, `pythonpath`), `tests/test_release_workflow.py`, `tests/ui_world.py`, `CLAUDE.md`, `specs/backlog.md`, the tests that rule 10 cures or marks, and `erudition/` for a fault under D7, never `guard.py`, `access.py` or `hook_guard.py`.
**Must not touch:** `.github/workflows/tests.yml`, `tests/pace.py`.

## Depends on

05 (the marker `speed`), 16 (its rule 3).
