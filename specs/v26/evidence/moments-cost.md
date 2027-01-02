# What the moments cost

Ticket 03, the same day, Mac and state as [moments](moments.md). What GitHub took is measured in six runs of the same day: 53246893853 (the pull request's first), 53247937402, 53249836955 and 53255419326 (all moments on Windows, from a throwaway branch), and at `a90895f6` 53258511003 (the pull request) and 53258549062 (`Daily Mac`, by hand). None has the 288 plays yet.

## On the Mac

All 288 plays of the six operations take 137 s, one after the other, at a load of about 9 on ten cores: 23 s an operation. Before the second critic it was 252 plays and 119 s, before the first 188 plays and 57 s on a Mac that was half idle. So the times don't compare exactly: the same 288 took 98 s in a second run on a quieter Mac.

| Operation | Plays | Together | Killed | Moved | Held | Held while it is read | Full |
|---|---|---|---|---|---|---|---|
| discard a draft | 55 | 21.0 s | 0.32 s | 0.28 s | 0.53 s | 0.49 s | 0.27 s |
| approve a draft | 55 | 20.6 s | 0.28 s | 0.23 s | 0.53 s | 0.55 s | 0.27 s |
| a Stop with a remote | 93 | 72.1 s | 0.76 s | 0.68 s | 0.87 s | 0.74 s | 0.68 s |
| append a Log line | 31 | 8.5 s | 0.23 s | 0.21 s | 0.42 s | 0.23 s | 0.23 s |
| append a Log line with an id | 31 | 8.9 s | 0.27 s | 0.27 s | 0.41 s | 0.21 s | 0.22 s |
| write a note | 23 | 5.6 s | 0.22 s | 0.20 s | 0.44 s | 0.30 s | 0.21 s |

**Files held while they are read:** 86 of the 288 plays and 47.8 s of the 137, two for each opening. 50 of them were there before; the other 36 came as every opening counts, not a file's first alone, and as what an operation writes is held too. **The Stop has 34 of the 86,** at 17 openings. The coordinator kept them all, in both lengths, since the Stop is the hook that runs most. A later operation of this size tells its number here and needs no leave.

(The five last columns: the median play.) The trial took 0.7 s for a kill and 3 s for a held file. A play is cheaper now since the steps are copies of a warm process, and since a writer's wait for a held file is counted and not waited.

Without copies, as on Windows, a play needs two processes that start by themselves. On this Mac (`MOMENTS_EACH_ALONE=1`) that was 0.85 s a play where the copies took 0.2 to 0.4 s.

## On GitHub

Six operations, four processors and four workers a machine, before the critic's findings:

| What | Jobs | Plays | The tests took | That is, for an operation | The tests' own times added up | Reckoned before |
|---|---|---|---|---|---|---|
| Linux, all | 164894971894 | 182 | 35 s | **24 s** of one processor | 15 s | 12 s |
| Windows, three of each way | 164894971846 | 69 | 93 s | **62 s** | 50 s | 40 s |
| Windows, all | 164898909467 and …471 | 180 | 114 and 105 s | **146 s** | 99 s | 110 s |
| Windows, all, once more | 164904371194 and …214 | 180 | 113 and 106 s | 146 s | 100 s | |
| **Windows, all, after the findings** | 164922274850, …854 and 164922275018 | 230 | 132, 162 and 56 s | **233 s** | 123 s | 195 s |
| **Linux, all, after the first critic** | 164931939629 | 246 | 45 s | **30 s** | 21 s | 32 s |
| **macOS, all, after the first critic** | 164932242909 | 252 | 108 s | **72 s** | 45 s | 80 s |

`COSTS` has the first of the two numbers, in which workers also stand idle: with six operations the Stop alone is 34 s of Linux's 35. With more operations they fill up, so the truth lies between the two. Around the tests a job takes 14 s on Linux, 27 s on the Mac and 33 s on Windows. With 288 plays for 188, `COSTS` has half more for Linux than that run's 24 s (37 s; 24 s where a third is played). Reckoned from the later run with 246 plays it would be 35 s. The Mac has its measured 72 s raised from 252 plays to 288 (82 s). Windows has what 230 plays took there, raised by the same share as the plays since then (266 s), and still 62 s for the three of each way, whose number is the same. None of the raised ones is measured yet. GitHub's next run of the pull request measures Linux.

## The sum for 04 to 09 (D12)

- **How many operations:** six today. 04 to 09 bring about 150, by their `prd.md`: 04 about 42, 05 25, 06 32, 07 10, 08 16, 09 25. That is my count, and each ticket puts its own here.
- **The pull request's run** is reckoned from the 27 other jobs of run 53246893853, 20 at once. GitHub doesn't take the jobs in the order of the file: in that run the moments on Windows, the second in the matrix, waited eight minutes for a machine. So the first number of each pair is for the best case (the moments start first), the second the mean of 3,000 orders at random. Without moments the run takes 12.5 and 13.2 min.

| Operations | Linux, all | Windows, in a pull request | Linux alone | With both | With all of Windows' parts |
|---|---|---|---|---|---|
| 6, today | 1 job of 1.2 min | 1 of 2.1 min | 12.5, 13.3 | 12.5, 13.4 | the same |
| 50 | 4 of 2.2 min | 1 of 6, 2.7 min | 12.5, 13.7 | 12.5, 13.8 | 12.5, 14.6 |
| 100 | 6 of 2.8 min | 1 of 6, 4.9 min | 12.5, 14.2 | 12.5, 14.4 | 13.0, 15.7 |
| 150 | 6 of 4.1 min | 1 of 6, 7.0 min | 12.5, **14.5** | 12.7, **14.8** | 15.0, 16.5 |

- **Windows takes one job of a pull request at most** (plan.md, Amendments): where three of each way need more parts, one runs, in turn by the run's number, so six runs in a row play all six. The log of `look` says which.
- **D12's minute holds up to about 85 operations,** with Linux and the one Windows job: 0.94 min more with 80, 1.05 with 90, 1.17 with 100, 1.6 with 150. **From 85 on "a third" is switched on,** the way out that the user settled (on Linux every kill, and a third of the other ways in turn; the rest each day). It is one word in `scripts/what_to_test.py`: `ON_A_PULL_REQUEST_LINUX_PLAYS = "a third"`. With it the minute holds up to about 110 operations; with 150 it is 1.3 min, and nothing that is built gets below that.
- **All moments on Windows,** each day and for a release's pull request: with 100 operations six jobs of 19 min, with 150 six of 28 min, so a release's run gets longer than its longest job of today (12 min). **The limit of a job is 30 min,** so from about 130 operations on (25 min) either `MOST_PARTS` or that limit has to rise.
- **What decides more is the wait for a machine.** Measured on #265 at `aadecbc8`, all 31 jobs green: 13.1 min from the first job to the last, the moments 51 s on Linux and 101 s on Windows, all jobs together 156 min. #263, without moments, took 17.2 and 19.4 min, together 147.
- **The tool's own tests** (`tests/test_moments.py`, without the real operations) take 54 s of one processor on the Mac. On Windows they took nearly ten minutes of one worker before the second critic (job 164922066018). The new ones add about one more by `.test_durations`, which spreads them over that system's ten parts.
- The number of jobs comes from the `.seen` lists, so no later ticket changes a workflow.
- **Each of 04 to 09 adds its line here:** how many operations it brought, and their plays. The coordinator looks at this sum with GitHub's measured times before each release.
  - **04:** 42 operations and 1,560 plays since the critic's first round. Measured before it: 37 operations, 1,447 plays, 255 s of one processor on the Mac one after the other, 3 min with two workers: 6.9 s and 39 plays an operation, where the first six took 23 s and 48. Three of the 37 were among those six. The dearest: the views 36 s, a deleted memory 16 s, the emptied trash 13 s.
  - **05:** 19 operations, 1,498 plays, 1,072 s when the plays' own times are added up, 9 min with two workers on the Mac at a load of 13 to 17 from other builds: 56 s and 79 plays an operation. On a quieter Mac, before the critic's round, 1,439 plays took 664 s. Two of the 19 were among the first six. The dearest is three sessions and the commits of two days (296 plays).

### Measured with 0.31.0 (04 and 05)

63 operations, 3,168 plays on the Mac. The release's pull request at f5810838, run 53311800239, all of these jobs green:

| | Jobs | Together | The shortest and the longest |
|---|---|---|---|
| Linux, all | 5 | 868 s | 147 and 215 s |
| Windows, all (a release, and each day) | 6 | 4,470 s | 445 and 1,087 s |

Again at c45c75dc, run 53316925126, the one that was merged: Linux 892 s (118 to 238 s), Windows 4,015 s (390 to 1,200 s), the whole run 32 min.

- **Linux costs 13 s an operation,** half of what was reckoned from the first six. An ordinary pull request has these five jobs and one of Windows with three of each way. "A third" is due from about 85 operations on, as above.
- **Windows gets to a job's limit of 30 min sooner than reckoned above:** its parts are uneven, and the longest takes 18 min with 63 operations, so 29 min with 100 (on a slow machine 20 min, so 30 with 95). 06 and 07 bring about 40. Before they are merged the parts have to be split by how many moments an operation has, or `MOST_PARTS` has to rise.
- The whole run took 24.5 min, with the release's full suite on Windows beside the moments.

## Still to be started, after the push

`gh workflow run` takes a workflow only when its file is on `main`.

| Check | What to start | What to read |
|---|---|---|
| 6, Linux and Windows, five each | five runs of `Tests` on the pull request: `gh run rerun <run>` once the one before is over | the jobs `moments (Linux, all, …)` and `moments (Windows, ends, …)`: the same lines in the step "What each play took and found" each time, but for the times and the gits that are cut |
| 7 | nothing: the pull request's first green run | its length beside the run of the pull request before it. The first run (53246893853) was red for other reasons and took 17.9 min, with other runs of the account beside it |
| 8, Windows | after the merge `gh workflow run moments.yml`. All moments were played there from the throwaway branch: run 53249836955 is green | `Moments` is green, and in that step's lines `played` is as large as `moments` for every operation and way |

## 8. All moments on GitHub's Mac

`Daily Mac` started by hand on the branch at `a90895f6`: run 53258549062. The job `mac / moments (macOS, all, 1 of 1)` is green, with all 252 plays of that commit, and took 2 min 15 s. Its Mac has an Intel processor and Python 3.15.3.

The whole suite ran there too, and **one test was red,** on Python 3.11 alone: `test_an_answer_that_comes_as_the_step_ends_is_heard` asked for `os.waitid`, which a Mac's Python of that version doesn't have (job 164932243075). The tool itself doesn't use it. The test now waits with `os.waitpid`, which every version has. It is green with 3.11 on this Mac, and still red when the tool's cure is taken out.

The pull request's run at the same commit (53258511003) was red twice, and both are cured since: git's `HEAD.lock` stayed on Linux after a cut `commit`, which `KNOWN` named only as `index.lock`, and on Windows a file's `truncate` wasn't a moment, since the clock stood still between two writes.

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
