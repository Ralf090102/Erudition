# 01: the record of an upgrade's steps

Measured and run on the Mac on 2026-12-31, beside other work. The tests of the record are `tests/test_installsteps.py` (74, 59 s in one process). They run the real uv with small wheels that stand in for the releases. Only check 6 has wheels of this repo.

`pytest tests/test_installsteps.py`: 74 passed. With the seeds 251, 252 and 253 of `stalls`: 74 passed each time.

## Check 1: the record after each step

`test_the_record_names_what_is_done_after_each_step` (an install; a version that is there; one that is damaged; one that turns out to be another), `…_after_each_step_back`, and two tests of a second try without uv's cache. The table of `prd.md` is written out by hand in `RUNS`: for each step of the installer the plan and what is done. All passed.

Red once each:

| Broken on purpose | Red |
|---|---|
| `in use` ends with `switched` | 5 tests |
| no step `checked` for a version that is there | that case |
| a version that is there is planned as an install | that case |
| `installed` doesn't join the plan | "one that turns out to be another" |
| `again` is never said | the second try |
| only the second try's seconds count | `test_the_seconds_of_all_steps_are_the_time_since_the_command_began` |
| the seconds come from the time of day | that one, and the one with a clock that is set back |
| `published` is done although nobody proved it | both cases without a proof |

"Damaged" is two cases. What `is_here` sees before the run begins has `installed` in its plan from the start. What only the comparison with the wheel or the check finds has it from uv's first step on, which is when the plan changes.

## Check 2: killed after each step

`test_a_run_that_is_killed_leaves_the_steps_it_has_done_and_the_next_one_begins_its_own`: 16 steps of an install and 10 of going back, each ended there in a process of its own. The record names the steps that were done, and the next run's record is its own, with one state and nothing done. No temporary file is left. All 26 passed. A process that is killed between the writing and the renaming leaves one `.steps.json-<hex>.new`, which `sweep` deletes (`test_what_a_run_leaves_that_is_killed_as_it_writes…`).

**This check found a fault.** A run that first finishes a killed one took the `at` that it writes for that one for its own: 8 of the 26 were red. What is told before `begin` is left out now.

Red once: `sweep` without the record's name.

## Check 3: it can't be written

`test_a_record_that_cannot_be_written_changes_nothing_of_the_install`: a full disk (a stand-in that makes the file and then raises), an error that isn't the system's, a folder with something in it, a read-only file, a link. Each for an install that works and one that fails: the exit code, every line, the versions, `current` and `state.json` are those of a run without it. What a link leads to stays as it was. All 10 passed.

Red once: without the `suppress` around the write 7 of 11 were red, since the install ended with the error.

A folder in which nothing at all can be written stops a run before it begins, as before.

## Check 4: held for the whole run

`test_a_record_that_another_program_holds_is_tried_once_at_each_write` holds the file with a handle that shares it with nobody. **Not run on Windows here: that is CI's part.** On the Mac a stand-in refuses each replacement: 8 tries for the 8 writes of an install, no line more, and the old record stays byte for byte.

`test_a_write_waits_neither_for_a_program_that_holds_the_file_nor_for_the_disk` plays Windows' branch of the writer on any system. Red once: with `versions.put`, which tries 200 times and waits for the disk.

## Check 5: whose record it is

`test_the_record_names_each_state_before_it_is_written`: looked at before and after each time that `state.json` or `steps.json` takes its place, in an install, a step back, a run that fails and one that nobody published. Red once: with the two writes in the other order, all 4.

`test_a_run_that_does_nothing_leaves_the_record_of_the_failure_before_it`: nothing to do, `--check` in three forms, an older version without `--older`, no way back, another run at work, overtaken by another version and by the same one. The record is the same byte for byte, and `state.json` has the `at` that it names. Red once: with a record that begins before the run knows that it does anything.

Two runs at once:

| | |
|---|---|
| the next run begins while this one says its last lines | the record is the next one's |
| the next one has the lock and has written its record, but not yet its state | the same |
| one asks PyPI while the other installs the same version | the record of the one that installed |
| two processes for two versions | the record is that of the run `state.json` tells of |

The last step comes after the run let go of the lock. So it takes the lock once more, without waiting, and looks whether `state.json` is still its own. Red once each: written without a look (2 tests), and with the look but without the lock (1).

## Check 6: with a real wheel

`test_versions.py::TestReleases::test_the_steps_of_an_install_add_up_to_the_time_it_took`: passed. Two installs, measured once more by hand:

| | Sum of the seven steps | From the command's start to its last line | From the start of the process |
|---|---|---|---|
| 0.90.1 to 0.90.4 | 3.091 s | 3.091 s | 3.147 s |
| 0.90.4 to 0.90.5 | 3.213 s | 3.213 s | 3.257 s |

The seven of the first: published 0.561, fetched 0.433, installed 0.758, checked 1.158, in use 0.073, page 0.104, tidied 0.004. Red once: without the step `ended`, and with a clock that begins 0.6 s late.

All tests with wheels: 13 passed, 1 skipped (Windows). Among them the published 0.26.3 takes this version, goes back and forward again.

## Check 7: what the writes cost

All writes of one install together, over 20 runs: median 3.9 ms, most 6.3 ms, the slowest single one 1.3 ms. Allowed are 50 ms.

## The tests that were there

`test_versions.py` 567 passed, 20 skipped (Windows); `test_upgrade.py` 157 passed, 1 skipped; `test_updates.py` and `test_code_rules.py` 158 passed. `ruff check erudition tests`, `mypy erudition` and `mypy --platform linux erudition` are clean.

What changed in `test_versions.py`: the lists of steps have `ended`; six places that list the files in the folder have `steps.json`; and the test of a killed step back takes `ended`, like `told`, for a run that is over.
