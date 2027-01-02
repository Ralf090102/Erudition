# Notes, Log lines, memories, captures, objectives, pins and views, interrupted

Ticket 04, on 2027-01-02, on the Mac (10 cores, 16 GB, macOS 27.3, Python 3.15.2). Each play runs in a made-up home and vault. The numbers of the checks are those of `tickets/04-notes/eval.md`.

## 1. Before the change

`uv run pytest tests/test_moments.py --moments all -n 2`, the operations of `tests/operations/notes.py` in parts, on 0.30.1's `erudition/`: 37 operations, 1,435 plays, 19 minutes of play time. Nobody interrupting them, all 37 do what they should.

A moment is named as `--moment` takes it: `killed/6` is the kill before the sixth event, `+half` and `+50%` are in the middle of it, `r4` is a file held at its fourth opening, `+read` one held for longer.

| Operation | Moments | What happened | What should have |
|---|---|---|---|
| save a memory, and the first one | killed 5, 7 to 11, and the half of 8; moved 5 to 11; held 6, 11, r5; full 7 to 9 | the memory is there, no line of `MEMORY.md` names it, and each retry says "Note already exists" | the retry says "Written" and adds the line |
| the same | killed 12, 14 | all is there, and the retry refuses | "it was there already" |
| save a memory, all three ways | full 7 to 9 | "Error executing tool save_memory: File too large", though the memory is written | "Written: …; not indexed: …" |
| add to the inbox, edit the note, send it again | killed 9, 11, 12; moved 9 to 12; held 12; full 10 | a second note "… 2.md" | the note, once |
| begin a Daily | held r4 (the template), and longer | the Daily is begun without the template's sections, and the answer is "Logged" | it waits, then says that nothing was written |
| write the first note of a vault | killed in the half of 2; full 2 | `.erudition/.gitignore` is there and empty or cut, so `.erudition/` is open to git | whole or not there |
| a Stop with a remote (03's) | at the rename of `Dashboard.md`, all four ways | `Dashboard.md.tmp` stays in the vault, and lint takes it for a note | no temp file beside a note |
| delete a memory | moved 14, 15 | the page says "done" while the memory is in the vault that was moved | "the vault isn't at its place" |
| bring a memory back | moved 10, 11 | "done", and the trash still holds what was brought back | the same |
| keep a memory; keep nothing any longer | moved 7, 8; moved 3 | the page answers with an empty list, as if nothing were kept | the same |
| append a Log line without an id; append to a note | killed 6, 8, and before the answer | the same call again writes it a second time | see "Not cured" |
| write a note that is committed | moved 6 to 11; full 8, 10, 11 | the note is written and not committed, and the answer says both ("auto-commit skipped: …") | as it is |
| the same | killed in the half of 11 | git's `index.lock` stays | ticket 06 |
| bring a memory back | killed, moved, held 12 | the trash keeps the copy without its record, until its 30 days are over | nothing |
| accept the rules | held r1, r2 | a traceback; nothing is written | one sentence |
| a Log line after a killed writer; delete, bring back; empty the trash | killed, moved, held at the removal of a lock of their own | `log.lock.takeover`, `memory-trash.lock` or `mirror-*.lock` stays | as it is: whoever needs it next takes it, since its holder is gone |

No fault in any play: a Log line with an id and one by the second account, a note written new, written over, and changed by words (both accounts), an inbox note (both), all four of objectives, a changed memory (both), the pin (both), the search index anew, the views, what is new, and what is marked as seen.

## 2. After the change (check 1)

The same command on the finished code: green but for `KNOWN`, **1,447 plays in 255 s of play time**, three minutes with two workers. The Stop of 03 is green as well, without the entries that named `Dashboard.md.tmp`.

| Operation | Killed | Moved | Held | Full | Plays | Left out | Time |
|---|---|---|---|---|---|---|---|
| append a Log line | 8 | 8 | 12 | 3 | 31 | 13 | 4.6 s |
| append a Log line with an id | 8 | 8 | 12 | 3 | 31 | 13 | 4.5 s |
| begin a Daily | 7 | 7 | 12 | 3 | 29 | 11 | 4.1 s |
| append a Log line by the second account | 8 | 8 | 12 | 3 | 31 | 13 | 4.3 s |
| append a Log line after a killed writer | 14 | 13 | 16 | 5 | 48 | 17 | 6.6 s |
| append to a note | 8 | 8 | 8 | 3 | 27 | 13 | 4.3 s |
| write a note | 7 | 7 | 6 | 3 | 23 | 11 | 3.0 s |
| write the first note | 11 | 13 | 7 | 4 | 35 | 23 | 4.7 s |
| write over a note | 8 | 8 | 8 | 3 | 27 | 13 | 5.1 s |
| replace words in a note | 8 | 8 | 8 | 3 | 27 | 13 | 5.1 s |
| replace words in a note by the second account | 8 | 8 | 8 | 3 | 27 | 13 | 4.7 s |
| write a note that is committed | 16 | 11 | 8 | 5 | 40 | 18 | 10.2 s |
| save a memory | 13 | 13 | 14 | 5 | 45 | 20 | 7.9 s |
| save the first memory | 12 | 12 | 12 | 5 | 41 | 18 | 6.7 s |
| save a memory anew | 13 | 13 | 14 | 5 | 45 | 20 | 7.7 s |
| add to the inbox | 13 | 15 | 12 | 5 | 45 | 25 | 6.9 s |
| add to the inbox, edit it and send it again | 13 | 15 | 12 | 5 | 45 | 25 | 7.5 s |
| add to the inbox by the second account | 14 | 16 | 14 | 5 | 49 | 27 | 7.2 s |
| tick an objective | 8 | 8 | 14 | 3 | 33 | 13 | 6.4 s |
| add an objective | 8 | 8 | 14 | 3 | 33 | 13 | 6.4 s |
| move an objective | 8 | 8 | 14 | 3 | 33 | 13 | 5.6 s |
| tick an objective by the second account | 8 | 8 | 16 | 3 | 35 | 13 | 6.0 s |
| change a memory | 11 | 10 | 21 | 4 | 46 | 15 | 8.2 s |
| change a memory by the second account | 10 | 10 | 17 | 3 | 40 | 17 | 6.4 s |
| delete a memory | 17 | 18 | 26 | 6 | 67 | 28 | 15.6 s |
| delete a memory by the second account | 15 | 18 | 24 | 5 | 62 | 31 | 11.5 s |
| bring a memory back | 15 | 15 | 30 | 5 | 65 | 22 | 11.8 s |
| empty the trash | 12 | 14 | 59 | 3 | 88 | 25 | 13.1 s |
| raise the pin | 6 | 6 | 8 | 2 | 22 | 10 | 2.7 s |
| raise the pin by the second account | 6 | 6 | 8 | 2 | 22 | 10 | 2.0 s |
| accept the rules | 4 | 3 | 7 | 1 | 15 | 4 | 1.8 s |
| build the search index anew | 2 | 1 | 2 | 1 | 6 | 1 | 0.7 s |
| render the views | 22 | 31 | 41 | 8 | 102 | 56 | 35.5 s |
| see what is new | 6 | 6 | 34 | 2 | 48 | 10 | 6.4 s |
| mark what is new as seen | 6 | 6 | 8 | 2 | 22 | 10 | 2.7 s |
| keep a memory | 8 | 8 | 20 | 2 | 38 | 14 | 4.3 s |
| keep nothing any longer | 5 | 4 | 14 | 1 | 24 | 6 | 2.6 s |

"Held" counts both lengths of a file that is held while it is read. Linux and Windows are the pull request's.

## 3. What was red before (check 2)

| Statement of `prd.md` | Plays that were red | Tests that were red |
|---|---|---|
| 1, `save_memory` again | save a memory, save the first memory | three of `test_save_memory_again_…` and `…_names_the_memory_when_the_index_is_no_text` |
| 2, a capture sent again | add to the inbox, edit it and send it again | `test_a_capture_that_crashed_is_known_though_its_note_was_edited_since`, `…_whose_note_is_held_…` |
| 3, rendered views | a Stop with a remote, at the rename of `Dashboard.md` | `test_a_view_is_written_by_way_of_the_workdir`, `test_what_an_older_release_left_beside_a_view_goes_and_a_persons_note_stays` |
| 4, `.gitignore` | write the first note | `test_the_workdir_is_ignored_by_a_line_that_says_so` |
| 5, leftovers; private files | – | `test_a_write_removes_each_kind_of_temp_file_…`, `test_a_private_file_is_its_owners_from_the_first_byte_on` |
| 6, half of a character | – | `test_half_of_a_character_is_written_as_an_unknown_one`: `UnicodeEncodeError` |
| 7, the template | begin a Daily | `test_a_daily_waits_for_its_template`, `test_tool_says_that_nothing_was_written_when_a_file_it_needs_is_held` |
| 8, the answers | save a memory (full); delete a memory, bring one back, keep one, keep none (moved) | `test_save_memory_says_that_the_line_was_not_committed` |

The list of temp names comes from the source of 0.25.0, 0.26.0, 0.27.1, 0.28.0, 0.29.0 and 0.30.0. `threads.py`'s, the steps' of an install, the versions' and `bootstrap`'s lie outside the folders that `dailynote` writes in and belong to 06, 08 and 09.

## 4. `save_memory`, killed and called again (check 3)

At each of the 38 kills of the three ways the memory is there once and its line once. The second call of "save a memory" answers:

- killed 1, 3, 4 and in the half of 2, before the memory: `Written: Memory/project_pruning.md; indexed in Memory/MEMORY.md`
- killed 5, 7 to 12, 14 and in the half of 8: `Written: Memory/project_pruning.md (it was there already); indexed in Memory/MEMORY.md`

## 5. What 0.30.0 leaves (check 4)

The installed 0.30.0 rendered a made-up vault and was killed before its rename; then this branch rendered it, with a person's own `Dashboard.md.tmp` beside:

```
untracked: 0.30.0 ended with -9 and left ['CURRENT.md.tmp']; after the next render: ['Dashboard.md.tmp'], holding 'My own words.'; git says ['?? Dashboard.md.tmp']
committed: 0.30.0 ended with -9 and left ['CURRENT.md.tmp']; after the next render: ['Dashboard.md.tmp'], holding 'My own words.'; git says [' D CURRENT.md.tmp', '?? Dashboard.md.tmp']
```

The next Stop commits the removal. A leftover that is empty stays, since it doesn't begin as the view does.

## 6. On Windows with files that are really held (check 5)

The pull request's, by the coordinator.

## 7. What a write costs (check 6)

`scripts/hook_speed.py --program <a wheel of this branch> --beside <0.30.0>`, 80 times each in turns, load 4.0:

```
a start                      478 ms beside 480 ms, -1.1 ms, -0.2 %
a message                    106 ms beside 110 ms, -4.2 ms, -3.8 %
a Stop with nothing to do    367 ms beside 378 ms, -6.7 ms, -1.8 %
a Stop with a changed note   479 ms beside 482 ms, -0.6 ms, -0.1 %
git-guard                    39 ms beside 44 ms, -4.6 ms, -10.6 %
```

200 calls of `append_log_line` each, in turns of 25, in made-up vaults of 1,500 notes, twice:

```
this branch: median 3.04 ms, 90 % within 3.59 ms, most 5.70 ms    0.30.0: median 3.19 ms, 90 % within 3.78 ms, most 5.51 ms
this branch: median 3.19 ms, 90 % within 4.17 ms, most 6.14 ms    0.30.0: median 3.21 ms, 90 % within 4.13 ms, most 6.35 ms
```

The branch was in an environment of its own and 0.30.0 in its version's folder, so the few milliseconds that it seems quicker aren't to be counted. Within the budget.

What the plays cost a pull request: `moments-cost.md`.

## 8. The two findings from outside

- **A memory without its line after a kill** (11 in 1,000): statement 1. The next call adds the line. Without a next call the memory stays without one, as a kill can always come between two files.
- **An empty `log.lock`** made each writer wait until it was 30 seconds old. Cured in `logline.py`: the holder marks the file as open (`flock`) until its name is in, so an empty lock that nobody has marked is free after two seconds, as on Windows already. `test_a_lock_whose_writer_was_killed_before_it_wrote_its_name_is_free_after_two_seconds` was red before (`TimeoutError`). One that is only stopped keeps its lock (`test_access_at_once.py`).

## 9. Not cured, with what the backlog should say

All are in `KNOWN` but the last three.

- **The same words again after a lost answer:** `append_log_line` without an id and `append_to_note` write them twice when Erudition was killed after the write (the coordinator's decision, `plan.md`). With an id the line is clean. Two ways out: a mark in `.erudition/` that is written before the note and removed after the answer, which tells a repeated call from a second event and costs two more file writes for each line; or, smaller, the answer says that the same words stand in that Log already, so that the agent can take one out.
- **A note that is written and not committed** (`auto_commit`, when the vault goes or the disk is full): the answer says so, and nothing commits it before its next change.
- **The trash's copy of a memory that was brought back** stays without its record until its thirty days are over, after a kill between the two.
- **`erudition lint --accept-rules`** ends in a traceback when the map or the interface is held. Nothing is written.
- **A capture whose note was moved or renamed** before the page asked again is written a second time.
- **A memory brought back whose answer was lost:** the second request says 404, though the memory is there.
- **An empty `<view>.tmp`** of 0.30 and before, from a kill between its making and its text, stays.

In `KNOWN` without being faults: a lock that is left by who was through with its work. The same call again doesn't need it, so the tool finds it still there, and whoever needs it next takes it, since its holder is gone. The lock of git's is 06's.

## 10. What the tool itself showed

`moments.py` told "hangs" of plays that took a second, when a program behind the operation ended together with it: 27 times in two runs, once `logline.py` loaded `fcntl`. Cured by the coordinator; afterwards three runs of "empty the trash", 282 plays, had none.
