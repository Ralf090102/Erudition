# The numbers before the speed work

Erudition 0.25.0, measured by 08's two scripts. Each table names the command that gave it.

## The Mac

macOS on arm64 with 10 cores, Python 3.15.2, on 2026-12-29 between 04:36 and 04:41, at night and with no other session running. The load was 2.3 to 5.4, and one whole core of it was the system's own `fseventsd` (`ps -axo %cpu,time,comm -r`), which had used 17 hours of processor time in the 4.6 days since the last start (`uptime`).

### The two hooks that run most

`python scripts/hook_speed.py --run`, three times for each account, medians of 25:

| | Work account | Personal account |
|---|---|---|
| a bare start of its Python | 11, 11, 11 ms | 11, 12, 11 ms |
| `git-guard` | 60, 57, 60 ms (5.4, 5.1, 5.3 bare starts) | 57, 59, 58 ms (5.0, 5.0, 5.1) |
| `prompt` | 136, 130, 137 ms (12.2, 11.7, 12.1) | 128, 132, 132 ms (11.2, 11.1, 11.6) |

**The plan's table had 104 ms and 0.27 s.** They were taken on 2026-12-25 and 26 with other work going on, when a bare start took 22 to 27 ms: the same Mac was half as fast. So its targets in milliseconds say nothing by themselves: 65 ms for the guard is met before anything was done. What holds is the share, as the plan has it for the PC.

### The hooks as Claude Code wrote them down

`python scripts/hook_speed.py --real --days 7`, 2026-12-23 to 29, most of it with 0.24.1 and 0.25.0's branch being built beside it. The work account's rows are from 07:40 on the 29th, the personal account's from 04:40. Claude Code writes each hook of a Stop down twice, which the first form of the script counted twice; on the work account every one of 2,250 stood there exactly twice, so the personal `repo-stop` and `stop` are given here with half of what was counted:

| Hook | Account | Times | Median | 95th percentile | Together |
|---|---|---|---|---|---|
| `session-start` | work | 609 | 2,091 ms | 3,872 ms | 1,412 s |
| `stop` | work | 961 | 661 ms | 3,077 ms | 916 s |
| `thread-filter` | work | 290 | 150 ms | 396 ms | 48 s |
| `git-guard` that said something | work | 4 | 1,378 ms | 1,636 ms | 5 s |
| `repo-start` | personal | 69 | 1,744 ms | 4,557 ms | 152 s |
| `repo-stop` | personal | 45 | 218 ms | 4,946 ms | 78 s |
| `session-start` | personal | 1 | 2,731 ms | – | 3 s |
| `stop` | personal | 2 | 1,646 ms | 2,894 ms | 3 s |

Claude Code writes no time for a `git-guard` or a `prompt` that said nothing.

### The page's server

`python scripts/hook_speed.py --server`, the installed one. The first two rows are from the night, with every page left alone since hours; the others from 07:21 on the same day, while threads worked and wrote their transcripts:

| | Share of a core | Questions a second | Walks | Documents built | Sent |
|---|---|---|---|---|---|
| at night, over 31 s | 9.2% | 15.8 | 0.9 | 0.0 | 0.0 |
| at night, since its start 3.1 h before | 13.1% | 14.6 | 1.3 | 0.5 | 0.2 |
| while threads work, three times 30 s at a load of 4 to 5 | 43.1, 46.4, 45.5% | 18.1, 18.0, 18.0 | 9.7, 9.9, 10.4 | 10.9, 11.3, 12.1 | 0.0 |
| by day, since its start 5.8 h before | 22.3% | 15.6 | 3.2 | 2.8 | 0.2 |

`top -l 2 -s 30 -pid <the server>` gave 9.5% over the same 30 s in which the script said 9.6%. The plan had about 50% for 0.24.1, with 17.7 questions, 7 walks and 7 documents a second, day and night: at night 0.25.0 builds far fewer. While threads work it is what the plan had: ten walks and eleven documents a second, of which none had changed for anybody. With a suite of tests running beside it (load 10) the same command gave 106% of a core. Whether somebody used a page during these runs isn't known: the server doesn't tell, and no reading was taken with one page used on purpose. What a used tab costs is played below.

### Many tabs, played

`python scripts/tabs_replay.py --tabs <n> --quiet <n> --version-of <0.25.0>`, the four cases side by side, three times:

| | Share of a core | Middle one | Of 18 used |
|---|---|---|---|
| 18 tabs, all used | 11.7, 13.3, 12.5% | 12.5% | 100% |
| 18 tabs, 17 of them quiet as 10 has it | 5.6, 5.6, 5.4% | 5.6% | 45% |
| 18 tabs, all quiet | 3.3, 3.5, 3.6% | 3.5% | 28% |
| one tab, used | 3.4, 3.8, 4.0% | 3.8% | 30% |

Each lies within a fifth of its middle one. In the plan's replay the two quiet cases came to 35 and 22%, on a slower Mac and with another build of the server: a document cost more then, and what every tab asks once a second (whether its login stands) is a larger part of less.

**With quiet tabs that only ask less often, as they are played here, 10's targets are missed:** at most 40% with 17 of 18 quiet and 25% with all of them. So 10 also has to make that question once a second cheaper. It is measured again with 10 built; if it still misses them, the numbers go to the user.

## The PC

Measured on 2026-12-29 by a session there: Windows 11, 12 cores, 2 to 9% busy.

| 0.25.0 on a built vault, medians of 25, three rounds | ms | In bare starts of Python |
|---|---|---|
| a bare start | 42, 42, 42 | 1 |
| `git-guard` before an ordinary command | 158, 157, 159 | 3.7 |
| `prompt` | 339, 334, 339 | 8.0 |

What Claude Code wrote down there from 2026-12-23 to 29 for the work account, with 0.24.1 installed:

| Hook | Times | Middle one | 95 of 100 within |
|---|---|---|---|
| `session-start` | 155 | 6.1 s | 21.2 s |
| `stop` | 175 | 2.1 s | 8.8 s |
| `thread-filter` | 9 | 0.4 s | 1.9 s |

A `git-guard` and a `prompt` that say nothing have no time there. No page server ran, so `--server` had nothing to read.
The owner's own account wasn't measured there.
