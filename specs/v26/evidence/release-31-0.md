# v26: 0.31.0 before its release

Tickets 04 and 05, and 10, which only tests. On the Mac this is built on (macOS 27.3, arm64, 16 GB) and on GitHub's machines, 2027-01-02. The times of the Mac are its own (UTC+8).

## The checks

| Check | On | Result |
|---|---|---|
| each ticket's own | 04, 05, 10 | [notes](notes.md), [drafts](drafts.md), [outside-proof](outside-proof.md); each passed its second critic |
| every moment of every operation, on the Mac | f5810838 | 63 operations, 3,168 plays: green but for what `KNOWN` names |
| the same on GitHub's Linux and Windows | the release's pull request | see "The release" |
| tests of the changed modules on the Mac | f5810838 | 1,918 pass |
| the new tests with pauses (`stalls`) | f5810838 | three seeds, 38 pass with each |
| `pytest -m speed -n 0` on the Mac | f5810838 | 393 pass |
| a fresh reviewer of the whole diff | f5810838 | nothing in `erudition/` blocks; points below |
| a fresh look at the cures | 504e641e | "don't release yet": two points, both cured, below |
| the changed modules after the last cures | c45c75dc | 596 pass |
| every page check on the Mac | 504e641e | 755 of 755, in three parts side by side, 32 minutes |
| the screenshots | 504e641e | 24 views looked at, day and night, wide and narrow |
| every saved walk | c45c75dc | 311 of 311 as they should be, in two parts, 8 minutes |
| a random walk | | none: no view changed |
| 1,000 kills of the wheel | 504e641e | six faults of one kind, the script's own, below |

504e641e and c45c75dc differ in what an error of the search index becomes, in tests and in texts. So the wheel's kills and the page checks weren't made again.

## What the hooks cost

`scripts/hook_speed.py --beside`, 0.31.0's wheel beside the installed 0.30.0, 80 in turns, 1,500 notes, on a quiet Mac (load 2.3). The limit is 5 % or 10 ms, whichever is more.

| Hook | 0.31.0 | 0.30.0 | Difference |
|---|---|---|---|
| start | 322 ms | 325 ms | −3.2 ms |
| message | 72 ms | 76 ms | −2.7 ms |
| Stop, nothing to do | 237 ms | 241 ms | −3.4 ms |
| Stop with a note | 385 ms | 388 ms | −2.2 ms |
| git-guard | 27 ms | 30 ms | −3.4 ms |

The difference is the middle of the rounds' own differences, so it isn't that of the two columns.

## What the runs found

| Found by | What | What became of it |
|---|---|---|
| the release's reviewer | an index damaged in another way than the known ones still made a write raise after the note was written | cured: whatever SQLite raises is a warning there, and a rebuild makes a damaged index anew. Two texts and the digest's "Nothing to digest" too |
| the fresh look at it | a memory's delete raised with an index whose error Python can't read, and so did a search and a project's page | cured in all four places, each test red before |
| the same | a test of `random_kills.py` counted programs as Windows can't | the count is gone; two connections prove what it was there for |
| the same | a damaged index that raises no error is filled again (3 of 5,400 random damages) | backlog |
| CI's first run | two tests of `random_kills.py` had never run on Linux, both with races of their own; one of `what_to_test` compared a sentence that depends on how many operations there are | cured |
| CI's second run | a `git push` that is ended takes the remote's side with it where that is a folder on the same disk, and its lock stays there | as 0.30.1. Named in `KNOWN`; ticket 06 decides |
| the 1,000 kills (seed 3100) | plays 200, 243, 245, 360, 550 and 564: a digest says "1 waiting for git" and writes nothing | as it should be: a Stop or a start had been killed in its merge right before, so git isn't at rest, and the next Stop ended the wait each time. The script asks the digest again and never makes that Stop. Ticket 06 changes the script |

## The release

- #270, merged at c45c75dc (48 checks passed, 1 skipped, none red), as 7a2894f3. Main's last `Speed` before it, on e862c7f2: green.
- The Release run 53321169754 on 7a2894f3: "releasing 0.31.0", green; on PyPI, and the tag `v0.31.0` is on the same commit.
- Pinned from the work account on 2027-01-03, 00:01. Installing is the user's.
- `Daily Mac` on `v0.31.0`: run 53321394038, read by a task at 01:22.
