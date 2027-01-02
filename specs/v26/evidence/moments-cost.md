# What the moments cost

Ticket 03, the same day, Mac and state as [moments](moments.md). Everything about GitHub is **reckoned**: this branch hasn't been pushed, so nothing of it ran there yet.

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

## The sum for 04 to 09 (D12)

- **How many operations:** six today. 04 to 09 bring about 150, by their `prd.md`: 04 about 42, 05 25, 06 32, 07 10, 08 16, 09 25. That is my count, and each ticket puts its own here.
- **What one costs:** 12 s of one processor on Linux for all moments, 40 s on Windows for the first, the middle and the last moment of each way. Both are reckoned from the Mac with something to spare.
- **The pull request's run,** reckoned from the job times of run 53128028722 (29 jobs, 20 at once), with the jobs that `what_to_test.py` would make:

| Operations | Linux | Windows | The run with Linux alone | With both |
|---|---|---|---|---|
| none | | | 12.1 min | 12.1 min |
| 6, today | 1 job of 1.1 min | 1 of 2.8 min | 12.1 min | 12.1 min |
| 50 | 2 of 2.0 min | 5 of 3.5 min | 12.1 min | 12.8 min |
| 150 | 4 of 2.6 min | 6 of 6.0 min | 12.4 min | **14.7 min** |

- **Linux fits into D12's one minute, so a pull request plays every moment there.** The way out that the user settled (every kill, and a third of the other ways in turn) is built and not switched on. It is one word in `scripts/what_to_test.py`: `ON_A_PULL_REQUEST_LINUX_PLAYS = "a third"`.
- **Windows doesn't fit once most of 04 to 09 are in,** and that way out doesn't help, since it is about Linux. If the 40 s hold, the minute is used up at about 60 operations. The first ticket with many operations has to measure it. Then the choice is: Windows plays fewer moments for a pull request, or only in the daily run.
- The number of jobs comes from the `.seen` lists, so no later ticket changes a workflow. Its numbers are `COSTS` in `scripts/what_to_test.py`, and they are to be put right by GitHub's first runs.

## Still to be started, after the push

None of these commands was tried. `gh workflow run` takes a workflow only when its file is on `main`.

| Check | What to start | What to read |
|---|---|---|
| 2, on Linux | nothing: the pull request's `test` jobs | `test_git_and_a_database_fail_by_themselves_on_a_full_disk` ran and is green |
| 6, Linux and Windows, five each | five runs of `Tests` on the pull request: `gh run rerun <run>` once the one before is over | the jobs `moments (Linux, all, …)` and `moments (Windows, ends, …)`: the same lines in the step "What each play took and found" each time, but for the times and the gits that are cut |
| 7 | nothing: the pull request's first run | its length beside the run of the pull request before it, and the longest job |
| 8, Windows | after the merge `gh workflow run moments.yml`. Before it, a branch whose `moments.yml` also has `push:` under `on:` | `Moments` is green, and in that step's lines `played` is as large as `moments` for every operation and way |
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
