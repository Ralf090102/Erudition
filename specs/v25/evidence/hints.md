# The hints on real prompts (v25/10)

Measured 2026-12-31, 12:21 (UTC+8), on the Mac, read-only, over the work account's own sessions. Numbers only: projects are letters, and the words of B and C aren't written here, since they would give the project away.

**How it was counted.** A script asked `inputsread.Comparison`, the code behind the part "Inputs" of a project's page, with this account's rights. Its process refused every write, so the vault and the sessions stayed as they were. New words were tried as whole lines, read by `inputs` and counted as the page counts them, and only counts were printed. The session that measured is left out.

"Matched" is the sessions that called for an input, "read" those of them that read at least one of its files. A read by a subagent alone counts, and stands in brackets.

## Check 1: the table before

**Project A**, 349 sessions in 30 days. The page itself counts the newest 200 at most (`MOST`), and here they reach back one week, not 30 days, so both stand side by side. The rows are in the order of the inputs in the note, which is that of the table in `specs/v20/evidence/smoke.md`.

| Input | Matched, 30 days | Read | Matched, newest 200 | Read | Verdict |
|---|---|---|---|---|---|
| A1, `always` | 349 (100%) | 16 (5%) | 200 (100%) | 7 (4%) | **changes**: read in under a fifth |
| A2, `when` | 228 (65%) | 181 (79%) | 130 (65%) | 87 (67%) | stays |
| A3, `when` | 101 (29%) | 58 (57%), 1 by a subagent alone | 61 (30%) | 33 (54%) | stays |
| A4, `when` | 109 (31%) | 9 (8%) | 53 (26%) | 3 (6%) | stays |
| A5, `when` | 142 (41%) | 79 (56%) | 101 (50%) | 54 (53%) | stays |
| A6, `when` | 68 (19%) | 44 (65%), 1 by a subagent alone | 27 (14%) | 22 (81%) | stays |
| A7, `when` | 12 (3%) | 7 (58%) | 3 (2%) | 2 (67%) | stays |

- A2 and A5 match in more than half of the sessions or close to it, and are read by more than a fifth of those, so the rule keeps them.
- A4 stays by this ticket's rule, which asks only about words that fire too often or never. The look on 2027-01-06 has a stricter one (read by under 20% of the matching sessions), and A4 fails it today.
- Read often and not declared: at most 16 of 349 sessions for one file (5%), so A needs no further input.

**The other projects:**

| Project | Sessions | Inputs | The file read most | Verdict |
|---|---|---|---|---|
| B | 29 | none | 11 sessions (38%) | gets inputs |
| C | 22 | none | 7 sessions (32%) | gets inputs |
| D | 1 | 3, matched in 0 | – | too few sessions to judge, unchanged |
| E | 0 | 3, matched in 0 | – | its note names no repo, so no session can ever be its own; unchanged |
| F, G, H, I | 0 | none | – | under 10 sessions, unchanged |

## Check 2: the new words

Each new line was tried on the same sessions. The limit is one session at least and half of them at most.

| Input | Matched | Read, of those | Before |
|---|---|---|---|
| A1, now `when` with 7 words | 69 of 349 (20%); of the newest 200: 40 (20%) | 11 (16%); 6 (15%) | `always`: 349, read by 16 |
| B1, 3 words | 13 of 29 (45%) | 9 | not declared; 11 read the file |
| B2, 4 words | 8 of 29 (28%) | 6, 2 by a subagent alone | not declared |
| B3, 4 words | 8 of 29 (28%) | 5 | not declared |
| B4, 7 words | 8 of 29 (28%) | 2 | not declared; 6 read the file |
| C1, 5 words | 3 of 22 (14%) | 3 | not declared; 7 read the plan |
| C2, 2 words | 9 of 22 (41%) | 4 | not declared; 4 read the file |
| C3, 5 words | 6 of 22 (27%) | 2 | not declared; 3 read the file |

- All eight lie within the limit.
- A1's words call in 11 of the 16 sessions that read the file. One more word would have called in 15 of them, but matched 50% of the 30 days and 53% of the newest 200, so it was left out.
- A1 moves to the end of its block. At most three hints are given at one prompt, in the note's order: 43 sessions hold words of more than three inputs today, 56 with the new line. At the end, only the new line waits for a later message, and the hints of A2 to A7 come as they did.
- In C the usual words for planning match 68% to 95% of the sessions, one of them 21 of 22. That is why C1 is narrow, and calls in only 3 of the 7 sessions that read the plan.
- 22 and 29 sessions are few: one session is 3 to 5% there.

## What stays comparable for 2027-01-06

- **Changed:** A1 alone, the first row of v20's table. Its numbers before and after can't be compared. It changes on the day on which the note is edited, which check 3 names.
- **Unchanged:** A2 to A7, six of A's seven inputs, and all inputs of D and E.
- Compare shares, over the same number of sessions: the page's 200 are one week of A now, and were 30 days when the baseline counted 111 sessions.

## Sessions of deleted worktrees

The backlog's doubt, counted once by hand for project A: the raw session files of the last 30 days, read by a script that uses nothing of Erudition, against what the code counts without its limit of 200.

| Where the session began | By hand | Counted by the code | With files of the repo |
|---|---|---|---|
| A worktree that is deleted | 203 | 203 | 203 |
| A worktree that is there | 54 | 54 | 54 |
| The main checkout | 96 | 93 | 93 |

**None is missing for its deleted worktree.** The three of the main checkout give the page no session to list, which is how it takes a file without a person's prompt and the program's own runs. Which of the two each is wasn't looked into. What `specs/v21/evidence/subagents.md` says (158 of 227 not counted) no longer holds.

The by-hand count includes the session that measured, as does the code's in this table (350).

## Check 3: a real session gets the hint

Run on 2026-12-31, right after the edits, so that is the day on which A1 changed. Two sessions (`claude -p`, the smallest model) began in a worktree of project A's repo with the same prompt but for one word, and were asked to copy each line that declares something:

| The prompt holds | Answer |
|---|---|
| one of A1's new words | the line of A1, word for word, and no other |
| a word that no input has | `NONE` |

Both are among the sessions of the next 30 days.

## Check 4: lint

`erudition lint` for this account, after the edits: no finding about a block (L16) in A, B or C. One finding is new, B's size, as foreseen below. It is taken: any input at all crosses that line, and the note is under it again once its done items of this month are moved out.

Before the edits they were made in memory and judged by lint's own functions:

| Note | L16, the block | L3, the size |
|---|---|---|
| A | none | past the caution size before and after |
| B | none | **new**: 8,127 to 8,704 bytes, and the caution is at 8,192 |
| C | none | past the caution size before and after |

B's warning is new. 65 bytes were left, and any input takes more.

## Check 5: no names

Read once for that alone on 2026-12-31: no name of a project, a file of theirs or a person, no prompt, and none of B's and C's words.

## Check 6: the other account's notes

At the user's word a session of that account counted there on the same day, by the same rule: six project notes that this account can't read, none with 10 counted sessions, so none was changed and none has inputs. It also held A's inputs against its own 49 sessions of project A, and no verdict above is contradicted:

| Input | Matched | Read, of those |
|---|---|---|
| A1, the new words | 12 (24%) | 2 (17%) |
| A2 | 20 (41%) | 8 (40%) |
| A3 | 13 (27%) | 6 (46%) |
| A4 | 11 (22%) | 2 (18%) |
| A5 | 17 (35%) | 4 (24%) |
| A6 | 4 (8%) | 0 |
| A7 | 5 (10%) | 0 |

A1's file was read in 3 of the 49 (6%), as seldom as here, which speaks for taking it off `always`.
