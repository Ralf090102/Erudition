# Does an outline in place of a long file pay for its extra turn? (v27/09, check 6)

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
