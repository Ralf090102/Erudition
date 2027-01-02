# Does an outline in place of a long file pay for its extra turn? (v27/09, check 6)

## Answer

**Struck:** the sessions with the hook named as many facts (174 of 180 in each arm), but read 11% fewer characters over all
turns, not the 15% that the mark asks for (mean of the five ratios 0.887).

**It is a near miss, and it hangs on little:**

- The two ways of taking the whole disagree. By the ratio of the sums (23.7 against 28.7 million) it is 17% fewer, 0.829.
- It hangs on one question: without `guard`, where the hook cost 19% more, the mean is 0.813. Without any of the other four
  it stays above 0.85.
- It hangs on one session: without one of four (`guard` 1 or 3 without the hook, `guard` 3 or `release` 2 with it) the mean
  is between 0.834 and 0.849.
- Three sessions a cell are few. Drawn anew from the same sessions 20,000 times, the mean of ratios lies between 0.70 and
  1.03 in nine of ten draws, and at 0.85 or below in 46 of 100. Below 1 it lies in 91 of 100: that the hook saves something is
  likely, that it saves 15% is open.

## Settled before the first run that counts

Written on 2027-01-02 at 22:00 (UTC+8) and committed before a session that counts was played. Nothing of this section was
changed afterwards.

**What is played.** `claude -p` (Claude Code 2.1.356, `claude-opus-5-6`, effort `high`) in a copy of this repo at `517eef94`
without git. It may use Read, Grep and Glob. Two arms, the same but for a throwaway hook: a Read of a whole `*.md` below
`specs/` that is over 6,000 characters is refused with the file's outline (`passages.outline`) and "Read a part with
`offset` and `limit` (the lines are given), or call Read again as you did to get all of it." The second such call for the
same file passes. Files that always come whole (07's 13) and outlines over two thirds of their file are left alone. So are
files outside `specs/`, as the ticket has it. Five questions, three fresh sessions each with the hook and three without, two
at a time and the arms in turn. A session has 470 seconds. One that breaks (no answer, no login, out of time) is played
again and named here. Each prompt is the question and "Answer from the texts of this repo, mostly those below `specs/`. Your
last message is the whole answer."

**What is counted,** by a script from each session's stream:

- **The mark's number:** characters read over all turns. Each tool result's characters, as the model got them, times the
  turns after it; a turn is one answer of the model. Refusals with their outline count like any result.
- Beside it: the plain sum of those characters, the tokens as the API tells them, turns, seconds, how often the hook stepped
  in and what came next.

**The whole** is taken in two ways: the mean of the five questions' ratios (each the median with the hook over the median
without), which is the mark's, and the ratio of the sums over all 15 sessions of each arm.

**Facts.** A fact is named when the answer states its substance in any words; details in brackets, file names and numbers
needn't be there unless the fact is that number, nor the reason when what it is the reason for is stated. It is wrong when
the answer contradicts it, else missing, also when only half of its main statement is there. A fresh session judges each
answer without knowing its arm, and gives the words that show it.

**The mark:** passed when the sessions with the hook name as many facts in all as those without (the sum over 15 sessions
each) and the characters read over all turns are at least 15% fewer (the mean of ratios at 0.85 or below). Else struck.
Beside the sentence stands whether it changes when one question or one session is left out, or by the other way of taking
the whole.

### The five questions and their facts

Places are below `specs/`. Every question needs several files over 6,000 characters.

**1. release.** How does a finished change get from `main` onto both machines today, and how did that way change from v21 to v25? For each step: what was changed, why, and what it guards against.

| | Fact | Where |
|---|---|---|
| 1 | The version that a vault wants stands in a file of the vault (`System/pins.toml`) and is raised with `erudition pin`. | `v21/tickets/08-pins/prd.md:7`, `v21/tickets/08-pins/prd.md:20` |
| 2 | A version is installed only if Erudition's own release workflow published it, which PyPI is asked (at the pin or at the install). | `v21/plan.md:81`, `v21/tickets/08-pins/prd.md:19` |
| 3 | Each version lies in a folder of its own, and a small launcher runs the one that is current. | `v21/tickets/09-versions/prd.md:7`, `v21/tickets/09-versions/prd.md:11` |
| 4 | The new version is checked before it is put in use, and if the check fails the old one stays in use. | `v21/tickets/09-versions/prd.md:18` |
| 5 | Running sessions needn't be closed: they keep their version until they end. | `v21/tickets/09-versions/prd.md:19` |
| 6 | There is a way back to the version before (`erudition upgrade --back`, or "Go back" on the page). | `v21/tickets/26-move-and-back/prd.md:15` |
| 7 | The page says that a version is ready and installs it at a click; nothing installs by itself. | `v21/tickets/10-update-button/prd.md:3`, `v21/tickets/10-update-button/prd.md:23` |
| 8 | Since v24 a release doesn't wait for the full macOS run, which starts after the release. | `v24/plan.md:49` |
| 9 | Since v24 a fix and its version are one pull request (`release/<x>`), where there were two. | `v24/plan.md:50` |
| 10 | Since v24 the same files aren't tested twice: what was tested is known by the files' hash (git's tree). | `v24/plan.md:34`, `v24/plan.md:53` |
| 11 | v24's aim in time: about 25 minutes (30 at most) from the last push of a small fix to PyPI. | `v24/plan.md:12` |
| 12 | Since v25 the page shows an install's steps in a small window, with the time each took and no percentage. | `v25/plan.md:90`, `v25/plan.md:91` |

**2. speed.** What made Erudition slow, its page's server and its hooks, what was done about it from v21 to v23, how much did that bring, and which ways were turned down?

| | Fact | Where |
|---|---|---|
| 1 | Every open tab asked the server once a second, whether anybody looked at it or not, so it built far more documents than it sent (76 for each one sent). | `v23/plan.md:39`, `v23/evidence/speed.md:10` |
| 2 | The guard's own check takes 1.6 ms of its 104: nearly all of a hook's time goes into starting Python and loading code. | `v23/evidence/speed.md:49` |
| 3 | A session's start waited for the network: `git fetch` took 1.1 of 1.8 s. | `v23/evidence/speed.md:51` |
| 4 | v21 made the vault be read once for all tabs, and only when something changed. | `v21/plan.md:30` |
| 5 | v21: the page asks "anything new?" once a second, and an open stream (server-sent events) was turned down. | `v21/plan.md:77` |
| 6 | v21: a second question about Inputs was slow since the transcript of a running session was read again from its start; now it is read on from where it ended. | `v21/evidence/page-speed.md:11`, `v21/evidence/page-speed.md:14` |
| 7 | v23: a page that nobody touched for five minutes asks every 15 seconds. | `v23/plan.md:83`, `v23/tickets/10-quiet-tabs/prd.md:18` |
| 8 | v23: the guard and the prompt hook load only the modules they use. | `v23/tickets/11-lean-hooks/prd.md:3` |
| 9 | v23: a session starts with the notes that are here, and those of the other machine are fetched in the background. | `v23/plan.md:85`, `v23/tickets/12-session-start/prd.md:3` |
| 10 | What it brought for the hooks in real use: the guard and `prompt` take about half of what they took on the Mac (55 to 29 ms and 127 to 58 ms for the work account, or 52 to 55% and 45 to 48%). | `v23/evidence/real-use.md:41`, `v23/evidence/real-use.md:44` |
| 11 | Quiet tabs didn't stay quiet at first: a changed title made T3 Code give each page the focus, which woke them all; that was cured. | `v23/evidence/real-use.md:56`, `v23/evidence/real-use.md:67` |
| 12 | Turned down: a guard that stays resident (or the page's server answering for it), since a security check would hang on another process. | `v23/plan.md:84` |

**3. machines.** How does one machine open the other machine's Erudition page, from turning it on to the click, what protects that, what can't be done from there, and what was decided against on the way?

| | Fact | Where |
|---|---|---|
| 1 | Requests of other machines come in at a port (a listener) of their own, since a request's headers can't tell them from local ones. | `v22/plan.md:62`, `v22/evidence/connection.md:22` |
| 2 | Tailscale's `serve` carries it, and Erudition touches only its own entry there (never port 443, never a reset). | `v22/plan.md:63`, `v22/tickets/01-door/prd.md:14` |
| 3 | It is off until the personal account turns it on in Settings at that machine. | `v22/plan.md:60`, `v22/tickets/01-door/prd.md:30` |
| 4 | The machines are paired once with a code shown at the host, good for 10 minutes and one use. | `v22/plan.md:56`, `v22/tickets/01-door/prd.md:32` |
| 5 | The host proves itself before the visitor sends it the code or the secret. | `v22/tickets/01-door/prd.md:33` |
| 6 | The pairing is kept by the other machine's Erudition and not by its browser, since a login kept there would be open to every agent that can use that browser. | `v22/plan.md:57` |
| 7 | A click fetches a link (token) that works once, within a minute. | `v22/plan.md:57`, `v22/tickets/01-door/prd.md:40` |
| 8 | A pairing ends after 30 days without use, or when it is removed at the host. | `v22/plan.md:56`, `v22/tickets/01-door/prd.md:36` |
| 9 | From there one can't change access, install or go back a version, or change the switch and the pairings. | `v22/plan.md:60`, `v22/tickets/01-door/prd.md:26` |
| 10 | Each account sees there what the same account sees at that machine: personal to personal, work to work. | `v22/plan.md:58`, `v22/tickets/01-door/prd.md:54` |
| 11 | A tab that belongs to a T3 Code thread opens no other machine. | `v22/plan.md:69`, `v22/tickets/01-door/prd.md:41` |
| 12 | A work account's shell may use `tailscale` only to read, since with `serve` it could put a program between the two machines. | `v22/plan.md:70`, `v22/tickets/01-door/prd.md:62` |

**4. guard.** How did the guard on a work account's shell commands change from v21 to v23, which gap did each change close, and what does it let through on purpose?

| | Fact | Where |
|---|---|---|
| 1 | v21 gave it a reader that reads a command as the shell does (quotes, heredocs, substitutions, code handed to another shell), so that every rule judges what would run. | `v21/tickets/28-guard-reader/prd.md:10`, `v21/tickets/28-guard-reader/prd.md:11` |
| 2 | The new reader only adds refusals: what the released guard refused stays refused. | `v21/tickets/28-guard-reader/prd.md:9` |
| 3 | What it can't read is refused for a work account when it names what a rule is about, while the personal account's runs. | `v21/tickets/28-guard-reader/prd.md:12` |
| 4 | The judgement may take a second at most; a work account's command that takes longer is refused. | `v21/tickets/28-guard-reader/prd.md:13` |
| 5 | Commands over the vault as a whole (a recursive `grep`, `cp -r`, `tar`) are refused to a work account. | `v21/tickets/28-guard-reader/prd.md:15` |
| 6 | PowerShell commands are judged too: a hook registered for Bash alone never saw that tool. | `v21/tickets/30-powershell-guard/prd.md:5` |
| 7 | A commit that holds a token is refused (v21/27). | `v21/plan.md:55`, `v21/evidence/guard-checks.md:11` |
| 8 | Harmless reads that it refused before are let through (v21/27). | `v21/plan.md:55`, `v21/plan.md:88` |
| 9 | Claude Code lets a command run unless the hook ends with exactly 2, so a missing or broken Erudition let it through; since v22 the hook's command itself refuses then. | `v22/tickets/02-guard-hook/prd.md:7`, `v22/tickets/02-guard-hook/prd.md:11` |
| 10 | Since v22 a command is refused too when the guard hangs or is killed (`onFailure: block`). | `v22/plan.md:128` |
| 11 | v23 made it load only what it uses, for speed, with the same verdicts. | `v23/tickets/11-lean-hooks/prd.md:3`, `v23/tickets/11-lean-hooks/prd.md:15` |
| 12 | Let through: a script (a file it writes and runs, a path put together from pieces) that hides what it does. | `v21/tickets/28-guard-reader/prd.md:22` |

**5. faults.** Which programs did v22 to v26 build or plan to find the faults that ordinary tests miss? For each one: what kind of fault it is after, how it works, when it runs, and what it has found.

| | Fact | Where |
|---|---|---|
| 1 | The walker goes random ways over the page and checks fixed rules after each step (typed text is never lost, "done" is true, no account sees too much, an open tab equals a new one). | `v22/evidence/walker.md:3`, `v22/tickets/03-walker/prd.md:13` |
| 2 | The walker's saved paths are played on every pull request, while the random walk is run by hand before a release. | `v22/plan.md:66` |
| 3 | Most of the walker's new finds were flaws of its own oracle and no faults of the page. | `v22/evidence/walker.md:22`, `v22/evidence/walker.md:49` |
| 4 | `stalls` pauses the machine at the places where one part waits for another. | `v23/plan.md:88`, `v23/tickets/17-stalls/prd.md:33` |
| 5 | The pauses are drawn from a seed, so a failing run can be played again. | `v23/plan.md:88`, `v23/tickets/17-stalls/prd.md:39` |
| 6 | Load alone doesn't find such faults: a walk passed nine times of nine under a load of 40 and failed at once when answers came 1.2 s late. | `v23/plan.md:88`, `v23/tickets/17-stalls/prd.md:7` |
| 7 | `Stalls` runs by schedule (daily) and by hand, and no pull request waits for it. | `v23/tickets/17-stalls/prd.md:43` |
| 8 | What `stalls` found were mostly tests that took a fast machine for granted; nothing was lost and no account told too much. | `v23/evidence/stalls.md:20` |
| 9 | `Daily Mac` runs the whole suite on a Mac (each day that `main` changed, or after a release), so that a fault on macOS isn't first seen at the release. | `v23/plan.md:87`, `v23/tickets/16-daily-mac/prd.md:3` |
| 10 | `moments` interrupts every operation that writes, at every moment (just before each file event). | `v26/plan.md:91`, `v26/tickets/03-moments/prd.md:8` |
| 11 | `moments` interrupts in four ways: the program killed, the vault moved, the file held by another program, the disk full. | `v26/plan.md:90`, `v26/tickets/03-moments/prd.md:20` |
| 12 | v26's proof from outside is a script that knows nothing of Erudition and kills the installed version at random moments, 1,000 times or more on each machine. | `v26/plan.md:13`, `v26/plan.md:95` |

A sixth question (what v25 changed on the views of a full window) was played once in each arm beforehand, to see that the
hook works. It doesn't count.

## What came out

30 sessions on 2027-01-02, 22:00 to 22:36 (UTC+8), none broken, none played twice. Medians with the range of three
sessions; characters and tokens in thousands.

| Question | Hook | Read over all turns | Plain sum | Turns | Calls | Seconds | Facts of 12 |
|---|---|---|---|---|---|---|---|
| release | no | 3,170 (3,155 to 3,556) | 728 (710 to 802) | 8 (7 to 9) | 83 (81 to 88) | 110 (103 to 122) | 11, 11, 10 |
| release | yes | 3,002 (1,723 to 3,150) | 558 (475 to 616) | 10 (8 to 10) | 87 (80 to 109) | 155 (106 to 171) | 11, 11, 11 |
| speed | no | 1,670 (939 to 1,712) | 376 (376 to 401) | 7 (5 to 7) | 43 (39 to 52) | 67 (64 to 78) | 12, 12, 12 |
| speed | yes | 1,290 (1,262 to 1,414) | 305 (303 to 357) | 7 (7 to 8) | 51 (51 to 62) | 73 (69 to 100) | 12, 12, 11 |
| machines | no | 863 (638 to 1,183) | 306 (282 to 377) | 5 (5 to 7) | 30 (29 to 35) | 56 (50 to 59) | 12, 12, 12 |
| machines | yes | 571 (330 to 621) | 199 (165 to 215) | 6 (5 to 6) | 33 (32 to 33) | 57 (54 to 67) | 12, 12, 12 |
| guard | no | 1,104 (975 to 1,745) | 430 (426 to 485) | 5 (5 to 7) | 45 (42 to 51) | 67 (66 to 70) | 11, 12, 12 |
| guard | yes | 1,310 (887 to 1,446) | 382 (334 to 425) | 7 (6 to 7) | 58 (51 to 60) | 81 (74 to 86) | 12, 12, 12 |
| faults | no | 2,790 (2,208 to 2,947) | 725 (595 to 767) | 7 (7 to 7) | 65 (65 to 69) | 95 (93 to 100) | 12, 12, 11 |
| faults | yes | 2,423 (1,810 to 2,502) | 570 (561 to 589) | 8 (7 to 8) | 69 (63 to 73) | 102 (96 to 113) | 11, 11, 12 |

| Question | Hook | Input | Cache read | Cache write | Output |
|---|---|---|---|---|---|
| release | no | 18 (14 to 20) | 1,027 (1,026 to 1,220) | 297 (292 to 327) | 14.2 (12.9 to 15.3) |
| release | yes | 20 (16 to 20) | 1,081 (598 to 1,148) | 236 (198 to 260) | 18.0 (13.5 to 20.6) |
| speed | no | 14 (10 to 14) | 571 (266 to 578) | 152 (150 to 160) | 8.5 (8.0 to 9.4) |
| speed | yes | 14 (14 to 16) | 482 (461 to 497) | 131 (129 to 148) | 9.4 (9.0 to 10.9) |
| machines | no | 12 (12 to 14) | 228 (173 to 391) | 117 (111 to 148) | 6.0 (5.7 to 7.1) |
| machines | yes | 12 (10 to 12) | 195 (108 to 214) | 83 (66 to 87) | 6.9 (6.6 to 7.3) |
| guard | no | 10 (10 to 14) | 290 (255 to 588) | 170 (168 to 191) | 8.6 (8.0 to 9.1) |
| guard | yes | 14 (12 to 14) | 456 (283 to 484) | 159 (140 to 171) | 10.1 (9.4 to 10.9) |
| faults | no | 14 (14 to 14) | 873 (685 to 957) | 294 (233 to 310) | 11.8 (11.6 to 12.5) |
| faults | yes | 16 (14 to 16) | 822 (573 to 842) | 232 (227 to 244) | 13.0 (12.5 to 13.5) |

With the hook over without it, by medians:

| Question | Read over all turns | Plain sum | Turns | Cache read | Cache write | Output | Seconds |
|---|---|---|---|---|---|---|---|
| release | 0.95 | 0.77 | 1.25 | 1.05 | 0.79 | 1.27 | 1.41 |
| speed | 0.77 | 0.81 | 1.00 | 0.84 | 0.86 | 1.11 | 1.09 |
| machines | 0.66 | 0.65 | 1.20 | 0.85 | 0.71 | 1.15 | 1.01 |
| guard | 1.19 | 0.89 | 1.40 | 1.57 | 0.93 | 1.17 | 1.20 |
| faults | 0.87 | 0.79 | 1.14 | 0.94 | 0.79 | 1.10 | 1.08 |
| **mean of the five** | **0.887** | 0.78 | 1.20 | 1.05 | 0.82 | 1.16 | 1.16 |
| ratio of the sums | 0.829 | 0.78 | 1.12 | 0.90 | 0.80 | 1.16 | 1.17 |

In all: 23.7 against 28.7 million characters over all turns, 6.1 against 7.8 million as a plain sum, 110 against 98 turns.
The outlines themselves were 0.3 million characters, 1.5 million over all turns. By the API's own count of what went in at
all turns (input, cache read and cache write) the sessions with the hook took 5% less by the mean of ratios and 12% by the
sums. The seconds were taken with other work on the Mac.

**Why the plain sum falls by 22% and the mark's number by 11%:** an outline costs a turn, and every turn carries all that was
read before. These sessions read side by side, so they have only 5 to 10 turns, and one more weighs a lot. In `guard` the
median went from 5 turns to 7, and that ate all that was saved.

### What the sessions did after an outline

The hook stepped in 110 times in 15 sessions. For the same file there followed:

| | |
|---|---|
| parts that together hold 90% of its lines or more | 69 |
| parts, less than that | 22 |
| nothing more | 13 |
| the same call again, all of it (one session, six files in two turns) | 6 |
| only a search in it | 0 |

14 of the 15 sessions also opened long specs with `offset` or `limit` from the start, past the hook and without an outline:
126 of the 236 that all 15 opened, and 56 of these were read nearly whole that way. The sessions without the hook did so for
46 of 264, none of them nearly whole.

Looked at after the fact, so no part of the mark: characters read of a file, its outline included, over the file's own.

| A long spec of | Opened through an outline | With a part at once (hook) | Whole at once (no hook) |
|---|---|---|---|
| 6,000 to 10,000 characters | 1.06 (44 files) | 0.84 (28) | 0.99 (68) |
| 10,000 to 20,000 | 1.00 (46) | 0.75 (49) | 1.00 (108) |
| over 20,000 | 0.71 (20) | 0.40 (49) | 0.99 (42) |

So up to 20,000 characters an outline saved nothing: the file was read nearly whole after it. What was saved came from
files over 20,000 and from asking for parts at once.

### The facts

| | release | speed | machines | guard | faults | All |
|---|---|---|---|---|---|---|
| without | 32 | 36 | 36 | 35 | 35 | **174 of 180** |
| with | 33 | 35 | 36 | 36 | 34 | **174 of 180** |

None was wrong. Six of the twelve missing ones are one fact, the 25 minutes of `release`, which no answer named. All the
words that the judge quoted stand in the answers. Five of its 30 verdicts were read against the answers (1, 9, 16, 28, 29:
60 facts, 5 of them missing): all held. With 97% named in both arms the facts tell only that nothing was lost by reading
less; a small difference wouldn't show.

## The two questions beside it

Watched in four real sessions (Claude Code 2.1.356, macOS). Each form was a hook of its own that writes down that it was
started, beside one without `if` that saw every Read.

| `if` | In the session's folder | Below it | Outside, under home | Outside home | `*.py`, `*.txt` |
|---|---|---|---|---|---|
| `Read(*.md)`, `Read(**/*.md)` | started | started | **started** | **started** | not started |
| `Read(//**/*.md)` | started | started | started | started, `UPPER.MD` too | not started |
| `Read(~/**/*.md)` | started | started | started | not started | not started |
| `Read(/**/*.md)` | started | not tried | not started | not started | not started |
| `Read(./*.md)` | started | not tried | not started | not started | not started |
| `Read(//<folder>/*.md)` | not started | not started | started for that folder | not started | not started |

- **Yes, it matches a file outside the session's folder:** `Read(*.md)` does, for absolute, relative and `~` paths, a hidden
  folder and a folder with a blank in its name. The documentation doesn't say so: for permission rules it ties a bare pattern
  to the folder the session is in. `Read(//**/*.md)` is the form whose documented meaning is "anywhere", so it is the one to
  build on.
- **Yes, a Read of a `*.py` starts no program** under any of these forms, inside the folder or outside.
- A link inside the folder to a note outside started `Read(//<folder>/*.md)` of the note's real place too.

## Limits of the trial

- The sessions had no shell. Real ones read much with `sed` and `cat`, which no such hook sees, so the saving there is smaller.
- Every question was asked in a fresh session that ends with its answer. In a long session a file is carried over many more
  turns, and the extra turn weighs less: this trial says nothing about those.
- Files outside `specs/` (README above all) were left alone, as the ticket has it.
- The first 14 sessions were played two at a time, the last 16 one after the other, always the one with the hook first. So
  the seconds of the two halves don't compare; what was read doesn't depend on it.
- A session had 470 seconds and not 600, since a command on this Mac ends after 500. The longest took 171.
