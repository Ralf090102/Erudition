# v21/24: the smoke run

2026-12-25, on both machines as they are used: the installed versions, the real vault, real sessions. 0.24.0 was looked at first ([release](release-24.md)), found late, and replaced by 0.24.1 the same day.

## Ten threads in a tab that was open before (D19)

The start is the moment the session's transcript appears on the disk; the end is the moment its card is in the page, watched in a browser of its own.

### 0.24.0: three of thirteen late

| Thread | Started after the one before | Card after |
|---|---|---|
| 1 | | **4.26 s** |
| 2 | 3.2 s | 1.05 s |
| 3 | 3.5 s | 0.30 s |
| 4 | 2.9 s | **5.22 s** |
| 5 | 5 min | 1.86 s |
| 6 | | 0.59 s |
| 7 | | 0.74 s |
| 8 | | 0.47 s |
| 9 | 2.2 s | 0.40 s |
| 10 | 11 min | 1.80 s |
| 11 | 2.8 s | **2.81 s** |
| 12 | 2.4 s | 0.38 s |
| 13 | 5.2 s | 1.14 s |

While 10 to 13 started, the page's server took 29 s of processor time in 34 s, and one question of "what changed?" took 1.1 to 1.4 s, where one second lies between two.

### Why

Built again away from the vault: 380 threads of the last 60 days, eight open tabs, five sessions that write, eight new threads, so 64 cards.

| Version | Cards after more than 2 s | Server's processor time in 23 s |
|---|---|---|
| 0.24.0 | 24, of these 16 not seen before the end | 14.3 s |
| the place in every listed thread's transcript is kept (24 of all were) | 17 | 16.3 s |
| and a new thread has only its own place looked up (all 380 were) | 7 | 8.1 s |
| and a load that follows from a question is answered from that question's look, and may come after 1.5 s (2 s were): **0.24.1** | **0** in every run, the last after 1.4 to 1.6 s | 6.1 to 7.0 s |

A fourth change shows only in a server's first seconds: what a tab waits for is asked before the round of a day of threads. All four causes are older than 0.24.0. Why no check saw them: the ones there were had few threads, and tabs that didn't compete with sessions that write.

### 0.24.1

The installed 0.24.1, two minutes after the button had put it there. The first seven started within 17 s, while the earlier ones wrote. Each was a small job of its own that this closing needed (do the links resolve, does the README name options that exist).

| Thread | Started after the one before | Card after |
|---|---|---|
| 1 | | 0.67 s |
| 2 | 2.5 s | 0.26 s |
| 3 | 2.5 s | 1.40 s |
| 4 | 2.7 s | 0.25 s |
| 5 | 3.8 s | 0.81 s |
| 6 | 2.7 s | 1.61 s |
| 7 | 2.7 s | 0.35 s |
| 8 | 10.1 s | 0.46 s |
| 9 | 9.3 s | 0.61 s |
| 10 | 1.9 s | 0.26 s |

**Ten of ten within 2 s.** The page's server took 25 s of processor time in the 50 s around them; it had just started, and asks Claude Code once about each thread's context.

## The Mac, as the work account

| Check | Result |
|---|---|
| the release | run "Release 23ac958" on the merge's commit: decide ("releasing 0.24.1"), build, publish and tag green; on PyPI; the wheel's 133 files are the source's, byte for byte |
| pin and install | `erudition pin 0.24.1` by the work account; then the page's button: "Installing 0.24.1. This page comes back by itself." after 1.6 s, 0.24.1 at the same view after 6.9 s, "0.24.1, up to date." after 9.3 s |
| every view, walked in a browser of its own | 62 views in 20 s, no error of the page, all 290 answers 200. On 0.24.0 three links from Memories were refused; they open now. A first walk, while the ten threads ran and the server was three minutes old, took 3.7 s for each thread: Claude Code is asked about a thread's context once after a start |
| a thread that compacted (34 times), with subagents | each compaction in the graph, "2 notes and files aren't named in the summary", "8 subagents from before the last compaction aren't listed" |
| routine commands | 1,057 in one line that opens |
| lint as the work account | 2 errors, 11 warnings, 210 lines to know |
| `page_speed.py` | nothing changes for a look's time: no file read, no document sent. Home 8 ms in the middle. Inputs of the project with most sessions (200) 92 ms (limit 200 ms) |
| the largest project page | **missed at first:** 49.6 KB (limit 45), as ten threads had just begun (16.5 KB) and the project's note held 35 objectives (17.4 KB), 16 of them ticked. With the ticked ones moved to the project's history note, where they belong: 42.4 KB. That each objective is sent twice is in the backlog |

What was not run again on 0.24.1: back and forward, which the personal account's session did on 0.24.0 (4.6 s and 8.4 s).

## The Mac, as the personal account

A session of that account, on 0.24.0: doctor for each account, back and forward again, the access page with nothing applied, and the same walk. All passed; the numbers are in [release-24](release-24.md).

## Windows

Sessions of the personal account there, with another session open that still ran 0.23.0.

| Check | Result |
|---|---|
| `erudition upgrade` | 15.9 s, exit 0. The vault's pin had arrived by itself |
| the version | 0.24.1 in PowerShell, `cmd` and Git Bash; `--check`: "0.24.1 installed (pypi), matches the pin" |
| doctor, both accounts | no new line, exit 0 |
| the page | its server runs in 0.24.1 at the port it had |
| a tab whose server is stopped | "Erudition has stopped. This page is from 07:28 and comes back by itself." within 0.2 s; after a new start the view was back by itself, without a click, 1.5 s and 3.8 s after the command had returned |
| a session begun after the upgrade | starts with its lines, and a prompt with "release" gets the hint for the README's two sections |
| the guard | a commit on `main` refused from Git Bash and from PowerShell; on a branch it runs; with a made-up token refused, naming the file and line and not the token |

A start right after the server was killed takes 5.8 s, where 0.5 s is usual. It is in the backlog.

## What the release needed by hand

| Step | By |
|---|---|
| the version's pull request, its merge | an agent; CI publishes and tags |
| `erudition pin`, once | the work account's agent |
| the Mac: one click on Install | the page, pressed by the agent in a browser |
| Windows: `erudition upgrade`, once | an agent there. The button does the same |
| 0.24.0 only: `erudition bootstrap`, once for each account on each machine, for its new hook | a session of the personal account, on the user's word |

No pin was edited by hand and no script written for Windows (D19, second check). 0.24.1 needed the pin and one click or command on each machine.
