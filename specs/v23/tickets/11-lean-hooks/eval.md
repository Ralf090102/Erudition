# 11 lean-hooks: eval

## Checks

1. **Claude-runs.** `scripts/hook_speed.py --run` on a version built from the branch and on the one before, in turns, three times, on the Mac with a load under 3: `git-guard` at most 65 ms, `prompt` at most 150 ms, each also as a number of bare starts. The same on the PC against its own targets.
2. **Claude-runs.** Every guard test passes unchanged, but for a changed place of an import. `scripts/attack.py` finds what it found before and no more.
3. **Claude-runs.** v22/02's damages (`specs/v22/evidence/hook-shells.md`) run again on the Mac, on Linux and on Windows: the same ends.
4. **Claude-runs.** For each module that is now loaded late: a file that is missing, that is cut off in the middle and that raises when it is loaded. A work account's command that needs it is refused with the sentence that repairs it, and one that doesn't need it is judged as ever.
5. **Claude-runs.** The two lists of rule 5: a stand-in import added to `hook_guard.py` and one added to `hook_inputs.py` each fail the test.
6. **Claude-runs.** A speed test (marker `speed`): `git-guard` in at most so many bare starts of Python as check 1 found, plus a quarter.
7. **Claude-runs.** Python 3.11 on Linux and Windows: before and after, in turns; after isn't slower.
8. **Claude-runs.** The same prompts with and without a matching hint, for both accounts, give the same lines as before: recorded on the old code, compared on the new.

## Edge cases

The first run after an install, when Python has yet to write its compiled files; a version folder that can't be written to; `PowerShell` and the MCP merge tools; an `ERU_AUTOMATION` run; `thread-filter`, which hides the answer when something doesn't load.

## Done when

1 to 8, or the user's word on what was reached.
