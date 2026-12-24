# v21/04 story-reads: the numbers

Measured 2026-12-23 and, after the first review's fixes, 2026-12-24, on macOS. Before is `v21/02-changes` (04757fa), "first" is this ticket's branch as it was first reviewed (a458b5e), "now" is the branch with the fixes. Only numbers left the transcripts.

## Real sessions (eval 5)

Every session of this repo that one work account has on this machine: 57, not the 60 the ticket names. No subagents. Each was read by the old and by the new code. "A session" is the mean over the 57, and nothing is cut to the page's 300 events or 200 commands.

The sessions have grown since the first count, so the first three columns count what stood in them on 2026-12-23 at 14:28 UTC, and the last two what stands in them on 2026-12-24.

| A session | Before | First | Now | Before, 12-24 | Now, 12-24 |
|---|---|---|---|---|---|
| `.md` reads in Story | 1.4 | 12.9 | 11.7 | 1.4 (median 0) | 12.3 (median 2) |
| of them only searched | 0 | 5.1 | 4.5 | 0 | 4.7 |
| of them notes of the vault | | | | 1.4 | 1.4 |
| of them files outside it | | | | 0 | 10.9 |
| different files | | | | 1.1 | 5.9 |
| commands shown | 61.1 | 38.9 | 38.6 | 63.9 (median 11, most 704) | 40.7 (median 8, most 503) |
| routine commands behind the button | 0 | 22.2 | 22.5 | 0 | 23.2 (median 4) |

- The targets were 7 or more reads and under 40 commands. Reads: met. Commands: met on the sessions the target was first held to (38.6), and missed by little on today's longer ones (40.7). The share that stays, 64%, says more than either: the plan's own count was 95 commands a session.
- The fixes took a tenth of the reads away: those whose file may not have been there, whose errors the command hid, or whose folder it doesn't spell out.
- What stays: tests and scripts (`python3`, `uv run`, `env …`), a file written by a redirect, commits and pushes, `gh`, `rm`. Three commands in all can't be read and are shown.
- The numbers are what the personal account sees. Of today's 12.3 reads, 9.7 are of a vault note, a file in a folder the session was in, or one in the account's config folder: about what the work account sees itself. The lock wasn't read for this, so the exact number isn't known.
- The names an account reads (3,645 commands): no word outside the lists.

### Routine commands read by hand (first count)

- 50 at random, of which one came up twice: none changed anything outside the folder it worked in. 47 only looked; one fetched, one switched the branch, one made a branch.
- A random sample hardly meets the programs that write, so each `mkdir`, `cp`, `mv`, `git add`, `merge`, `checkout` and `worktree add` among the 1,284 was read too. The folders made and files copied lie in the repo, a worktree of it, the session's temp folder, or the other folder that session was working in. `git worktree add` makes its folder beside the repo, as the ticket's list allows. None deleted or overwrote work that could be told from the command.

## Reading a transcript of 50 MB (eval 6)

Built in a test's temp folder: prompts, notes read, files read, and shell commands from the ticket's table, each reading one more `.md`. Nine rounds, old and new code in turns, each in a process of its own; processor time, medians.

| | Calls | Before | Now | |
|---|---|---|---|---|
| Results as long as real ones | 1,089 | 0.391 s | 0.390 s | 1.00 times |
| Short results, so more commands | 5,036 | 0.815 s | 0.736 s | 0.90 times |

Other work ran on the machine, so only the ratios count: in the first count they were 1.04 and 1.05.

What only the Story asks (is the command routine, which files did it surely read) is worked out when a thread's Story is first asked for, and kept. So reading a transcript takes what it took, and a thread's first Story longer (the two built ones under "First" are from the first count):

| | Before | First | Now |
|---|---|---|---|
| All 57 sessions read (248 MB) | 2.64 s | 2.67 s | 2.69 s |
| The first Story of all 57, once they are read | 0.01 s | 0.02 s | 0.84 s |
| The session with the most commands (704): read | 0.56 s | 0.57 s | 0.59 s |
| Its first Story | 0.002 s | 0.002 s | 0.20 s |
| The built 50 MB with 1,089 calls: first Story | 0.008 s | 0.026 s | 0.27 s |
| The built 50 MB with 5,036 calls: first Story | 0.037 s | 0.135 s | 0.72 s |

A second Story of the same thread asks only what came in since. To answer later, the server keeps the text of the commands and the results of those that name a file: 12 MB of those 248 MB, at most 3.5 MB for one session.

## The third round (2026-12-24)

Before is the branch as the round found it (fe7e64a), now is the branch with its fixes.

### The same sessions, row by row

What the personal account is told of the 57 sessions, up to 07:00 UTC on 2026-12-24, by the old and the new code. No link was followed and no folder looked at. What the disk would say of `git show` (is the folder it ran in the repo's top?) was tried both ways.

| | Rows | Different, if it is the top | Different, if it isn't |
|---|---|---|---|
| Story | 5,198 | 0 | 20 |
| What fills it | 2,019 | 0 | 0 |
| How it got here | 4,959 | 0 | 16 |

All 20 are a `git show <revision>:<file>` in the folder the session began in, and that folder is the repo's top: nothing differs on the page. In a folder below the top the file is now told by its name alone. Every other name in these sessions was absolute, or relative to the folder its call ran in.

Eval 5 up to 2026-12-23 14:28 UTC is what it was: 11.7 `.md` reads a session, 4.5 of them only searched, 38.6 commands shown.

### What reading costs

In instructions, which don't depend on what else the machine does (macOS counts them), starting Python taken off. The mean of two runs, which differed by at most 0.5%; the old code read the 17 MB once.

| | Before the ticket | Before the round | Now |
|---|---|---|---|
| 50 MB, 1,100 calls | 9,106 million | 9,039 million | 9,051 million |
| 17 MB, 20,000 commands | 18,277 million | 15,122 million | 15,614 million |
