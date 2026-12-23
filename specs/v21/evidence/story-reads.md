# v21/04 story-reads: the numbers

Measured 2026-12-23 on macOS. Before is `v21/02-changes` (04757fa), after is this ticket's branch. Only numbers left the transcripts.

## Real sessions (eval 5)

Every session of this repo that one work account has on this machine: 57, not the 60 the ticket names. No subagents. Each was read by the old and by the new code. "A session" is the mean over the 57, and nothing is cut to the page's 300 events or 200 commands.

| | Before | After |
|---|---|---|
| `.md` reads in Story, a session | 1.4 (median 0) | 12.9 (median 2) |
| of them notes of the vault | 1.4 | 1.4 |
| of them files outside it | 0 | 11.5 |
| of them only searched | 0 | 5.1 |
| different files, a session | 1.1 | 6.0 |
| commands shown, a session | 61.1 (median 11, most 704) | 38.9 (median 8, most 503) |
| routine commands behind the button, a session | 0 | 22.2 (median 4) |

- The targets were 7 or more reads and under 40 commands: both met, the second by little. The plan's own count was 95 commands a session. Today's sessions have 61, so the share that stays, 64%, says more than the 38.9.
- What stays: tests and scripts (`python3`, `uv run`, `env …`), a file written by a redirect, commits and pushes, `gh`, `rm`. Six commands in all couldn't be read and are shown.
- The after column is what the personal account sees. Of the 12.9 reads, 10.1 are of a vault note, a file in a folder the session was in, or one in the account's config folder: about what the work account sees itself. The lock wasn't read for this, so the exact number isn't known.
- The names an account reads (3,481 commands): no word outside the lists.

### Routine commands read by hand

- 50 at random, of which one came up twice: none changed anything outside the folder it worked in. 47 only looked; one fetched, one switched the branch, one made a branch.
- A random sample hardly meets the programs that write, so each `mkdir`, `cp`, `mv`, `git add`, `merge`, `checkout` and `worktree add` among the 1,284 was read too. The folders made and files copied lie in the repo, a worktree of it, the session's temp folder, or the other folder that session was working in. `git worktree add` makes its folder beside the repo, as the ticket's list allows. None deleted or overwrote work that could be told from the command.

## Reading a transcript of 50 MB (eval 6)

Built in a test's temp folder: prompts, notes read, files read, and shell commands from the ticket's table, each reading one more `.md`. Nine rounds, old and new code in turns, each in a process of its own; processor time, medians.

| | Calls | Before | After | |
|---|---|---|---|---|
| Results as long as real ones | 1,089 | 0.512 s | 0.531 s | 1.04 times |
| Short results, so more commands | 5,036 | 1.309 s | 1.371 s | 1.05 times |

Making the Story's events of the record went from 10 to 26 ms, and from 51 to 135 ms with 5,036 calls: each file read is looked up once for where it lies. A thread that grows is read on from where the last look ended.
