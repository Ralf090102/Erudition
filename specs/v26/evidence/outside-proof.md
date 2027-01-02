# v26/10: kills from outside, against 0.30.1

On the Mac this is built on (macOS 27.3, arm64, 16 GB), 2027-01-02. 0.30.1 is PyPI's wheel, in a folder of its own. Nothing was tried on Windows or Linux.

## The checks

| Check | Result |
|---|---|
| 1, a thousand kills | three runs, 2,934 kills, 158 faults told. They are four faults that tickets 04 to 06 have, one that no ticket has, two small ones, and the script's own, all below |
| 2, its eyes | `env -u CLAUDE_CONFIG_DIR uv run pytest -q -n 2 tests/test_random_kills.py`: 56 passed in 9.32 s. 27 wrong results are each named by their own point, and a well vault gives none. With eyes that see nothing 31 of the first 32 were red |
| 3, the same seed | the 2,000 planned calls of seed 7 are the same in two runs, those of seed 8 are others. Two real runs of seed 5 made the same 45 calls in the same order and found the same fault (play 17) |
| 4, what the kills met | 64 to 67 % met a program that still had something to write. The lowest kind: 43 % (a session's end) in seed 26, 47 % and 57 % (the account's Stop) in the others |
| 5, nothing stays | 30 kills of a start or a session's end, 20 of them while up to 3 programs ran outside the hook's own group: `ps -E` right after showed none with the run's word, in all 30. More below |
| 6, a stranger | `grep -nE "import erudition\|from erudition\|erudition/" scripts/random_kills.py` finds one line, which names files in the vault's own `.erudition/`. A test holds its imports to Python's own library and runs it with `-I` from the disk's root |
| 7, each release | the table at the end |

`tests/test_code_rules.py`: 51 pass. `stalls` with seeds 1, 2 and 3: 55 pass each; the 56th test came later and waits for nothing.

## The three runs

`python3 -I random_kills.py --program <0.30.1> --seed <n> --kills 1000`, one at a time, while other agents built and tested. 1,500 notes, 400 first calls each.

| Seed | Time | Load of the Mac (10 cores) | Kills | Met a write | Faults told |
|---|---|---|---|---|---|
| 26 | 28.3 min | 14.7 before, 10.1 after | 944 | 608 | 108 |
| 27 | 27.3 min | 12.6, 15.3 | 990 | 651 | 29 |
| 28, `--same-day` | 24.7 min | 23.0, 9.6 | 1,000 | 666 | 21 |

The script changed between them. Seed 26 told a fault again for each call that it held up. Seeds 26 and 27 took a call that had nothing to work on for a kill: `--kills` now counts kills alone. The last state of the script played only the 100 kills in the table at the end: after seed 28 only the digest's "1 unchanged" and the wait for a nameless lock changed.

## The faults of 0.30.1

"Play" is the number of the call in `plays.jsonl`. The same seed plays the same calls, but the instant of a kill is never quite the same, so a fault may need more than one try.

| Fault | Where | Ticket |
|---|---|---|
| A memory's file is there without its line in the index, also after it is saved again | 13 in seed 26 (155, 163, …), 16 in 27 (60, 95, 124, …), 14 in 28 (129, 131, 202, …) | 04 |
| A discarded draft waits again | seed 27, play 830: the discard (834) ended after 33 ms, before its answer. The draft was gone from the note, and the next digest (839) wrote it again. Seed 28, play 309 | 05, point 1 |
| `digest: already running` while none runs: `.erudition/digest.lock` is empty | seed 26 from play 271 on, 78 times; seed 27 plays 252, 573, 634, 689, 986; seed 28 plays 187, 455 | 05, point 6 |
| `.git/index.lock` stays. The sync stands still, and twice a merge was cut off half-way | seed 27 after 75, 350, 475; seed 28 after 550 | 06, points 4 and 5 |
| **A lock on a branch stays** | seed 26 after 500: `.git/refs/remotes/origin/main.lock` | **none** |
| `.git/AUTO_MERGE.lock`, `.git/objects/maintenance.lock` stay | seed 27 after 350; seed 28 after 975 | none, small |
| A Log line waits 10 s and is refused, since `log.lock` is empty. It passes once the lock is 30 s old | seed 26 plays 208, 376, 892. In 27 and 28 five refused calls passed when made again | none, in the backlog |

### The one that no ticket has

Git locks more than its index. A kill while it moves a branch leaves one of these:

- `.git/refs/remotes/origin/main.lock` (a fetch or push)
- `.git/refs/heads/main.lock`, `.git/HEAD.lock` (a commit or merge)

The rule for a lock that was left (D22) is for `index.lock` alone, so these stay for ever. Tried by hand on 0.30.1, with a lock two hours old:

- each Stop says `git fetch failed: cannot lock ref …` or `git commit failed: cannot lock ref 'HEAD' …`;
- a session's start says nothing, and `erudition doctor` reports nothing;
- with the first, the other machine's notes never come and nothing is pushed; with the other two nothing is committed.

It came from real kills twice: once in seed 26, and once in 452 kills of starts and Stops alone (a Stop ended after 0.54 s). To play it again: `touch .git/refs/remotes/origin/main.lock` in a synced vault, push a note from the other clone, then run a session's start and two Stops.

`AUTO_MERGE.lock` stops nothing: the sync goes on beside it. What `maintenance.lock` does was not tried; git's own tidying is presumably skipped while it lies there.

## The script's own faults

Each is cured. The test for the digest was red first; the one for refusals was written with its cure, and a variant broken on purpose shows that it holds.

- A refused call was told at once, also when it passes a little later. It is now made again for up to 45 s, and only one that still fails is a fault.
- A memory whose second saving was refused counted as answered, so seed 26 told three of them as lost.
- Nine notes of the other machine were told as lost (seed 26), which only followed from the branch's lock. Locks are now told first and taken away, then the rest is looked at.
- A digest that says "1 unchanged" counted as refused (seed 28, play 8).
- Git's tidying after the script's own commits was taken for a lock that was left.

## Its teeth

Twelve variants of the script, each broken on purpose in one place: every one was red in the test meant for it. Among them: it ends programs with any run's word, with the beginning of its word, or itself; it misses one in a session of its own; the seed isn't used; a discarded draft may wait; a refusal is no fault.

The stand-ins for the kill are Python programs, since macOS hides the environment of its own `/bin/sleep`.

## Nothing outside its folder

- `~/.config/erudition`, `~/.local/bin`, `~/.local/share/erudition`, both accounts' settings and `~/.gitconfig`: 6,297 lines of names, sizes and times, the same before and after each of the three runs.
- The list of running programs proves nothing on a Mac where others start and end all the time. Instead three programs were held during the last run: one without a word, one with another run's word, and an Erudition server. All three lived when it was over.
- Ended by hand in the middle: it says `stopped by hand; nothing that it started runs any more`, ends with 2, and no program has its word.

## What it doesn't show

- The commit lines of a digest, the mirror of the memories and the stamps of who touched a note aren't looked at.
- The other machine is played by git alone and never decides a draft. With `--same-day` 68 of 150 merges had the Daily changed on both sides, but only 4 came after a decision. That none was wrong says nothing about ticket 07.
- Windows has a branch in the script that has never run.

## Each release (check 7)

`python3 -I scripts/random_kills.py --wheel dist/erudition_mcp-<version>-py3-none-any.whl --seed <n>`, with `--same-day` from 0.32.0 on.

| Version | Seed | Kills | Result |
|---|---|---|---|
| 0.30.1, to try the command, from `/` | 29 | 100 | ends with 1 after 2.7 minutes: 59 met a write, 2 faults (`digest: already running`, plays 50 and 71), which 05 has |
