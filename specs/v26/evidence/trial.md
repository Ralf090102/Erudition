# What interruptions do to 0.30.0

Played on 2027-01-01 on the Mac, on `main` at f1559d10, in made-up vaults and homes. The scripts were thrown away; ticket 03 builds the tool that stays.

## Every moment of six operations

A moment is one event that Python tells an audit hook before it happens: a file made or emptied, renamed, removed or cut, a folder made or removed, a program started, a database opened. The operation ran in a process of its own up to that event. There the process ended without a word (`os._exit`), or the vault was moved, or the file was refused from then on. Then the same operation ran again, and the vault was compared with one that nobody had interrupted.

| Operation | Moments | Killed | Vault moved | File held |
|---|---|---|---|---|
| a log line | 8 | no fault | never made again | not judged |
| a new note | 8 | no fault | never made again | not judged |
| a draft discarded | 15 | 8 moments with a fault | never made again | not judged |
| a draft approved | 15 | 8 moments with a fault | never made again | not judged |
| Stop, without git | 10 | no fault | never made again | not judged |
| a memory saved | – | didn't run: the vault asked for `sessions` | – | – |

- **Discarded and approved:** killed at events 5 to 9 the digest's state still says "pending" and no verdict is kept; at 10 to 12 only the verdict is missing. Done again, the tool says that there is no such draft, and nothing changes.
- **Held files weren't judged:** the stand-in also refused to remove temp files that no longer existed, so its results mean nothing. The tool has to refuse only what is there.
- **Cost:** 0.7 s for each kill or move, nearly all of it the start of Python, and 3 s for a held file, since writers wait for it.

## Does a discarded draft come back?

A session was drafted, its draft left the Daily in one of three ways, and the digest ran again.

| How the draft went | The digest's state | The session is over | The session went on |
|---|---|---|---|
| discarded | discarded | stays away | stays away |
| discarded, killed after the note was written | pending | stays away | **waits again** |
| the line deleted by hand | pending | stays away | **waits again** |

## Two machines decide, then merge

Real repos with `Daily/** merge=union`, each case merged in both orders, with and without a section behind the drafts (the same result, so it is left out here). `a`, `b`, `c` are drafts, `X` is `a` with an edited text, `m` a line logged by hand. The result is what `logline.put_right` makes of the merged note, so what 0.30.0 shows.

| Here | There | The Log after it | Waiting after it | It should be |
|---|---|---|---|---|
| `a` and `b` approved | a new draft `c` | `a b c` | – | Log `a b`, waiting `c` |
| `a` and `b` approved | `m` logged | `m` | `a b` | Log `a b m` |
| `a` discarded | a new draft `b` | – | `a b` | waiting `b` |
| `a` and `b` approved | `a` discarded | `a`; or nothing | `b`; or `a b` | Log `a b` |
| `a` approved | `a` edited | `a X` or `X a` | – | Log `X` |
| `a` discarded | `b` approved | `b` | `a` | Log `b` |

"Or" stands between the two orders of the merge. Every row is wrong in at least one order.

## A rule for merged Dailies, played as a model

`python merges_model.py <rule> <histories> <seed>` ([merges_model.py](merges_model.py)), Python alone, no git. One draft, two machines and a remote. Each machine drafts, renews, approves, edits, discards, rewords and deletes at random, also on what a merge left that nobody had put right. Git's part is played by chance from what the trial above saw it do: merged line by line, both sides kept, or a waiting line that lands in the Log. Then both sync until nothing moves, and the draft has to stand where the decisions put it.

| Rule | Histories | Wrong |
|---|---|---|
| `table`: each merge judged by its own two sides and base (the plan's first rule) | 100,000 | 2,208 |
| `lines`: what a line should be, along the Daily's commits (the rule of ticket 07) | 1,500,000, six seeds | 30 |

The shortest of the wrong ones was read for each of the six seeds, and all six are one case: a merge put an undecided draft twice into the Log, with two texts, and a person removed one copy before anything was put right. The rule takes the other copy for approved, which ticket 07 says is as meant. The other 24 weren't read. While it was played the rule was changed once (other words for a waiting line are no decision) and the expectation five times, each time after reading the history: an edit that gave way to a later one and whose winner was then deleted doesn't come back.

What the model leaves out: more than one line, git's real placing of lines, a kill, an older version on one machine. Ticket 07's checks play those with real git.

## A disk that is full

On the Mac, in a process whose largest file may have 0 bytes (`RLIMIT_FSIZE`), Python, git and SQLite all fail at the write itself, while files can still be made, renamed and folders made:

| What | What it says |
|---|---|
| `Path.write_text`, `shutil.copyfile` | `OSError` 27, and an empty file stays |
| a rename, a new folder | works |
| SQLite's commit | `disk I/O error` |
| `git add`, with the signal ignored | 128, `unable to write loose object file: File too large`, no lock left |
| `git add` as Python starts it | ended by signal 25, `index.lock` left |

Python gives a program that it starts the signal's default back, so the tool has to keep it ignored. What the play prints has to go through a pipe, since a file as its output is refused too. The error's number is 27 and not 28; nothing in `erudition/` asks for either.
