# 01 brief: eval

## Checks

1. **Claude-runs.** Both sections moved, one moved, none moved, moved with bullets left: the brief compared with the text written out by hand in the test. The case "both moved" is red before the change.
2. **Claude-runs.** Thirty gotchas: the newest stands first, and the last line's number and the shown ones add up to thirty. `test_gotchas_are_capped_with_a_pointer_to_the_note` holds the opposite order today and is changed on purpose.
3. **Claude-runs.** A project whose gotchas lie in a note of another zone: the brief holds no word of that note, not its name and not that something is missing. The sweep in `tests/test_canary_v6.py` has a made-up word in such a note. Shown red once with the question to `AccountView` taken out.
4. **Claude-runs.** Every edge case of `prd.md`, each with its expected brief.
5. **Claude-runs.** The start of an account's session with 400 long gotchas in a note of their own takes at most 10 ms more than with none (`scripts/hook_speed.py`, side by side, on the Mac).
6. **Claude-runs, on the real vault.** `erudition hook session-start --scope tuncarp` from the worktree, in the folder of this repo and of one other project whose sections were moved: the brief has gotchas and decisions. Written down as numbers of lines, without their text.

## Done when

All six are written down with their output in `evidence/brief.md`.
