# 15 memory-hygiene: eval

## Checks

1. **Claude-runs.** Ten built memories: the pairs by hand at 58% and 62%, same title with other text, two short ones, three that hang together, a mirrored copy.
2. **Claude-runs.** Use: opened by each way at 59 and 61 days; a copy opened; only listed in the index; sessions that reach back 34 days; a memory of 10 days.
   - Shell commands, by the tables in `tests/test_memoryuse.py`: what agents ordinarily write in Bash and PowerShell counts, and what the prd names under "What isn't seen" may be missed. A long or hostile command is read within a second.
3. **Claude-runs.** `acme` beside a personal memory that repeats one of its own: no group, no count; the canary sweep covers the route.
4. **Claude-runs.** Keep: 180 days, a changed text, two tabs at once, a broken file. A file held by another program: Edit and Delete say busy, and a kept group stays kept.
5. **Claude-runs, on this machine's real memories as the work account:** the numbers of groups and unopened ones, and each group looked at: at least 8 of 10 (or all, when fewer) are repeats a person would merge; else the 60% is tuned on them and the change logged.
6. **Claude-runs.** Page checks: closed, open, reading, nothing, failure, delete and undo from inside, Keep and back; shots looked at.

## Done when

1 to 6 pass, 1 to 4 shown failing first.

**The bar of a review** (the user's, 2026-12-24, `plan.md`): it fails for an account that sees or does something it shouldn't, lost data, something said that isn't true in an everyday case, an everyday case that goes wrong, or anything worse than 0.20.0. A command in a rarer form that is still missed goes to the backlog, and into the prd's list when someone should know of it.
