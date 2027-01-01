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
