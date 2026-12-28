# 03 flaky-tests

The two tests that still turn a run red now and then are cured at the cause.

## What is known

1. `test_vaultscan.py::test_a_second_write_of_the_same_size_in_the_same_tick_is_seen`, case `0.0156-0-0.06` with "asks each file" (51578729279, Ubuntu, Python 3.11): after the wait the note's text is right, but a further look read the file again (166 reads, not 165). Lead: the test waits 60 ms, `vaultscan._FINE_TICK` is 50 ms, and a busy machine or the system's own coarse file clock takes the rest.
2. `test_ui_live.py::test_an_old_doctor_result_is_asked_for_once_by_a_page_that_only_asks`, case "it leaves a result" (51540929978, Ubuntu): 25 hours later doctor wasn't started again (1 run, not 2). Lead: `ran()` waits at most 10 s for doctor's runs and then divides the count, rounded down, by the number of accounts; with one account's run still to come on a slow machine, 3 of 4 reads as "1, not 2". It can't be the pause between two looks: the test sets that to 0.

Leads, not findings: the cause is what check 1 shows.

## Behaviour

1. Each is first made to fail on purpose, by load or by playing the order of events that the lead names. The cause is written into the pull request in a sentence.
2. If the test is wrong, it waits for the event it means, or plays the clock. No limit is raised, no sleep is made longer, nothing is run again to get a pass, and what the test claims stays as strict as it is.
3. If Erudition is wrong, a test that always shows it comes first, then the cure (D7). It is logged under Amendments and goes out with the next release.
4. **Can't be made to fail** in 1,000 runs under load on Linux and what the leads suggest: the ticket stops there and goes to the user with what was tried.
5. The runs on Linux and Windows are made by a workflow on a throwaway branch, which is never merged and is deleted at the end.

## Non-goals

The five that were cured since; the speed limits (05); other tests that use a clock.

## Files

**May touch:** `tests/test_vaultscan.py`, `tests/test_ui_live.py`, `tests/ui_world.py`, `erudition/vaultscan.py`, `erudition/ui.py`, `erudition/health.py`, `erudition/doctor.py` (Erudition only under rule 3).
**Must not touch:** `erudition/guard.py`, `erudition/hook_guard.py`, `scripts/`, and `.github/` in what is merged.

## Depends on

0.25.0 merged.
