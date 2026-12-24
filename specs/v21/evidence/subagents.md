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
| Inputs, first answer | 6.5 s | 11.1 s | under 90 s |
| Inputs, asked again | 9 to 12 ms | 19 to 28 ms | under 200 ms |

These are the reviewer's, on a quiet machine. Four more pairs of runs in turn, with other work on the Mac (load 14 to 15), 40 questions each:

| | Before | With it |
|---|---|---|
| First answer | 6.8 to 15.7 s | 20.4 to 29.1 s |
| Asked again, the middle one | 38 to 70 ms | 57 to 116 ms |
| Asked again, the slowest of 40 | 71 to 116 ms | 86 to 254 ms |

So the first answer takes about 1.7 times as long, and more on a busy machine: it reads the subagents' files too. Asked again takes one and a half times to twice as long: each session's folder of subagents is looked at. An earlier version of this page said it got faster; that was noise. On the busy machine two of the four runs had a question over 200 ms.

"How it got here" of the sessions with the most subagents, whole answer:

| Subagents | Their files | First | Again |
|---|---|---|---|
| 68 | 83 MB | 2.6 to 2.9 s | 36 to 77 ms |
| 49 | 75 MB | 1.4 s | 25 ms |
| 31 | 30 MB | 0.6 s | 8 to 12 ms |
| 25 | 15 MB | 0.3 to 0.4 s | 16 to 69 ms |

The target is 2 s for 40 subagents. No question that the page asks every second looks at a subagent's folder or file (`tests/test_changes.py`). While a subagent has no known end, its thread's document looks at the folder once in ten seconds, by the clock: 1 to 2 ms for the 68, up to 11 ms if all of them were open. Then the document is built anew: 28 to 186 ms on the three largest sessions with nothing kept from the build before. Once all stood still for half an hour it is one look in five minutes. A thread without an open call never looks.

## The files as Claude Code writes them

435 files in 38 sessions, all of this account: 416 have a meta file that names the call, 398 of those a call in the session's own transcript and 18 one in another subagent's; 19 name none. 45 ran in a worktree of their own, 7 were compacted. None is a fork.

- Of the 5,962 files that came into their windows, 984 were only loaded by Claude Code. 94 subagents had nothing else, 9 had no file at all.
- In the ten sessions with the most subagents, 221 of 290 are from before the last compaction, so they are counted and not listed.

## How a subagent ends

Of the 398 calls in the sessions' own transcripts, none stayed without a result.

- 292 were waited for: the result is the end. 106 went to the background, 8 of them though the call didn't ask for it. They get a result at once, with `toolUseResult.isAsync` and an `agentId`.
- The end of one in the background is a message of its own (90 of the 106 first ends, one of them of a stopped one) or an attachment between two answers (16), both with the origin `task-notification`. Its `<task-id>` is the `agentId` in every case. `<tool-use-id>` names the call, but after a message that resumed the subagent it names that message's call, and for one that was stopped it is missing. So Erudition goes by the `task-id`.
- 21 messages went to 12 subagents. 15 resumed one that had ended (`resumedAgentId`), 6 waited for one at work. Five were stopped; each was reported.
- From launch to report it took 5.2 minutes in the middle and 75.6 at most.
- The sessions were replayed line by line: all 395 calls with an `agentId` close when the raw records say so, and the 15 resumes open them again. The other 3 calls failed. No session ended without a report, and none had a compaction between launch and report, so those two are only known from made-up transcripts.
- The longest pause in a subagent's file while its call had no end: 16.7 minutes for the 106 in the background, 10.0 for those that were waited for. Longer ones, up to 290 minutes, lie between a subagent's end and the message that resumed it. Hence the half hour after which "still running" becomes "no end known".
- 7 of the 106 wrote on after their report, woken by a background task of their own, and reported again (13 seconds to 23 minutes).
