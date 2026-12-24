# What subagents read, and what it costs to know (v21/14)

Measured 2026-12-24 on the Mac, read-only, over the work account's own transcripts of this repo. Numbers only. The vault was a stub in a temp folder whose project note declares the same inputs as the real one; its notes are empty, so only names were compared.

## The baseline with the new column

For the look on 2027-01-06. The first two numbers are the ones of `specs/v20/evidence/smoke.md`; the rest is today's, over 68 sessions of the last 30 days, 26 of them with 231 subagents.

| Declared | Baseline 2026-12-23 | Read in, today | By a subagent alone | Matching sessions, today |
|---|---|---|---|---|
| always: the gotchas note | 9 of 111 | 6 | 0 | 68 |
| planning: the plan | 52 of 60 | 16 | 0 | 21 |
| planning: the board | 23 of 60 | 13 | 0 | 21 |
| planning: the backlog | 22 of 60 | 14 | 0 | 21 |
| release: `README.md` (both headings) | 11 of 21 | 4 | 1 | 9 |
| decision: the decisions note | 6 of 34 | 4 | 0 | 17 |
| accounts: `README.md#Access` | 4 of 9 | 6 | 0 | 9 |
| design: `DESIGN.md` | 11 of 20 | 2 | 0 | 5 |
| design: `DIRECTION.md` | 9 of 20 | 1 | 0 | 5 |
| architecture: the review note | 2 of 9 | 1 | 0 | 1 |
| architecture: `WHY.md` | 5 of 9 | 1 | 0 | 1 |

- "Read in" is what the code before this ticket gives for the same sessions, on every line.
- A second count over the raw files, without Erudition's reader, finds the same for the repo's files: of all of them only `README.md` (one session) and `WHY.md` (two, both in sessions that didn't match its input) were opened by a subagent and not by its session, each by a command.
- So a line that few sessions read is not one that their subagents read for them. Subagents don't explain the 9 of 111.

## Today's numbers can't be compared with the baseline

The baseline counted 111 sessions, today's run 68. A session is placed in the repo by the folder it ran in, and most ran in a worktree that is deleted by now: of the 227 sessions whose folder names this repo, 158 ran in one that is gone, and they aren't counted. A worktree deleted while this was measured took the decision line from 21 matching sessions to 17. That was so in v20 too. The look on 2027-01-06 compares shares, not counts, and has to say how many sessions are left; keeping a session's place once it is known is in the ticket's report for the backlog.

## Time

| | Before this ticket | With it | Target |
|---|---|---|---|
| Inputs, first answer | 14.9 s | 18.6 s | under 90 s |
| Inputs, asked again | 49 to 66 ms | 20 to 34 ms, 64 to 106 ms in later runs | under 200 ms |

"How it got here" of the sessions with the most subagents, whole answer:

| Subagents | Their files | First | Again |
|---|---|---|---|
| 68 | 83 MB | 2.6 s | 36 to 77 ms |
| 49 | 75 MB | 1.4 s | 25 ms |
| 31 | 30 MB | 0.6 s | 8 ms |
| 25 | 15 MB | 0.3 s | 16 ms |

The target is 2 s for 40 subagents. No question that the page asks every second looks at a subagent's folder or file (`tests/test_changes.py`).

## The files as Claude Code writes them

435 files in 81 sessions, all of this account: 416 have a meta file that names the call, 398 of those a call in the session's own transcript and 18 one in another subagent's; 19 name none. 45 ran in a worktree of their own, 7 were compacted. None is a fork.
