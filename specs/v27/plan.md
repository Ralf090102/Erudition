---
version: v27
status: planning
build: orchestrated
---

# v27: the right passage, work that was checked, no leftovers

## Goal

A session finds the right passage without opening whole notes, can't call work finished while its checks fail, and what is left over gets cleaned up daily.

**Proof from outside**, by agents that haven't seen the code ([13](tickets/13-outside-proof/prd.md)): they write the questions that search is judged by, they try to finish with a check that fails, and they let the cleaner loose on a messy repo with unpushed work planted in it, of which nothing may be lost.

## Where it comes from

The owner, 2027-01-01, after a council that had advised against a second version beside v26: front and deep layers, search by meaning, checks that hold an agent to finishing, and a daily system that can run several jobs, a cleaner first; the backlog if there is time. It is for the owner's own daily use and is built beside v26.

## What is known

Counted on 2027-01-01 and 02, in the work account's sessions on the Mac ([measured](evidence/before.md)):

- **Searches fail on their own syntax.** Of 256 real searches 30 found nothing, and 14 of those held a character that FTS5 can't read outside quotes. `launch OR 1.0 OR init` becomes the phrase "launch or 1 0 or init" without a word about it, and finds nothing. Another 55 gave more than 8,000 characters, since an answer has no limit.
- **Trimming command output doesn't pay.** In sessions of 100 turns and more, holding back every shell result past 8,000 characters would save at most 10.2% of what is read over all turns; about as many more turns use that up, and the trial of 2026-12-31 saw 29% more.
- **An outline for a long note does:** 31% less text read for broad questions, the same facts named (the same day's second trial).
- **Leftovers:** this repo has 40 worktrees beside its own folder and 636 local branches. 26 of the 40 are merged, clean and pushed. A branch that was squashed into `main` isn't merged in git's eyes; 40 of 127 such branches have exactly the files of some commit of `main`. Some worktrees hold files that git ignores and that exist nowhere else, a run file of an open build among them.
- **The ticket gate was open all along** in this repo, since v22 and v23 still say `building`, and it is off for work accounts.

## In scope

| Ticket | What |
|---|---|
| 01 audit-skill | The shared skill `codebase-audit`, tried on a smaller project |
| 02 verify | `erudition verify`: the repo's own check, and a receipt for exactly these files |
| 03 jobs | The daily system with its first job, the cleaner, by the command line |
| 04 passages | A note cut into passages, and its outline |
| 05 questions | 60 questions with known answers, and a script that scores a search by them |
| 06 meaning-trial | Does search by meaning find more? |
| 07 search | The best passages in place of whole lists of lines; long notes open as an outline |
| 08 stop-check | A session that changed code isn't over until its check passed |
| 09 outline-hook | The same outline when Claude Code's own Read opens a long note or spec |
| 10 jobs-page | The jobs on Home and in Settings, and what starts them each day |
| 11 meaning | Search by meaning, if 06 says so and the owner says yes |
| 12 inputs-and-agents | If there is time: inputs in area notes, and `bootstrap` links the skills' agent folders |
| 13 outside-proof | The three tests by agents that haven't seen the code |
| 14 smoke-run | The installed version on both machines |

## Order

v26 is built at the same time and owns its files until its wave is on `main`. So a wave here waits for the wave there that is named, and begins with a merge of `main`.

| Wave | Tickets | Waits for | Release |
|---|---|---|---|
| 1 | 01, 02, 03, 04, 05 side by side | nothing | the next free number with 02 and 03 |
| 2 | 06 | 04, 05 | – |
| 3 | 07 and 08 side by side | v26's 06 and 07 (0.32.0) on `main` | the next free number with both |
| 4 | 09 and 10 side by side | v26's 08 and 09 (0.33.0) on `main` | the next free number with both |
| 5 | 11, if it is built; then 12, if there is time | 06; the owner | the next free number |
| 6 | 13 | all that is built | – |
| 7 | 14 | the last release | none, or one with what it finds |

**Before wave 1** the coordinator commits to `v27/plan`: the entries `verify` and `jobs` in `erudition/cli.py`, with `erudition/verify.py` and `erudition/jobs/__init__.py` as stand-ins whose `run(args: list[str]) -> int` says "not built yet" and gives 2, and `jobs` among the commands that only the personal account runs. So 02 and 03 share no file.

`README.md`, `specs/board.md`, `specs/backlog.md`, `erudition/cli.py` and `__version__` belong to the coordinator alone. On the board it writes only v27's part.

**Releases.** Each takes the next free number when it is ready; if v26 and v27 are ready at the same time, v26 goes first. What each one needs stands in the root's `CLAUDE.md`, "Releasing", and in `specs/v26/plan.md`, "What each release needs", 1, 2, 4, 5, 7 and 8. Once v26's tool for interruptions is on `main` (its 03), whatever writes here joins it before its release.

**Where it runs.** The Mac has 16 GB and v26 uses it too. Whole suites, `stalls` and builders of 03, 06 and 08 run on the PC, one heavy run at a time on each machine.

## Decisions

The owner settled D1 to D19 on 2027-01-02 in two rounds ("accept all", both times). D20 to D32 are mine, from what the code showed.

| # | Decision | Why | Beat |
|---|---|---|---|
| D1 | The goal as it stands above | one sentence that a test can contradict | – |
| D2 | The layers cover notes and specs | measured above | code files and command output too |
| D3 | The broken queries are cured first; search by meaning is built only if it clearly finds more in a test. It would be optional and local, and no note leaves the machine | 14 of 30 empty searches were broken, none is known that failed for lack of meaning | building it at once |
| D4 | Each repo names its own check. A session that changed code and hasn't passed it is sent back, twice at most, then the person gets a warning. Erudition first; client repos stay out | "finished work broken or not as asked" came up on 4 of 15 days | a check that the hook runs itself |
| D5 | `codebase-audit` is part of it | approved on 2026-12-29; touches nothing of v26 | – |
| D6 | The first session or page of the day starts the jobs | the same on each system, nothing to install | the system's own scheduler |
| D7 | The cleaner takes what is left on the machine; the vault is a second job, later | 22 GB of worktrees, a disk that is 85% full | the vault first |
| D8 | From the backlog only 12, if there is time | fits these features | the rare faults |
| D9 | The three tests from outside | whoever builds it can't grade it | our own tests alone |
| D10 | Begin with what v26 doesn't touch; the PC takes heavy runs | v26 is being built | waiting for all of v26 |
| D11 | Offered for removal: merged, nothing uncommitted or unpushed, no open thread in it, untouched for three days. The rest is listed with the reason and no button | nothing that exists only here may go | asking for each |
| D12 | The owner's own repos, and work repos that the owner adds, one of them at once. Local worktrees and branches, nothing on GitHub | most of the 22 GB lie in one work repo | all repos |
| D13 | Results and buttons are the personal account's. A work session may start the look and is told nothing | the list names every repo of the machine | each account its own |
| D14 | A note or spec over 6,000 characters opens as an outline; a section or the whole comes when asked for. A project's main note always opens whole | the trial's number | – |
| D15 | A search gives the eight best passages with their headings, 6,000 characters at most, and how many more there are. A query that can't be read as typed is searched by its words, and the answer says so | – | an error; silence, as today |
| D16 | Meaning has to put the right passage into the first five for at least four more of 40 questions, each search under a second. The questions stay out of the repo, which is public, and cover what the work account may read | – | a feeling |
| D17 | `erudition verify` runs the check and leaves a receipt for exactly these files; the hook only compares it. A session that waits for background work isn't held | a Stop stays quick and starts no command of a repo | reading the transcript for the command |
| D18 | The audit is tried on a smaller public project of the owner's and only reports. The report goes into that project's folder in the vault | the repo is public | an issue for each finding |
| D19 | Claude merges, releases and pins each part after the sign-off. Installing stays the owner's | as in v26 | – |
| D20 | The check is named in the repo, in `erudition-check.toml` at its top, as a list of words and never as a line for a shell | who can write there can run code there already; a project's note can be written by others | a key in the project's note |
| D21 | The receipt and its log lie in the checkout's own git folder | each worktree has its own, nothing is committed, and it goes with the worktree | the vault's `.erudition/` |
| D22 | Files count by what is in them, committed or not. Texts (`*.md`) don't count unless the repo says so | a commit changes nothing that was checked | the commit's number |
| D23 | Merged means: in the default branch's history, or with exactly the files of one of its commits since the branch left it | finds the squashed ones without the network, and by its own terms loses nothing | asking GitHub; `git merge-tree`, which found 3 where this finds 40 |
| D24 | A worktree with ignored files that no build made is kept | the run file of an open build is such a file | trusting `git status` |
| D25 | Whatever the cleaner removes stays reachable for 30 days under `refs/erudition/removed/`, and `erudition jobs undo` brings it back | git's own clean-up could take it after two weeks | a log of numbers alone |
| D26 | Passages get tables of their own in the search index; the old table stays as it is | two versions run beside each other on one index | changing the table |
| D27 | 40 questions judge, 20 others tune | a search tuned on its judge proves nothing | 40 for both |
| D28 | `read_note` and the hook on Read give the same outline, from `passages.py` | work accounts read the vault by the tool, the personal one by Read | two outlines |
| D29 | Jobs can't start an agent in v27 | an orchestrator was turned down on 2026-12-06 until there is a threat model | – |
| D30 | 11 is a draft until 06 has its numbers | the model and the way it is installed follow from them | a ticket full of guesses |
| D31 | The digest, doctor's daily run and the look for new versions stay where they are | they work, and moving them gains nobody anything now | one system for all at once |
| D32 | The questions are put to this repo's and another public repo's own texts, about 730 of them. Ten more are put to the real vault once the search is installed (14) | this account may read the vault only through its tools, and a version under test must not write its index there | the real notes, as D16 had it |

## Coverage

| | 02, 08 checks | 03, 10 jobs and cleaner | 04, 07 search | 07, 09 outline | 11 meaning | 01 audit |
|---|---|---|---|---|---|---|
| What one sees and does | sent back, or one line | a line on Home, a tab, a command | eight passages | headings with line numbers | the same, better ranked | a report |
| Non-goals | own section | own section | own section | own section | draft | own section |
| Data and state | the receipt; what a session changed | `.erudition/jobs/<host>/`, 30 days of refs | two tables in `search.db` | which outlines were given | draft | the report |
| Empty | no check named | "Nothing to clean." | "No matches", and how it searched | a short note opens whole | n/a | "No findings", and what was read |
| Loading | the check's own output | "Looking…" | n/a | n/a | draft | n/a |
| Error | twice, then a warning | again after an hour | the sentence about the query | the note opens whole | falls back to words | what couldn't be read |
| Overflow | 60 lines, and a log | 200 items | 6,000 characters | a third of the note, 4,000 characters | 10,000 passages | 30 findings |
| Edge cases | own section | own section | own section | own section | draft | own section |
| Checks, files | `eval.md`, `prd.md` | same | same | same | draft | same |
| Depends on | –; v26's 07 | –; v26's 09 | –; v26's 06 | 04; v26's 08 | 06 | – |

05, 06, 13 and 14 show a user nothing.

## Non-goals

Outlines of code files or command output; jobs that start agents; a cleaner for the vault; anything on GitHub that the cleaner would touch; checks in client repos; a cloud model for search; a fix made by the audit; closing v22 and v23, which are their own threads' work.

## Amendments

None yet.
