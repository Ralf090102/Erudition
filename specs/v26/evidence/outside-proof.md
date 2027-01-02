# v26/10: kills from outside, against 0.30.1

On the Mac this is built on (macOS 27.3, arm64, 16 GB), 2027-01-02. 0.30.1 is PyPI's wheel, in a folder of its own. Nothing was tried on Windows or Linux.

## The checks

| Check | Result |
|---|---|
| 1, a thousand kills | seed 32 with the script as the second critic read it but for one line (below): 1,000 kills, 26 faults told, 24 of them Erudition's. Before that three runs of the script's first state, 2,934 kills. Together they found four faults that tickets 04 to 06 have, one that no ticket had (now 06), two small ones, and the script's own, all below |
| 2, its eyes | `env -u CLAUDE_CONFIG_DIR uv run pytest -q -n 3 tests/test_random_kills.py`: 122 passed in 76 s. 32 wrong results are each named by their own point, and a well vault gives none |
| 3, the same seed | the 2,000 planned calls of seed 7 are the same in two runs, those of seed 8 are others. Two real runs of seed 5 made the same 45 calls in the same order and found the same fault (play 17) |
| 4, what the kills met | 60 % of the kills of the long run came while the program still had something to write, 64 to 67 % in the three before; what that means is below. The lowest kinds of the long run: text replaced 29 %, text added 33 % and 37 %. Their last write comes after 21 ms as before, but the answer after 40 ms instead of 22, so more kills fall behind the write. The script's old state measures the same on this installation; why it answers later wasn't looked for |
| 5, nothing stays | 30 kills of a start or a session's end, 20 of them while up to 3 programs ran outside the hook's own group: `ps -E` right after showed none with the run's word, in all 30. More below |
| 6, a stranger | `grep -nE "import erudition\|from erudition\|erudition/" scripts/random_kills.py` finds one line, which names files in the vault's own `.erudition/`. A test holds its imports to Python's own library and runs it with `-I` from the disk's root |
| 7, each release | the table at the end |

`tests/test_code_rules.py`: 51 pass. `stalls` with seeds 1, 2 and 3: 104 pass each (the 105th is the second case of a test that was there).

## What a first critic found, and the cures

A fresh critic read the first state (67d0b878): safety, the word, the paths and the basic eyes held, and one point blocked. A copy of 0.30.1 that answers "1 updated" and keeps the draft's old text ended with "no fault", since the next decision took whatever text it found.

| Broken copy of 0.30.1 | Seed | Now |
|---|---|---|
| keeps the old text of a renewed draft | 835, 6 kills, `--first 1` | "in part" 4 times: three among the first calls, and play 4, told before the approve (play 6) that covered it up |
| the same, but only for what the kills' own calls draft | 835, 6 kills, `--first 4`; 1507, 8 kills, `--first 2` | "in part", once each: plays 4 and 1 |
| a session's end drafts nothing | 31, 5 kills, `--first 1` | "lost", and "in part" for the renewal |
| none: 0.30.1 as it is | 31, 100 kills, `--first 5` | only `digest: already running` (play 28), which 05 has |

### Where the script takes what it finds as the new truth

| Place | Before | Now |
|---|---|---|
| a decision takes the waiting text | the fault of above | the note is held against the answers first. If it isn't as they said, a whole look follows on the spot. What is still wrong after its Stop is told; what is right again by then is no fault, but counted, and named in `plays.jsonl`, whatever else the look tells |
| a decision finds no waiting draft | digested again in silence | only for a draft that nobody answered for, and that digest's answer counts too |
| a digest renews a waiting draft | the old text was forgotten | held first; until the answer the old text or a newer one may stand, nothing else |
| a decision that was cut off, and the draft still waits | any text would do | it keeps the text that it had |
| what a look has seen of a renewed draft | any of its texts, each time | the seen one stays, or a newer one comes |
| a pin | the version in the file was added to what may be there | held first, and told or named in the same way. A `pins.toml` that is gone or cut short is told too |
| the vault at the start | whatever bootstrap and the first Stops left | each file has to be what the script wrote |
| a look whose first try met a lock of git's | what else was wrong then, and not after the mending, was dropped | still no fault, but counted, and written to `plays.jsonl` |
| the last look | could be one that pulls nothing, so the other machine's newest notes were never demanded | always pulls |
| what the other clone has, and nobody answered for | settled after both looks | settled in between, and the files of both clones are compared |
| an answer that lay in the pipe when the kill came | "not answered" | counts as an answer |
| a replaced row | none: the program refuses when the old text is gone, and "neither" is told after a kill | as it was |
| a memory that is saved again | one that was refused first and answered when it was asked again was saved once more at the look, which put its missing index line right before anybody looked | only one that nobody answered for is saved again. All its parts are looked at afterwards |
| what doctor says at the start | taken as known | as it was, but printed |
| a fault that was told | its thing or file is left out from then on | as it was: the run is red already |

With the renewals came a fault of the script's own: it dated transcripts in whole seconds, so a session that went on within the same second was "1 unchanged" for Erudition. Now in milliseconds, as Claude Code does.

### What "still had something to write" means

It follows `eval.md`: the kill came before half of the kind's first runs had changed their last file. It doesn't mean that a write was going on at that instant. The critic timed each kind five times, weighted by how often it comes:

| When the kill falls | Share |
|---|---|
| before the first change that can still be seen afterwards | about 46 %, at most |
| between the first change and the last | about 23 % |
| after the last | about 31 % |

## What the second critic found, and the cures

It read 516d4a1c: **pass**. All seven points of the first one are cured, after 14 runs of broken copies and of 0.30.1 itself. Four small gaps were closed after it. The tests of the first three were red before. The code of the fourth was right, so its tests are shown by breaks alone:

- **What was wrong before a look and right after it** was counted without a name, and not at all when the look told something else. A look now keeps what is wrong with any draft or the pin before it writes anything, beside what a call saw, and names in `plays.jsonl` what it doesn't tell (`right_after_a_look`).
- **An answered memory** stayed on the list to be saved again (above). Also, "Written: …; not indexed: …" counted as answered. The pattern now takes the words of 0.30.1 and those that D19 gives a second saving, "(it was there already)".
- **A commit that only waits for its push** was met about once in 1,000 kills. Every other look now commits by plain git before its Stop what the calls left. It doesn't while a lock or a merge is open, and it leaves out files that nobody knows, since those are the Stop's to see to. A copy of 0.30.1 whose Stop pushes only when it has committed something itself: seed 44, 30 kills, `--first 2`: "the newest commit wasn't pushed", after the first such look (25) and the last. The critic's 80 kills with that seed had said nothing.
- **Three parts of the run had no test:** the renewal at a look, doctor's new faults, and the program's own locks at the end.

Eleven breaks of these cures and parts are red. `stalls` with seeds 1, 2 and 3: the 17 tests that are new or changed pass each. 0.30.1 as it is: seed 33, 100 kills, `--first 5 --same-day`, load 5.8 before and 4.2 after: ten faults, all Erudition's and none of the new checks' own. Six are ticket 07's (below), two a memory without its line in the index (04), two the left `index.lock` with its changes that aren't committed (06). Nothing was named as right again after a look.

### Ticket 07's fault, without a kill

`--seed 33 --kills 1 --first 5 --same-day` tells six approved drafts as waiting again, before the first kill, in both of two tries. Git's union merge of the Daily leaves two headings `## Log (pending)`, and lines that stood in the Log lie below the first of them. One of these merges is Erudition's own (at a Stop), the other the other machine's plain `git pull`. Until 0.32.0 a run with `--same-day` can tell this at any release.

## The long run before these cures

`python3 -I random_kills.py --program <0.30.1> --seed 32 --kills 1000 --same-day`, from `/`, 15:09 to 15:37. `--same-day` since the other machine then writes into today's Daily too, so that merges and the comparison of the two clones are tried as well. Load 6.2 before and 7.2 after, about 10 in between: two builders worked beside it, and the three seeds of `stalls` ran during its first ten minutes.

It ended with 1 after 27.7 minutes: 1,000 kills, 596 with something still to write, 4 calls with nothing to work on. 89 looks at a clone, 134,212 files, 1,290 checks of doctor's, 56 memories saved again, 22 drafts renewed at a look. 6 refused calls went through when made again, the longest after 16.7 seconds.

| Fault | Plays | Whose |
|---|---|---|
| a memory without its line in the index, 11 times | 56, 72, 178, 461, 487, 540, 585, 719, 754, 842, 918 | 04 |
| `digest: already running` while none runs, 8 times | 92, 200, 231, 249, 480, 535, 621, 800 | 05, point 6 |
| `.git/index.lock` stays, and changes aren't committed, twice | seen after 750 and 900 | 06 |
| `.git/refs/remotes/origin/main.lock` stays | seen after 50 | 06, since this ticket |
| a digest is refused since `log.lock` has no name, twice | 160, 769 | the script's: it passes once the lock is 30 seconds old |

Nothing was told of a draft's text, a pin, the place of a Log line or the two clones. The discarded draft that waits again didn't show in this run. 20 notes and Log lines of the other machine were missing here only until a lock was taken away (after 50, 750 and 900).

**What changed after it, before the second critic:** one line. A refused call is now also made again when its answer names `log.lock` and doesn't say "Try again", as a digest's does. The run still counts: it told two faults too many for that, and the change hides nothing that holds for longer than 45 seconds. Tried by hand on 0.30.1, with an empty `log.lock` made right before a digest: the script of the run tells a fault, the one of now waits 19.8 seconds and the draft is there. The test was red before.

## The three runs of its first state

`python3 -I random_kills.py --program <0.30.1> --seed <n> --kills 1000`, one at a time, while other agents built and tested. 1,500 notes, 400 first calls each.

| Seed | Time | Load of the Mac (10 cores) | Kills | Something still to write | Faults told |
|---|---|---|---|---|---|
| 26 | 28.3 min | 14.7 before, 10.1 after | 944 | 608 | 108 |
| 27 | 27.3 min | 12.6, 15.3 | 990 | 651 | 29 |
| 28, `--same-day` | 24.7 min | 23.0, 9.6 | 1,000 | 666 | 21 |

The script changed between them. Seed 26 told a fault again for each call that it held up. Seeds 26 and 27 took a call that had nothing to work on for a kill: `--kills` now counts kills alone. They were made before the cures above, so what they don't tell of drafts and pins proves nothing.

## The faults of 0.30.1

"Play" is the number of the call in `plays.jsonl`. The same seed plays the same calls, but the instant of a kill is never quite the same, so a fault may need more than one try.

| Fault | Where | Ticket |
|---|---|---|
| A memory's file is there without its line in the index, also after it is saved again | 13 in seed 26 (155, 163, …), 16 in 27 (60, 95, 124, …), 14 in 28 (129, 131, 202, …) | 04 |
| A discarded draft waits again | seed 27, play 830: the discard (834) ended after 33 ms, before its answer. The draft was gone from the note, and the next digest (839) wrote it again. Seed 28, play 309 | 05, point 1 |
| `digest: already running` while none runs: `.erudition/digest.lock` is empty | seed 26 from play 271 on, 78 times; seed 27 plays 252, 573, 634, 689, 986; seed 28 plays 187, 455 | 05, point 6 |
| `.git/index.lock` stays. The sync stands still, and twice a merge was cut off half-way | seed 27 after 75, 350, 475; seed 28 after 550 | 06, points 4 and 5 |
| **A lock on a branch stays** | seed 26 after 500: `.git/refs/remotes/origin/main.lock` | none had it; now 06 |
| Approved drafts wait again after a merge of two Dailies, without a kill | seed 33 with `--first 5 --same-day`, before the first kill, six times | 07 |
| `.git/AUTO_MERGE.lock`, `.git/objects/maintenance.lock` stay | seed 27 after 350; seed 28 after 975 | none, small |
| A Log line waits 10 s and is refused, since `log.lock` is empty. It passes once the lock is 30 s old | seed 26 plays 208, 376, 892. In 27 and 28 five refused calls passed when made again | none, in the backlog |

### The one that no ticket had

Git locks more than its index. A kill while it moves a branch leaves one of these:

- `.git/refs/remotes/origin/main.lock` (a fetch or push)
- `.git/refs/heads/main.lock`, `.git/HEAD.lock` (a commit or merge)

The rule for a lock that was left (D22) was for `index.lock` alone, so these stay for ever in 0.30.1. Tried by hand on 0.30.1, with a lock two hours old:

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

Of its first state twelve variants, each broken on purpose in one place, were red in the test meant for it. Among them: it ends programs with any run's word, with the beginning of its word, or itself; it misses one in a session of its own; the seed isn't used; a discarded draft may wait; a refusal is no fault.

Of its state now 32 more are red, among them the critic's nine that had stayed green: it ends with 0 despite faults, a hang or an unpushed commit isn't told, what was seen isn't held, the other machine's notes are never expected, a killed decision always still waits, an interrupted memory isn't saved again, a real folder or a repo above isn't refused. Three of them were green at first, and their tests were sharpened. For these tests a small program stands in for Erudition, which keeps its promises or breaks one; what Erudition itself answers and writes is shown by the real runs alone.

The stand-ins for the kill are Python programs, since macOS hides the environment of its own `/bin/sleep`.

## Nothing outside its folder

- `~/.config/erudition`, `~/.local/bin`, `~/.local/share/erudition`, both accounts' settings and `~/.gitconfig`: 6,297 lines of names, sizes and times, the same before and after each of the three runs and the long one.
- The list of running programs proves nothing on a Mac where others start and end all the time. Instead three programs were held during a run of 100 kills (seed 29): one without a word, one with another run's word, and an Erudition server. All three lived when it was over.
- Ended by hand in the middle: it says `stopped by hand; nothing that it started runs any more`, ends with 2, and no program has its word.

## What it doesn't show

- The commit lines of a digest, the mirror of the memories and the stamps of who touched a note aren't looked at.
- The other machine is played by git alone and never decides a draft. With `--same-day` 68 of 150 merges had the Daily changed on both sides, but only 4 came after a decision. That none was wrong there says nothing about ticket 07; seed 33 shows its fault.
- Windows has a branch in the script that has never run.

## For the backlog

- **A false alarm, and no fault of Erudition's:** a session's end that was killed alone goes on, and renews its draft between the script's reading of the note and the next call's approve of that draft. It looks like `FAULT approved … was approved: 0 waiting, 1 in a Log, 0 in another form`, for a draft of which `plays.jsonl` has a `session's end` with `"alone": true` right before the decision, and the line in the Log holds the word of that session's end. About 0.4 times in 1,000 kills by the plans; not met in a real run yet.
- In notes that the script wrote to these pass: changed line ends, lost empty lines, a missing last line break, added text in the wrong place, a memory without its header.
- A line that is doubled or missing in one commit and right in the next passes.
- A refusal that lasts up to 45 seconds is no fault. The longest is printed.
- "The program alone" is never played for the MCP tools, yet `plays.jsonl` names it for them.
- A Stop that forgets a note once isn't told when the next one commits it.
- A draft that was never made, since each digest of its session was killed, isn't demanded after the last backfill.
- `.git/AUTO_MERGE.lock` and `.git/objects/maintenance.lock` stay after a kill.
- The other machine could decide drafts, so that `--same-day` tests merged decisions.

## Each release (check 7)

`python3 -I scripts/random_kills.py --wheel dist/erudition_mcp-<version>-py3-none-any.whl --seed <n>`, with `--same-day` from 0.32.0 on.

| Version | Seed | Kills | Result |
|---|---|---|---|
| 0.30.1, to try the command, from `/` | 29 | 100 | ends with 1 after 2.7 minutes: 2 faults (`digest: already running`, plays 50 and 71), which 05 has |
| 0.31.0 (504e641e) | 3100 | 1,000 | ends with 1 after 21.3 minutes: 6 faults of one kind, the script's own (`evidence/release-31-0.md`): a digest waits for git after a killed Stop, as it should, and the script asks it again without the Stop that ends the wait |
