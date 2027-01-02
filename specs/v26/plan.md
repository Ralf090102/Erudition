---
version: v26
status: building
build: orchestrated
---

# v26: whatever interrupts it, nothing is lost (Erudition 0.30.1 to 0.33.0)

## Goal

Whatever interrupts Erudition while it writes, nothing is lost, doubled or wrongly reported, and the next run puts it right.

**Proof from outside:** on both machines a script that imports nothing of Erudition kills the installed version at random moments, 1,000 times or more, while it writes to a made-up vault as large as the owner's. It keeps its own list of everything that was answered with "done", reads the files itself, and finds each of these things exactly once.

## Where it comes from

The user, 2026-12-29: whatever writes is tested with an interruption halfway: the vault moved, the program killed, the file held by another one. On 2026-12-31 it was put right after v25 (v25's D20). On 2027-01-01: "lets do 1 and 3", 3 being this plan.

Two things came along, both agreed on the same day: a work account's brief has shown no gotchas since they were moved to notes of their own, and a merge of two machines' Daily notes brings decided drafts back.

## What is known

Tried on 2027-01-01 with 0.30.0 in made-up vaults ([trial](evidence/trial.md)):

- **A draft that was discarded comes back** when the program is killed between the note and the digest's own file, and the session goes on. That gap is 5 of the 15 moments of a discard. It also comes back when a person deletes the line by hand.
- **Each of six ordinary merges of two machines' Dailies goes wrong**, in one order of the merge or in both: an undecided draft lands in the Log, decided ones wait again, one that was edited stands there twice.
- **Moving the vault** at any of 56 moments never made it again at its old place, and every tool said that it wasn't finished. 0.26.1 did that.
- **A log line, a note and a Stop without git** survived a kill at every moment.

Read in the code and not yet played: some twenty more faults, listed with everything that writes in [writes.md](writes.md). Of the 52 operations listed there, 27 have no test of their own that kills them halfway.

## In scope

| Ticket | What |
|---|---|
| 01 brief | A work account's brief shows the newest gotchas and decisions, also when they lie in a note of their own |
| 02 saved-answers | An answer about threads that Claude Code saved before the filter ran doesn't stay there unfiltered |
| 03 moments | One tool that interrupts any operation at every moment, in four ways, and a check that fails when a new write isn't played |
| 04 notes | Notes, Log lines, memories, captures, objectives, pins and rendered views |
| 05 drafts | Drafts, decisions and the digest |
| 06 hooks-sync | What the hooks tell, git, and what a merge brought |
| 07 merged-dailies | Two machines' decisions about the same drafts both hold after a merge |
| 08 setup | `bootstrap`, access, and the switches for skills and servers |
| 09 page-installs | The page's own files, pairing, and installs |
| 10 outside-proof | The script that kills at random and keeps its own list |
| 11 smoke-run | The installed version on both machines and the real vault |

## Order

| Wave | Tickets | Release |
|---|---|---|
| 1 | 01, 02 and 03 side by side | 0.30.1 with 01 and 02. 03 changes no product code and goes to `main` by a pull request of its own |
| 2 | 04, 05 and 10 side by side | 0.31.0 with 04 and 05. 10 runs first against 0.30.1, which it has to find at fault |
| 3 | 06 | – |
| 4 | 07 | 0.32.0 with 06 and 07 |
| 5 | 08 and 09 side by side | 0.33.0 |
| 6 | 11 | none, or 0.33.1 with what it finds |

06 and 07 both work on the sync, so they come one after the other. If another thread takes one of these numbers, the later ones move up. `README.md`, `specs/board.md`, `specs/backlog.md` and `__version__` belong to the coordinator alone, who changes them once a wave is merged.

### How 04 to 09 work

Each of them has a list of operations and a list of faults read in the code.

1. The operations join the tool of 03, and every moment is played against today's code. The result goes into `evidence/<ticket>.md`: each fault with the moment, what happened and what should have.
2. A fault from the list that doesn't show up is struck out there, with what was played. A fault that nobody had listed is judged by D4.
3. What is above the bar is cured, and the play is the test that was red before.
4. What is below it goes to the backlog, with its moment (the ticket writes the lines into its evidence, the coordinator puts them into `specs/backlog.md`), and stays in the tool's list of known faults, so that it is noticed when it goes away.

### What each release needs

As in v25, in this order:

1. The ticket's Claude-runs checks, with their output in `specs/v26/evidence/`.
2. On the Mac: the tests of the changed modules, every moment of every operation, `pytest -m speed -n 0`, and three seeds of `stalls` for a new test that waits. Before 0.33.0 the whole suite and all of `scripts/install_proof.py`, since 09 changes how a version is installed.
3. On Windows: every moment of every operation, by the release's pull request.
4. All page checks with a look at the screenshots, and `scripts/walks/run.py --saved`. No view changes in v26, so no new walk.
5. **The budget:** the hooks' cost beside 0.30.0, always that one, so that four releases don't add up (`scripts/hook_speed.py --beside`, from 03): no hook takes more than 5 % or 10 ms longer, whichever is more.
6. From 0.31.0 on, 10's script on the Mac against the built wheel: 1,000 kills.
7. A fresh reviewer who gets the diff, the ticket and nothing of what was thought, with this Mac's limits in the brief.
8. The pull request's checks, the merge, the Release run, the pin, and the look at `Daily Mac` 80 minutes later.

## Decisions

The user settled D1 to D15 on 2027-01-01 in two rounds ("accept all", both times). D16 to D26 are mine, from what the trials, the code and the critic showed.

| # | Decision | Why | Beat |
|---|---|---|---|
| D1 | The goal as it stands above | one sentence that a play can contradict | "more tests for writes" |
| D2 | Four interruptions: the vault moved, the program killed, the file held by another program, the disk full. Power loss is left out | these happen here; power loss can't be played without a machine of its own | the three of the old objective; all five |
| D3 | Every moment of every operation, by one shared tool, and a check that fails when a new write isn't on the list | each probe so far was thrown away, and the next write came without one | a few chosen moments for each operation |
| D4 | **The bar:** cured is what loses, doubles or misreports something, shows it to the wrong account, or needs repair by hand. The rest goes to the backlog | else the version has no end | every difference |
| D5 | In: the brief (released first), the merged Dailies, and the backlog's faults of `bootstrap` and of held files | agreed earlier, or the same theme | – |
| D6 | Out: `bootstrap` linking agent folders, inputs in area notes, the front and deep layers (a version of their own), the MCP registry (waits for the launch) | other themes | one large version |
| D7 | The proof from outside is a script that knows nothing of Erudition, on both machines | the tool of 03 is written by whoever cures the faults | the tool's word alone |
| D8 | The brief shows the newest gotchas that fit, and a link with the number of the others. It follows "Spilled to" for gotchas and decisions, and only to notes that the account may read | the newest trap is the likeliest to be met again; the oldest are shown today | the first ones, as today; all of them |
| D9 | Merged Dailies are repaired at the next sync, for every merge since the last look, also one that Obsidian's git made | a merge driver has to be set up on each machine and for each program, and a plain `git pull` goes past it | a merge driver; a repair right after Erudition's own merge only |
| D10 | Both machines decided the same draft: any decision beats none, an edited text beats one approved as it was, approved beats discarded | what a person typed is the dearest, and a line too many is easier to see than one that is missing | the later decision wins |
| D11 | An interruption is told only when it couldn't be repaired or the user has to do something | a repaired one needs nobody | a line for each |
| D12 | Every moment on Linux for each pull request, for at most one minute more of its time. Every moment on Windows and on a Mac daily and before each release. 03 measures it first. If it doesn't fit, each pull request plays every moment of a kill and a third of the other three ways in turn, and all of them daily and before each release (the user's word at the sign-off, 2027-01-02) | a pull request takes minutes since v24 | every moment on all three each time |
| D13 | At least 1,000 random kills on each machine | with no fault in 1,000, a fault in more than 3 of 1,000 would have shown with 95 % | 100 |
| D14 | The releases in parts, as in the table | a finished part doesn't wait for the slowest one (v25's D18) | one release |
| D15 | Claude merges, releases and pins each part without asking again. Installing stays the user's | as in v23 to v25 | – |
| D16 | A draft that the digest wrote, and that is neither waiting nor in the Log of its Daily any more, was discarded. If the Daily itself isn't there, or git is at work, nothing is concluded | one rule read from the note covers the kill, a line deleted by hand and a decision made on the other machine | writing the digest's file before the note: a kill in between would lose a draft that was never written |
| D17 | A waiting line that isn't the one the digest wrote last was changed by a person, and stays as it is when the session goes on | today it is overwritten | a second draft beside it |
| D18 | What a hook has to tell counts as told once its answer is written out. A kill in between tells it twice | twice is better than never | marking it before, as today |
| D19 | `save_memory` called again with the same text says "Written" and adds the missing line in `MEMORY.md` | a retry is what an agent does after an error, and today's answer "already exists" ends it there | a repair by lint |
| D20 | The moments are played in copies of one warm process (`fork`) on Linux and, if it holds there, on the Mac, and in a process of their own on Windows | a start of Python is nearly all of the 0.7 s that a play took in the trial | a start for each play everywhere |
| D21 | Held files are played on every system by a stand-in that refuses, and on Windows in CI also with a file that is really held, once for each operation | the stand-in can't know Windows' rules | the stand-in alone |
| D22 | An `index.lock` that a killed git of Erudition's left is removed after ten minutes, when that git is gone by its own number and no older git runs at all | today each later sync fails until somebody deletes it by hand. A git outlives the Erudition that started it, so Erudition's own end says nothing | leaving it, with the advice; going by Erudition's own process |
| D23 | An open merge that Erudition began is ended by the next sync only while everything in it is as git left it, in the files and in the index | somebody may have begun to solve it by hand | always; never |
| D24 | A missing verdict (one of the numbers in `erudition digest --stats`) after a kill is below the bar | nothing in a note depends on it, and curing it could count a decision twice | a third file to keep in step |
| D25 | What a line of a merged Daily should be is worked out along the Daily's commits, and each repair is a commit of its own | judged by each merge's two sides alone, one of 45 made-up histories ended wrong; so, 30 of 1,500,000, and the six of them that were read are meant so ([trial](evidence/trial.md)) | the table of the first plan |
| D26 | A full disk is played by the system's own limit for a file's size, on Linux and on the Mac | git and SQLite fail by themselves then, at any moment | a stand-in for Python's writes, which git and SQLite don't see; a small disk made for each play |

## Coverage

v26 draws nothing new: what one sees are lines in a brief, in a tool's answer, in a hook's message or in doctor.

| | 01 brief | 02 saved-answers | 03 moments | 04 notes | 05 drafts |
|---|---|---|---|---|---|
| What one sees and does | "What it looks like" | nothing, or one line | n/a: a tool for tests | a retry that works | decided drafts stay decided |
| Non-goals | its own section | its own section | its own section | its own section | its own section |
| Data and state | none kept | the names of the files it has seen | none in the product | none new | each draft's last line, and a summary that was paid for |
| Empty | no section, no such note | no such folder | n/a | no `MEMORY.md` | no Daily |
| Loading | n/a | n/a | n/a | n/a | n/a |
| Error | a note that can't be read | a file that can't be changed | "What a red play says" | each answer names what isn't done | each answer names what isn't known |
| Overflow | 4,000 bytes | 500 saved files | the time budget | n/a: sizes as today | 60 days, 1,000 drafts |
| Edge cases | its own section | its own section | its own section | its own section | its own section |
| Checks, files | `eval.md`, `prd.md` | `eval.md`, `prd.md` | `eval.md`, `prd.md` | `eval.md`, `prd.md` | `eval.md`, `prd.md` |
| Depends on | – | – | – | 03 | 03 |

| | 06 hooks-sync | 07 merged-dailies | 08 setup | 09 page-installs | 10 outside-proof |
|---|---|---|---|---|---|
| What one sees and does | a warning that isn't lost | the table "What holds after a merge" | a second run that finishes the first | a pairing that is whole or not there | n/a: a script for us |
| Non-goals | its own section | its own section | its own section | its own section | its own section |
| Data and state | what is still to be told; each running git | where it began and the commit it looked up to | none new | none new | the script's own list |
| Empty | no remote, no git | no merge, no Daily in it | an empty home | no page yet | n/a |
| Loading | n/a | n/a | n/a | as today | n/a |
| Error | each step says what it left | git can't tell: nothing is changed | each step says what it left | as today | "What it prints" |
| Overflow | 100 findings | 200 merges, 60 Dailies | n/a | n/a | 1,500 notes |
| Edge cases | its own section | its own section | its own section | its own section | its own section |
| Checks, files | `eval.md`, `prd.md` | `eval.md`, `prd.md` | `eval.md`, `prd.md` | `eval.md`, `prd.md` | `eval.md`, `prd.md` |
| Depends on | 04, 05 | 06 | 07 | 07 | 02 |

11 depends on all others and shows nothing.

## Non-goals

Power loss and a damaged disk; two people typing in the same note at once (the README's "Write safety" stays); what Obsidian, obsidian-git or T3 Code do when they are interrupted; undoing what a user did on purpose; a history of interruptions; a merge driver; a repair of merges from before 0.32.0; everything that D6 names.

## The critic's round

A fresh reader without my reasoning went through the plan on 2027-01-01 and had 30 findings. Those about the code were looked up there; none is open.

- **Changed the design:** 07's rule for a merged Daily (the second machine undid what was approved after the first one's repair; rows were missing; edited lines of the Log doubled): now D25, played as a model. 05: a renewal killed halfway froze its draft, a decision made while the summariser was asked was undone, a session past midnight was drafted twice. 06: the lock of a git that still runs could have been deleted (D22), and an open merge was judged by its text alone (D23). 02: an answer without a thread's name would have passed as the session's own.
- **Made the checks see more:** counts and texts in 07's histories, the time of the last change in 10's, programs with a session of their own in 10, what R12 reads, known faults judged by full runs only, a full disk for git and SQLite too (D26).
- **Costs:** every budget is measured against 0.30.0, with a mode of `scripts/hook_speed.py` that 03 adds; each ticket adds what its moments cost a pull request.
- **Moved:** what the tools say of held drafts from 05 to 06, since its code is 04's in the same wave; what 08 and 09 need of the tool into 03; lines for the backlog to the coordinator.
- **Not taken:** to play the full disk once for each operation instead of at every moment. With D26 it costs no more than the other ways, and moments that can't differ are left out. To cut D22: a lock that somebody has to delete by hand is above the bar (D4), so it stays, by git's own number.
- **The critic tried and couldn't break:** D13's number, the way back to 0.30.1, D18, the order of the waves.

## Amendments

- **2027-01-02, 03:** the tool, its tests and R12 find the area files below `tests/operations/` by themselves, since v27 is built beside v26 and adds its own. Small, and asked for by v27's coordinating thread. An area without its list of seen functions, a list without its area, and a folder with no area at all are red.
- **2027-01-02, 03:** a pull request's moments on Windows take one job at most, within D12, whose words put every moment there daily and before each release. GitHub's first runs measured 62 s of one processor an operation where 40 were reckoned, so 150 operations would take six jobs of seven minutes from the tests that a pull request waits for. One part runs, in turn by the run's number, six pull requests play all six, and the log says which ran. Two jobs, as first built, were still over D12's minute by 03's own sum.
- **2027-01-02, 03:** "held" also plays a file that is held while it is read, to the end and for that one read alone, for Erudition's own files and the notes that an operation touches. Asked for by 03's critic; decided by the coordinator, since 05, 06, 08 and 09 each name faults of this kind. A change of a file's rights is a moment as well, which 09 needs.
- **2027-01-02, 03:** each opening for reading is held, not a file's first alone, and so is every file that the operation writes, named or not. A lock that a process keeps after its answer is a fault of R5, a file's rights count in R4, and a known fault names the lines that differ. Asked for by 03's second critic, whose broken copies of Erudition stayed green without them; decided by the coordinator.
- **2027-01-02, 06:** it plays the look at saved answers too, and may change `threads.py` and `manifest.py`. Three reviews of 02 in a row found the same fault in another file each: what is held for a moment was taken for empty, and an answer of the account's own was emptied. Three were cured in 02. The two that are left are rarer than D4's bar for holding 0.30.1, and the moments find what else there is.
- **2027-01-02, 06:** it also removes git's other locks that stop a sync, by the same rule as `index.lock` (D22): a branch's, `HEAD`'s, `packed-refs` and `config`. 10 found one in 0.30.1 that no ticket had: a kill left `.git/refs/remotes/origin/main.lock`, after which no sync ever worked again and neither a session's start nor doctor said so. That needs repair by hand, so it is above the bar (D4). Decided by the coordinator.
- **2027-01-02, 07:** its edge cases and its check 1 name a merge that leaves two headings `## Log (pending)`. 10 found it in 0.30.1 without a kill: six approved drafts waited again. What the ticket promises is the same.
- **2027-01-02, 04, an exception to the goal:** a Log line without an id, and text added to the end of a note, stand there twice when Erudition is killed after the write and before its answer and the agent makes the same call again. Nothing in the call tells that from a second event with the same words, and refusing equal words would lose real lines. With an id it is clean. It stays a known fault with a line in the backlog. Decided by the coordinator; the user is told.
- **2027-01-02, 06:** the undoing of a merge that was cut off also takes up a Daily that somebody began anew meanwhile, as `append_log_line` does when git had taken the file away: the day's text from before comes back with the new lines in it. Today the undo says "may hold what somebody typed" and leaves the new file, so the day's Log has to come from git by hand, which is above D4's bar. Found by both critics of 05 for the digest, whose own lines wait for git since then. Decided by the coordinator.
