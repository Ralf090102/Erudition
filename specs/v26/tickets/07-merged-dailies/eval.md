# 07 merged-dailies: eval

## Checks

1. **Claude-runs.** Each row of the table with real repos, merged in both orders, with and without a section behind the drafts, with CRLF on one side. The six cases of `evidence/trial.md` are among them, and all six are red before.
2. **Claude-runs: by chance.** 2,000 pairs of machines that each decide, log, edit and digest at random on one Daily from a common base, then merge, with a model of ten lines that only keeps sets: the note holds what the model holds, whichever side merges. Seeded; a failing pair is printed as the two lists of what each did.
3. **Claude-runs: two machines.** Two clones and a remote, both syncing by themselves for 50 rounds while each decides at random, both repairing at the same time in some rounds: in the end both have the same files, no conflict came up, and each draft is where the last round's model has it.
4. **Claude-runs.** A merge made by plain `git pull`, without Erudition, is put right by the next Stop, and by the next start.
5. **Claude-runs.** A line that somebody decided between the merge and the look stays as they left it.
6. **Claude-runs.** Every moment in the four ways (`tests/operations/merges.py`), on all three systems.
7. **Claude-runs, measured.** A Stop with no new merge takes at most 5 ms more on the Mac; one with 200 merges over 60 Dailies ends within 10 seconds, and the next one is at 5 ms again.
8. **Claude-runs.** An account's Stop repairs too, and no line of its output or its log names a draft of another account.

## Done when

All eight are written down in `evidence/merged-dailies.md`. The backlog's entry about merged Dailies is taken out by the coordinator, with what is left of it.
