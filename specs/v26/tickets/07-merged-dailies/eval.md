# 07 merged-dailies: eval

## Checks

1. **Claude-runs.** Each example of the table with real repos, merged in both orders, with and without a section behind the drafts, with CRLF on one side. The six cases of `evidence/trial.md` are among them, and all six are red before. So is a merge that leaves two headings `## Log (pending)`: `python3 -I scripts/random_kills.py --program <0.30.1> --seed 33 --kills 1 --first 5 --same-day` tells six approved drafts as waiting again, and nothing of them with this ticket's wheel.
2. **Claude-runs: by chance.** 2,000 histories of two machines that decide, log by hand, edit, delete and digest at random on one Daily with ten lines, with real git, some merged by a plain `git pull`, some acted upon before anything was put right. The expectation is worked out from the list of decisions alone, as in `merges_model.py`, with every line's text and how often it stands there. Two lines by hand with the same words are among them. Seeded; a failing history is printed step by step.
3. **Claude-runs: the eyes of 2.** The plan's first rule (`table` in the model) put in place of the code's is found wrong by 2.
4. **Claude-runs: two machines.** Two clones and a remote, both syncing by themselves for 50 rounds while each decides at random, both repairing at the same time in some rounds, one of them with 0.31.0 for the first 20: in the end both have the same files, no conflict came up, and each line is where 2's expectation has it.
5. **Claude-runs.** A draft approved unchanged on one machine after its repair is still in the Log when the other machine has looked at the same merge.
6. **Claude-runs.** A merge made by plain `git pull`, without Erudition, is put right by the next Stop, and by the next start.
7. **Claude-runs.** Killed between the note and the repair's commit, then a draft approved by the tool, then a sync: the approval stands. Every other moment in the four ways (`tests/operations/merges.py`), on all three systems.
8. **Claude-runs, measured.** A Stop with no new merge takes at most 5 ms more on the Mac; one with 200 merges over 60 Dailies of 100 commits each ends within 10 seconds, and the next one is at 5 ms again.
9. **Claude-runs.** An account's Stop repairs too, and no line of its output or its log names a draft of another account.
10. **Claude-runs, measured.** What the moments of this ticket cost a pull request, added to `evidence/moments-cost.md`.

## Done when

All ten are written down in `evidence/merged-dailies.md`. The backlog's entry about merged Dailies is taken out by the coordinator, with what is left of it.
