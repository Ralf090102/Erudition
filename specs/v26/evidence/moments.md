# What the tool finds

Ticket 03. Played on 2027-01-02 on the Mac (10 cores, 16 GB, macOS 27.3, Python 3.15.2, git of Xcode), on the ticket's branch, whose `erudition/` was 0.30.0's, and for the last run 0.30.1's. Each play runs in a made-up home and vault. The numbers of the checks are those of `tickets/03-moments/eval.md`. Sections 1 to 3 and 5 are of the same day after the first critic's fourteen findings were cured; what is older says so.

## 1. Six operations at every moment

`uv run pytest tests/test_moments.py --moments all -n 1`: green, with what `KNOWN` names. 252 plays; before the critic's findings it was 188. "Left out" are moments that can't differ from one that is played: nothing on the disk changed since the kill before it, the file to hold isn't there, or no byte is written after it.

| Operation | Killed | Moved | Held | Held while it is read | Full | Plays | Left out |
|---|---|---|---|---|---|---|---|
| discard a draft | 16 | 15 | 4 | 10 | 6 | 51 | 23 |
| approve a draft | 16 | 15 | 4 | 10 | 6 | 51 | 23 |
| a Stop with a remote | 27 | 19 | 5 | 10 | 8 | 69 | 30 |
| append a Log line | 8 | 8 | 2 | 8 | 3 | 29 | 13 |
| append a Log line with an id | 8 | 8 | 2 | 8 | 3 | 29 | 13 |
| write a note | 7 | 7 | 2 | 4 | 3 | 23 | 11 |

What is wrong in Erudition today, all of it in `KNOWN` with the ticket that cures it:

| Fault | Where | Ticket |
|---|---|---|
| A discarded draft comes back when its session goes on | killed at 6, 8, 9, 10 and in the half of 7; moved at 6 to 10; held at 10; full at 7 and 8; **held while `digest-state.json` is read** | 05 |
| A Log line without an id is there twice after the same call again | killed at 6, 8 and before the answer | 04 |
| git's `index.lock` stays and every later sync fails | git ended in the middle of `add` or `commit` | 06 |
| A view's temp file is taken for a note by lint until the next Stop | at the rename of `Dashboard.md`, in all four ways | 04 |

The place in bold is new: no play held a file while it is read before. An entry names its file and its kind of play now, and a run says in its log how often it saw each entry for a git that is cut: in the last one `index.lock` in 1 of 9 such plays.

The trial named the events 5 to 9 for the discarded draft, which are 6 to 11 now that a change of rights counts. All but the last are found here. At the last the state is already written and only the verdict is missing, which D24 puts below the bar: `verdicts.jsonl` is compared in no play of these two operations (`apart`), so a verdict counted twice would not be seen either.

## 2. Each kind of fault is found by its rule

`uv run pytest tests/test_moments.py` plays the operations of `tests/operations/broken.py`, in 59 s on one worker at a load of 10 (51 s of the processor). Seven wrong ones hold a rule each, each found by its rule and by no other, and only at the moments that the test names. The right one is found right. git ("File too large") and SQLite ("disk I/O error") fail by themselves on the full disk.

With a rule switched off, that rule's test is red and the other seven stay green:

| Off | Red | Off | Red |
|---|---|---|---|
| R1 | writes in place | R5 | leaves a temp file |
| R2 | changes a second note | R6 | makes the vault |
| R3 | says so too early | R7 | tells the account |
| R4 | counts twice | | |

On Linux the same tests of git and SQLite are green (the `test` jobs of run 53246893853 with Python 3.15).

What else a fault can be, and each way in which the tool itself could be weakened, has a wrong operation or a test of its own: section 11.

**The full disk on Windows** is a stand-in, since that system sets no largest size for a process's files: Python's own writes are refused, and what git and SQLite open isn't played. It began one file late, which GitHub's first run of all moments showed (`discard a draft/full` at the wrong event). `test_the_stand_in_for_a_full_disk_refuses_what_a_full_disk_refuses` was red for all five operations. It holds two of them since, "writes in place" and "changes a second note", which has two such places: the others took 7 s and showed nothing else. Over the six real operations the stand-in and the system's own full disk broke the same rules on the same files in all 21 plays that both have (on the Mac).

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

`uv run pytest tests/test_moments.py --moment "discard a draft/killed/7"` finds the same as the whole run (R4, the draft is back in the Daily and in the digest's state) in 1.5, 1.3 and 1.3 s (it is `killed/8` since a change of rights counts). At a time when other projects took the whole processor it was 3.1 to 3.2 s. A known fault is red here too, since nothing is passed over when one moment is asked for.

## 6. Twenty runs in a row

Before the critic's findings, with 188 plays. All twenty are green, and so was the last run on 0.30.1. Of 188 plays, 183 gave the same in every run, moment for moment. The other five are git's `add` and `commit` of the Stop, ended at a share of the time that they took:

| Play | `index.lock` was left in |
|---|---|
| `git add` at 50 % | 9 of 20 runs |
| `git add` at 75 % | 3 |
| `git commit` at 25 % | 1 |
| `git commit` at 50 % | 9 |
| `git commit` at 75 % | 3 |

The ticket cuts a git by its time, and a git of some milliseconds isn't at the same place each time. So the check is **met for what is green or red, and not met moment for moment for these five**. It doesn't make a run red: `KNOWN` has the lock with `cut=True`. Once 06 removes a left lock, both results are the same.

The machine was between a load of 7 and one of 50 on ten cores. An earlier run was red once, by a fault of the tool: the answer of a step that ended between two looks was lost. It is held by `test_an_answer_that_comes_as_the_step_ends_is_heard`.

GitHub's Windows left no lock at first. There the `git` on PATH only starts the real one, which went on when the tool ended the first; since the tool ends both, `index.lock` stays as on the Mac (`git add` at 50 and 75 %, `git commit` at 75 %), and the entry in `KNOWN` holds for all three systems. An entry is now called gone only by a run that played every moment of its way, and one with `cut=True` by none.

After the findings all 252 plays were run twice: 249 gave the same, and the three others are again gits that were cut. All 230 plays of Windows are green there (run 53255419326).

Five runs each on GitHub's Linux and Windows are still to be done (see `moments-cost.md`).

## 9. This machine stays as it is

A fixture of `tests/test_moments.py` compares, in each run and each worker, the sizes and times of the files that Erudition, its installs or git could write in the real home, before the first play and after the last. It held in every run above. Besides, a write outside the play's folder is refused and red ("outside"), which "writes outside" proves.

## What a play may take

The Mac ran out of memory in the night before, by another run on it. Since then a step is ended and told when it holds more than 1 GB, goes on for 20 seconds, or uses 60 seconds of the processor. The last limit is the system's, so it holds even when nobody waits for the step any more.

## 11. The critic's fourteen findings

Each has a test that was red before its cure. In brackets: failed before, and green after.

| | What was wrong | What holds it now |
|---|---|---|
| 1 | An entry in `KNOWN` hid a real fault of a play that it wasn't about | An entry names its file, and whether it is for cut gits; `git status` counts only with `index.lock` in the same play (with 10: 6) |
| 2 | Names by process, chance and time made a moment that never came, and that was green | One neutral name for each of twelve kinds of names, and "never came" is always red (12) |
| 3 | Programs that a later step starts behind it weren't played | Those of each step are ("starts programs") |
| 5 | A half-written line in a note that was replaced before | `killed/4+half` of "adds in place" |
| 6 | Wrong rights for a moment | A change of rights is a moment, and `asks` is asked before and after (2) |
| 7 | What falls over afterwards was taken for an answer | "crash", in the same again, `then`, the Stop, and what runs behind |
| 8 | An operation that nobody can hold to its answer was green | It is refused, and the message says what to add |
| 9 | R1 let texts pass that are neither old nor new | Old or new; a text in between is named with its reason (`between`) |
| 10 | Not each of git's locks was looked for | Every `*.lock` below `.git` |
| 11 | No file was held while it is read | `held/r<n>` and `held/r<n>+read` (2) |
| 12 | The views' places were fixed | They are asked of the vault's interface |
| 13 | A tool's slip was an answer | It is a crash, by what caused it (3, 5, 7, 8, 9, 12 and 13 together: 9) |
| 14 | R12 missed writers by another name, handed over, or by flags | It sees them or refuses them (31). Today's package has one new: `git_utils.py unsafe_daily_lines`, in `NOT_PLAYED` for 06 |
| 4 | 29 of 50 weakened tools stayed green | The list below |

One more came up on the way: whether the accounts' lock was read, which is a moment, hung on which operation of a world was played first. It is read in every run now.

**The fifty weakened tools.** `tests/moments.py` is changed in one place, and `tests/test_moments.py` has to be red. A run ends at its first red test, which is the one named here.

All 50 are red, and unchanged the tool is green (commit `d8d21324`; later ones changed only how long a play may hang before it counts, and no code of the tool).

| The first red test | Weakened ways that it finds |
|---|---|
| `test_each_kind_of_event_is_a_moment` | deaf to os.link; deaf to os.symlink; deaf to os.truncate; deaf to sqlite3.connect; deaf to subprocess.Popen; killed by size only |
| `test_a_wrong_operation_is_found_by_its_rule_and_no_other[changes a second note]` | deaf to os.remove; deaf to os.rename; full only first; held only first; killed first of each label |
| `test_what_only_one_moment_shows_is_found_there[what is there only in between]` | R1 gone is fine; R2 only notes there before; config off; readable off |
| `test_a_wrong_operation_is_found_by_its_rule_and_no_other[writes in place]` | R1 empty is old; R1 half is old; no stop |
| `test_a_git_that_is_ended_leaves_its_lock` | R5 no .git; git not ended; no parts of git |
| `test_what_only_one_moment_shows_is_found_there[a part of it is there]` | R3 a part is fine; R3 not is unsure |
| `test_what_only_one_moment_shows_is_found_there[what the next one says and tells]` | R3 not after again; R7 not at the end |
| `test_what_only_one_moment_shows_is_found_there[git is left in the middle of something]` | R4 no git; deaf to os.rmdir |
| `test_a_wrong_operation_is_found_by_its_rule_and_no_other[counts twice]` | R4 no others; R4 only notes |
| `test_a_wrong_operation_is_found_by_its_rule_and_no_other[makes the vault]` | R6 only with files; deaf to os.mkdir |
| `test_a_wrong_operation_is_found_by_its_rule_and_no_other[tells the account]` | R7 names only; R7 not in between |
| `test_rights_that_are_wrong_for_a_moment_are_found_at_that_moment[readable for a moment]` | asked is off; asks not after each |
| `test_time_goes_by_also_in_what_eruditions_files_say` | no clock in files; no time goes by |
| `test_the_page_and_the_second_account_are_played_too[by the page]` | R3 unknown is done |
| `test_the_page_and_the_second_account_are_played_too[by the second account]` | R3 unknown is not |
| `test_what_only_one_moment_shows_is_found_there[a temp file is committed]` | R5 no committed |
| `test_what_only_one_moment_shows_is_found_there[a lock of its own]` | R5 no locks |
| `test_a_wrong_operation_is_found_by_its_rule_and_no_other[leaves a temp file]` | R5 temps at once |
| `test_an_answer_that_tells_what_its_account_may_not_read_is_found` | R7 no answers |
| `test_what_only_one_moment_shows_is_found_there[a process that ends without a word]` | crash is fine |
| `test_a_play_that_hangs_is_found` | hang is fine |
| `test_another_folder_is_moved_away_too` | moves not played |
| `test_a_moment_that_never_comes_is_red_though_its_events_come_in_another_order` | never comes |
| `test_programs_that_it_starts_behind_it_are_played_whoever_starts_them` | no behind |
| `test_what_falls_over_afterwards_is_red_and_no_answer` | no then |
| `test_what_only_one_moment_shows_is_found_there[events in another order]` | other event |

## For the backlog

- R4 can't tell one commit or one hash from another, since both are masked. So 07 checks `merges-looked.json` in a `then` of its own.
- "ticket 0x plays it" in `NOT_PLAYED` never gets red by itself once that ticket is closed. So 09's last check is that no such entry is left.
- An empty folder that is left behind isn't seen: R5 and R4 compare files.
- R7 reads what files hold, and no file's name.
- A lock file that stays and stops nobody is red by R4, as `ui-settings.lock` may be. Whoever plays it says so in `apart`, with the reason.
- The stand-in for a file that is held answers with Windows' error, and only for what Python itself opens. What git and SQLite do with a held file isn't played, but for the one real one on Windows.
- Seen with the critic's own cases, and true of Erudition today: `bootstrap` leaves `.settings.json.*.tmp` and `.erudition.toml.*.tmp` when it is killed, and writes the settings in several steps (08); `door.write_private` leaves `.ui-*.tmp` (09), and `versions.put` `.shim-*.new` (09); after a killed start a session's `hints/*.json` differs (06).
