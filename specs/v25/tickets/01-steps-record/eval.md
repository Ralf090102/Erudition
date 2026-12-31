# 01 steps-record: eval

## Checks

1. **Claude-runs.** An install, a going back, an install of a version that is there already, and one whose folder is damaged: the record after each step of the run is compared with the table in `prd.md`, written out by hand in the test.
2. **Claude-runs.** A run that is killed after each step, as `tests/test_versions.py` does it already: the record that is left names exactly the steps that were done, and the next run begins its own and leaves no temporary file.
3. **Claude-runs.** Every way in which the record can't be written (the edge cases of `prd.md`): the install ends with the same exit code, the same lines and the same files as without it. Shown red once with a write that raises.
4. **Claude-runs, on Windows in CI.** The file held open by another process for the whole run: each write is tried once, which is counted, and the install goes on.
5. **Claude-runs.** From the run's first write on, `state.json`'s `at` is in the record's `states`: looked at before and after each write of either file. A run with nothing to do, a `--check`, a refusal and a run that another one overtook leave the record as it was, byte for byte.
6. **Claude-runs.** A real install from a built wheel (`pytest -m wheels`) leaves a record with all seven steps, and their seconds add up to the time from the command's start to its last line, taken by the test's own clock, within half a second.
7. **Claude-runs, measured on the Mac.** All writes of one run together take under 50 ms, over 20 runs.

## Done when

All seven are written down with their output. The tests that hold the installer's steps to a list have the new step `ended`, and `checked` for a version that is there, and no other change.
