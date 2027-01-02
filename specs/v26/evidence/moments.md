# What the tool finds

Ticket 03. Played on 2027-01-02 on the Mac (10 cores, 16 GB, macOS 27.3, Python 3.15.2, git of Xcode), on the ticket's branch, whose `erudition/` was 0.30.0's, and for the last run 0.30.1's. Each play runs in a made-up home and vault. The numbers of the checks are those of `tickets/03-moments/eval.md`.

## 1. Six operations at every moment

`uv run pytest tests/test_moments.py --moments all -n 3 --dist=loadgroup`: green, with what `KNOWN` names. 188 plays. "Left out" are moments that can't differ from one that is played: nothing on the disk changed since the kill before it, the file to hold isn't there, or no byte is written after it.

| Operation | Killed | Moved | Held | Full | Plays | Left out |
|---|---|---|---|---|---|---|
| discard a draft | 14 | 13 | 4 | 6 | 37 | 19 |
| approve a draft | 14 | 13 | 4 | 6 | 37 | 19 |
| a Stop with a remote | 26 | 18 | 5 | 8 | 57 | 28 |
| append a Log line | 7 | 7 | 2 | 3 | 19 | 11 |
| append a Log line with an id | 7 | 7 | 2 | 3 | 19 | 11 |
| write a note | 7 | 7 | 2 | 3 | 19 | 11 |

What is wrong in Erudition today, all of it in `KNOWN` with the ticket that cures it:

| Fault | Where | Ticket |
|---|---|---|
| A discarded draft comes back when its session goes on | killed at 5, 7, 8 and in the half of 6; moved at 5 to 8; held at 8; full at 6 and 7 | 05 |
| A Log line without an id is there twice after the same call again | killed at 5, 7 and before the answer | 04 |
| git's `index.lock` stays and every later sync fails | git ended in the middle of `add` or `commit` | 06 |
| A view's temp file is taken for a note by lint until the next Stop | at the rename of `Dashboard.md`, in all four ways | 04 |

The trial named the events 5 to 9 for the discarded draft. 5 to 8 are found here. At its event 9 the state is already written and only the verdict is missing, which D24 puts below the bar: `verdicts.jsonl` is compared in no play of these two operations (`apart`), so a verdict counted twice would not be seen either.

## 2. Each kind of fault is found by its rule

`uv run pytest tests/test_moments.py` plays the operations of `tests/operations/broken.py`: seven wrong ones, each found by its rule and by no other, and only at the moments that the test names. The right one is found right. git ("File too large") and SQLite ("disk I/O error") fail by themselves on the full disk.

With a rule switched off, that rule's test is red and the other seven stay green:

| Off | Red | Off | Red |
|---|---|---|---|
| R1 | writes in place | R5 | leaves a temp file |
| R2 | changes a second note | R6 | makes the vault |
| R3 | says so too early | R7 | tells the account |
| R4 | counts twice | | |

On Linux the same tests of git and SQLite are green (the `test` jobs of run 53246893853 with Python 3.15).

**The full disk on Windows** is a stand-in, since that system sets no largest size for a process's files: Python's own writes are refused, and what git and SQLite open isn't played. It began one file late, which GitHub's first run of all moments showed (`discard a draft/full` at the wrong event). `test_the_stand_in_for_a_full_disk_refuses_what_a_full_disk_refuses` was red for all five operations and holds it now, on each system. Over the six real operations the stand-in and the system's own full disk broke the same rules on the same files in all 21 plays that both have (on the Mac).

**What is random is masked whole.** GitHub's Linux was red once because ten digits of a key's hash read as a time. Hashes, tokens and ids are now masked by their form, before times and numbers are. A line's `^id` stays as it is, since it says which line it is: before, one of twelve digits was masked by half, so two lines could look the same.

## 3. Half a file

"writes in place" has one event. The kill before it and the kill after it find nothing, and `killed/1+half` finds R1.

## 4. Nothing that writes is forgotten

| What was done | What is red |
|---|---|
| A new function with `Path.write_text` at the end of `verdicts.py` | `R12 verdicts.py:95: scribble writes, and no operation in tests/operations/ plays it` |
| An entry in `NOT_PLAYED` whose function is gone | R12, by the entry (a test on a made-up package) |
| The line of `server.py _write_keeping_newline` taken out of `notes.seen` | `R12 server.py:385: _write_keeping_newline writes, and no operation …`, and the play of "write a note" says `new ['server.py _write_keeping_newline']` |
| `drafts.seen` removed | the area `drafts` has no list, by name |
| `drafts.py` removed | the list `drafts.seen` has no area, by name |
| No area in the folder | that no area was found |
| 0.30.1 merged, with new writing functions in `threads.py` | `_filter_saved`, `_keep_dealt` and `_replace_within` by name and line, and the entry `threads.py _replace`, which is gone. 06 plays them (its item 10) |

The red answer for the missing line is the same with one worker, with three, and in the first of two parts (the second part has nothing to say). All 188 plays give the same with one worker, with three, and in two parts as CI cuts them, but for the cut gits below. Four workers weren't tried: this Mac is held to three.

## 5. One moment alone

`uv run pytest tests/test_moments.py --moment "discard a draft/killed/7"` finds the same as the whole run (R4, the draft is back in the Daily and in the digest's state) in 1.5, 1.3 and 1.3 s. At a time when other projects took the whole processor it was 3.1 to 3.2 s. A known fault is red here too, since nothing is passed over when one moment is asked for.

## 6. Twenty runs in a row

All twenty are green, and so was the last run on 0.30.1. Of 188 plays, 183 gave the same in every run, moment for moment. The other five are git's `add` and `commit` of the Stop, ended at a share of the time that they took:

| Play | `index.lock` was left in |
|---|---|
| `git add` at 50 % | 9 of 20 runs |
| `git add` at 75 % | 3 |
| `git commit` at 25 % | 1 |
| `git commit` at 50 % | 9 |
| `git commit` at 75 % | 3 |

The ticket cuts a git by its time, and a git of some milliseconds isn't at the same place each time. So the check is **met for what is green or red, and not met moment for moment for these five**. It doesn't make a run red: `KNOWN` has the lock with `always=False`. Once 06 removes a left lock, both results are the same.

The machine was between a load of 7 and one of 50 on ten cores. An earlier run was red once, by a fault of the tool: the answer of a step that ended between two looks was lost. It is held by `test_an_answer_that_comes_as_the_step_ends_is_heard`.

GitHub's Windows left no lock at first. There the `git` on PATH only starts the real one, which went on when the tool ended the first; since the tool ends both, `index.lock` stays as on the Mac (`git add` at 50 and 75 %, `git commit` at 75 %), and the entry in `KNOWN` holds for all three systems. An entry is now called gone only by a run that played every moment of its way, and one with `always=False` by none.

Five runs each on GitHub's Linux and Windows are still to be done (see `moments-cost.md`).

## 9. This machine stays as it is

A fixture of `tests/test_moments.py` compares, in each run and each worker, the sizes and times of the files that Erudition, its installs or git could write in the real home, before the first play and after the last. It held in every run above. Besides, a write outside the play's folder is refused and red ("outside"), which "writes outside" proves.

## What a play may take

The Mac ran out of memory in the night before, by another run on it. Since then a step is ended and told when it holds more than 1 GB, goes on for 20 seconds, or uses 60 seconds of the processor. The last limit is the system's, so it holds even when nobody waits for the step any more.
