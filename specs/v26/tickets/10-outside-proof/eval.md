# 10 outside-proof: eval

## Checks

1. **Claude-runs.** 1,000 kills against 0.30.1 on the Mac: what it found, each with its seed, and each judged: a fault of Erudition's (with the ticket that has it) or of the script's.
2. **Claude-runs: its eyes.** Given a result that is wrong on purpose, one for each point of 6 in `prd.md` (a line missing, one twice, half a line, a discarded draft waiting, a note changed, a lock left, a temp file committed), it names that point. Without any it says that all is well. This is `tests/test_random_kills.py`, without starting Erudition.
3. **Claude-runs.** The same seed plays the same calls in the same order.
4. **Claude-runs.** At least a third of the kills meet a program that still had something to write: each kind of call first runs 20 times to its end, which gives the time from the call to its last change of a file, and a kill counts when it came before half of those. The script prints the share for each kind.
5. **Claude-runs.** After a kill of everything no process with the script's word in its environment runs any more, also when the kill met a digest and the program behind a start. Nothing outside its folder is touched: the real home's config folders, `~/.config/erudition`, `~/.local` and the list of running programs before and after.
6. **Claude-runs.** A search of the script for `import erudition` and for a path into `erudition/` finds nothing. It runs with `python -I` from another folder.
7. **Claude-runs, at each release from 0.31.0 on.** 1,000 kills against the built wheel with no fault in what the release's tickets cover.

## Done when

1 to 6 are written down in `evidence/outside-proof.md`, and 7 has a line for each release.
