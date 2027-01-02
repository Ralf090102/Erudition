# What the moments cost

Ticket 03, the same day, Mac and state as [moments](moments.md). What GitHub took is measured in three runs of the same day: 53246893853 (the pull request's first), 53247937402 and 53249836955 (all moments on Windows, from a throwaway branch).

## On the Mac

All 188 plays of the six operations take 57 s in one process, on a Mac that was about half idle: 9.5 s an operation. With three workers it was 40 s at best, and 73 s when other projects took all of the processor.

| Operation | Plays | Together | Killed | Moved | Held | Full |
|---|---|---|---|---|---|---|
| discard a draft | 37 | 8.7 s | 0.20 s | 0.23 s | 0.42 s | 0.21 s |
| approve a draft | 37 | 9.2 s | 0.25 s | 0.20 s | 0.38 s | 0.18 s |
| a Stop with a remote | 57 | 28.6 s | 0.47 s | 0.42 s | 0.57 s | 0.44 s |
| append a Log line | 19 | 3.3 s | 0.15 s | 0.15 s | 0.34 s | 0.15 s |
| append a Log line with an id | 19 | 3.3 s | 0.16 s | 0.15 s | 0.36 s | 0.15 s |
| write a note | 19 | 3.8 s | 0.15 s | 0.19 s | 0.39 s | 0.15 s |

(The four last columns: the median play.) The trial took 0.7 s for a kill and 3 s for a held file. A play is cheaper now since the steps are copies of a warm process, and since a writer's wait for a held file is counted and not waited.

Without copies, as on Windows, a play needs two processes that start by themselves. On this Mac (`MOMENTS_EACH_ALONE=1`) that was 0.85 s a play where the copies took 0.2 to 0.4 s.

## On GitHub

Six operations, four processors and four workers a machine:

| What | Jobs | Plays | The tests took | That is, for an operation | The tests' own times added up | Reckoned before |
|---|---|---|---|---|---|---|
| Linux, all | 164894971894 | 182 | 35 s | **24 s** of one processor | 15 s | 12 s |
| Windows, three of each way | 164894971846 | 69 | 93 s | **62 s** | 50 s | 40 s |
| Windows, all | 164898909467 and …471 | 180 | 114 and 105 s | **146 s** | 99 s | 110 s |
| Windows, all, once more | 164904371194 and …214 | 180 | 113 and 106 s | 146 s | 100 s | |

`COSTS` has the first of the two numbers, in which workers also stand idle: with six operations the Stop alone is 34 s of Linux's 35. With more operations they fill up, so the truth lies between the two. Around the tests a job takes 14 s on Linux and 33 s on Windows. `COSTS` for the Mac (60 s) is still reckoned: twice what it was, as on Linux.

## The sum for 04 to 09 (D12)

- **How many operations:** six today. 04 to 09 bring about 150, by their `prd.md`: 04 about 42, 05 25, 06 32, 07 10, 08 16, 09 25. That is my count, and each ticket puts its own here.
- **The pull request's run** is reckoned from the 27 other jobs of run 53246893853, 20 at once. GitHub doesn't take the jobs in the order of the file: in that run the moments on Windows, the second in the matrix, waited eight minutes for a machine. So the first number of each pair is for the best case (the moments start first), the second the mean of 3,000 orders at random. Without moments the run takes 12.5 and 13.2 min.

| Operations | Linux, all | Windows, in a pull request | With Linux alone | With both | With all of Windows' parts |
|---|---|---|---|---|---|
| 6, today | 1 job of 0.8 min | 1 of 2.1 min | 12.5, 13.3 | 12.5, 13.4 | the same |
| 50 | 3 of 1.9 min | 2 of 6, 2.7 min | 12.5, 13.5 | 12.5, 13.8 | 12.5, 14.4 |
| 100 | 5 of 2.2 min | 2 of 6, 4.9 min | 12.5, 13.8 | 12.5, 14.4 | 13.0, 15.5 |
| 150 | 6 of 2.7 min | 2 of 6, 7.0 min | 12.5, **14.1** | 12.7, **15.0** | 15.0, 16.3 |

- **Linux alone stays within D12's minute, just:** 0.9 min more with 150 operations. So a pull request plays every moment there, and the way out that the user settled (every kill, and a third of the other ways in turn) is built and not switched on. It would give back 0.3 min. It is one word in `scripts/what_to_test.py`: `ON_A_PULL_REQUEST_LINUX_PLAYS = "a third"`.
- **Windows takes two jobs of a pull request at most** (plan.md, Amendments): where three of each way need more parts, two run in turn by the run's number, so three runs in a row play all six. The log of `look` says which. With Linux it is 1.8 min more with 150 operations, where all six parts would be 3.1.
- **All moments on Windows,** each day and for a release's pull request: with 150 operations six jobs of 16 min, so a release's run gets longer than its longest job of today (12 min). Its limit is 30 min.
- The number of jobs comes from the `.seen` lists, so no later ticket changes a workflow.

## Still to be started, after the push

`gh workflow run` takes a workflow only when its file is on `main`.

| Check | What to start | What to read |
|---|---|---|
| 6, Linux and Windows, five each | five runs of `Tests` on the pull request: `gh run rerun <run>` once the one before is over | the jobs `moments (Linux, all, …)` and `moments (Windows, ends, …)`: the same lines in the step "What each play took and found" each time, but for the times and the gits that are cut |
| 7 | nothing: the pull request's first green run | its length beside the run of the pull request before it. The first run (53246893853) was red for other reasons and took 17.9 min, with other runs of the account beside it |
| 8, Windows | after the merge `gh workflow run moments.yml`. All moments were played there from the throwaway branch: run 53249836955 is green | `Moments` is green, and in that step's lines `played` is as large as `moments` for every operation and way |
| 8, Mac | `gh workflow run daily-mac.yml --ref <branch>`, on a commit that is no pull request's head | the jobs `mac / moments (macOS, all, …)` and their time |

## 10. The hooks side by side

`python scripts/hook_speed.py --program <0.30.0> --beside <0.30.0>`, both by the path in their version's folder, in two made-up vaults of 1,500 notes and 60 Dailies. The difference that it finds between a version and itself, in percent:

| | 40 rounds | | | 80 rounds | | |
|---|---|---|---|---|---|---|
| Load at the start | 21.7 | 17.3 | 12.4 | 8.1 | 5.2 | 8.0 |
| a start | -0.8 | -1.9 | -0.9 | +0.3 | +0.9 | -0.3 |
| a message | **-3.6** | -0.1 | +1.9 | -0.3 | +0.3 | +0.0 |
| a Stop with nothing to do | -1.4 | **+2.0** | **+2.2** | -0.6 | +0.1 | +0.3 |
| a Stop with a changed note | +1.0 | -1.3 | +1.7 | +0.4 | +1.9 | -0.0 |
| git-guard | -0.8 | -0.0 | +0.7 | +0.2 | -0.5 | +0.0 |

With 40 rounds three of fifteen are not under 2 %. So the rounds were raised to 80, as the check says, and all fifteen are. The Mac was never wholly quiet: other projects worked on it, the second run with 80 rounds took 12 minutes in place of 4, and its +1.9 % is close to the limit. In the quietest run a start took 467 ms, a message 108 ms, a Stop with nothing to do 363 ms, one with a changed note 461 ms and `git-guard` 41 ms.

How far to trust one run: drawn again from its own 80 pairs, the difference lies within 1 % for `git-guard` and within 2.5 % for a Stop with a changed note in the quietest run, and within 5 % in the loud one. A budget of 5 % wants a quiet Mac.

Since these runs one thing changed in the script: between two hooks it waits only for the program behind its own start, and no longer for another session's too. The hooks themselves are timed as before.
