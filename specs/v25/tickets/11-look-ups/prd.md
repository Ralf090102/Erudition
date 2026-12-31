# 11 look-ups

Two open questions of the project's note get an answer. Neither builds a feature.

## Behaviour

1. **Has Claude Code a memory of its own that moves between machines and accounts?** Looked up last on 2026-12-07. Read are Anthropic's own documentation and Claude Code's list of changes since then, and nothing that isn't theirs counts as a yes. `specs/v25/evidence/platform-memory.md` says with links: what there is, what it keeps and where, whether it leaves the machine, whether other programs can read it, and what of Erudition it would replace.
   - Nothing new: the day of the look is set in the project's note, and the next one is due in three months.
   - Something that replaces a part of Erudition: the user hears of it with a recommendation, and nothing is changed before they answer.
2. **Is one slow merge test still too slow?** `test_a_really_ended_merge_of_many_notes_loses_none` writes 1,200 notes twice. v24 changed when it runs. Its time is taken from the last ten runs of `Tests` for each system, and three times on the quiet Mac.
   - Under 60 s everywhere and in no run the slowest of its part: the objective is dropped with these numbers.
   - Else fewer notes, as few as still bring the merge into its half: on Linux and macOS at least one merge is cut off in 20 of 20 runs, and with the undoing of a cut-off merge taken out the test fails. On Windows, where a merge may end before it is reached (the test's own words), the number is written down and isn't lower than today's. The runs are one job of CI on a branch. No limit of time is raised.

## Non-goals

Taking a feature of the platform into Erudition; making other tests faster.

## Files

**May touch:** `specs/`, `tests/test_sync_cut_off.py` (this one test), the project's note.
**Must not touch:** `erudition/`.

## Depends on

Nothing. The pull request is 12's.
