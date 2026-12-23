# v21/03: how fast the page is

Measured on 2026-12-23 on a Mac with ten cores, on built vaults only. The numbers of the real vault come with 06, when 0.21.0 is installed (eval check 5).

**Answer: on a built vault of 1,000 notes and 60 sessions the four targets are met.** The ticket's supposition about Inputs was wrong: a question with nothing changed was never the 650 ms.

## What took the 650 ms of a second Inputs question

The ticket supposes that an answer nobody kept was built again. That costs about 110 ms. Two other things cost more, and on a machine in use one of them holds at nearly every question:

1. **A session of the project was running.** Its transcript grows between two questions, and was then read again from its first line: 635 ms with a transcript of 6 MB, 265 ms with one of 0.9 MB.
2. **A note had changed, any note.** Which project each session's folder belongs to was then looked up anew, and each lookup reads every project's note: about 110 ms a folder, 3.9 s in all here.

So keeping the answer by its stamps, as the ticket has it, is the smaller part. What meets the target is that a session that grew is read on from where it ended, and that the place of a folder outlives a change of the vault that no project's repo is part of.

### Before and after

1,000 notes, 40 more projects, 60 sessions of 0.9 MB and one of 6.2 MB. The median of seven questions. Both columns were taken one after the other at a load of 46 to 53, since other agents tested on the same machine, so **processor time is the number to compare**.

| The question comes after | Before: processor, wall | After: processor, wall |
|---|---|---|
| nothing changed | 140 ms, 415 ms | 39 ms, 39 ms |
| another note changed | 2,710 ms, 5,124 ms | 124 ms, 126 ms |
| a session of 0.9 MB grew | 167 ms, 196 ms | 51 ms, 52 ms |
| the session of 6.2 MB grew | 344 ms, 432 ms | 62 ms, 64 ms |
| the server started (all 61 are read) | 6,513 ms, 11,824 ms | 6,460 ms, 15,199 ms |

The numbers in the section above are wall times from an earlier run at a load of 12 to 16. `pace.a_pass()` was 126 ms before and 116 ms after; it is 90 ms on this Mac when it is idle.

**The first question didn't get faster.** Placing the folders is most of what is left of it that could go: `sessionrepo.of` reads the vault anew for each folder. Given the scan it could save seconds; the file isn't this ticket's.

## The targets

`scripts/page_speed.py --built` on the vault of `tests/test_page_speed.py` (1,009 notes, 42 projects, 60 sessions), processor time, load 4.5. The limits in milliseconds are those of D7 times how much slower the machine is than the reference at that moment.

| Target | Before | After |
|---|---|---|
| questions with nothing changed: files read, documents sent | 0, 0 | 0, 0 |
| Home after one note's change | 21 ms | 20 ms |
| the largest project page, under 45 KB | **143.4 KB, missed** | 12.2 KB |
| Inputs asked again, limit 150 ms at that pace | **670 ms, missed** | 15 ms |

The first two were reached by 02. The project here has 120 old decisions, 62 KB of text, and the document carried each twice: taken apart, and whole in `line`. That is about twice what the real page carried (57 KB of its 94).

## Each check, failing first

| Check | Before the code | With it |
|---|---|---|
| 1, decisions on demand | `6 failed, 24 passed`, `KeyError: 'items'` | 30 passed |
| 2, Inputs asked again | `10 failed, 51 passed` | 61 passed |
| 3, the page | the three checks of behaviour fail: no "Loading", no words for a refusal, no open list | 4 of 4 |
| 4, the script on the built vault | `missed  The largest of 42 project pages: 143.4 KB`, `missed  Inputs … 670 ms, under 150 ms` | 12 passed |

## Broken on purpose

Each of these fails at least one test. The names are the tests' own.

**1.**
- The project document gives every decision: `test_eighty_decisions_give_the_newest_three_and_their_number`.
- `/api/decisions` without the project's access rule: `test_all_decisions_are_given_under_the_projects_own_access`, and the canary sweep for both work accounts.

**2.**
- The lock left out of the stamps: `test_what_the_lock_takes_away_is_gone_from_the_kept_answer[an account]`.
- The manifest left out of what places a session: `test_what_changed_changes_the_kept_answer[the manifest, by the project of a repo]`.
- Places kept whatever the projects say, whatever the disk says of the folder, or without a second look: one to three tests each.
- An answer kept while a session is still being read: seven tests.
- Nothing read on; the thirty days' clock left out; a reader believed that couldn't open its file; nothing kept at all: one or two tests each.
- An answer kept without its viewer: `test_inputs_kept_without_their_viewer_are_caught`, in the canary sweep.

The first three of these passed at first. The files of the test's world were younger than 50 ms, and a stamp that young never equals a later one, so everything was read again whatever was left out. The world's files are now made older.

**3.**
- A change asks nothing again, a change closes the list, a refusal takes the open list away: `opened decisions stay open over a change that arrives`.
- A refusal isn't said: `decisions that cant be read leave the newest`.
- A press while it loads asks twice, or no word while it loads: `all decisions are asked for when a person opens them`.

**4.** Each target without what it was reached by:

| Taken out | The script says |
|---|---|
| what was read of the vault | missed, 1,009 vault files read in 1 s |
| tags that stay the same | missed, 3 documents sent |
| the notes that didn't change | missed, Home 153 ms, under 66 |
| decisions on demand | missed, 142.0 KB |
| where each session belongs | missed, Inputs 818 ms, under 268 |
| a session read on (12 MB) | 220 ms instead of 16 |

## Clocks

The tests of Inputs, of the project's document, of the script (103) and of the routes (106), and the canary sweep's of the page (50), also pass with every clock and every file time moving in steps of 15.6 ms, as Windows' clock does. They haven't run on a Windows machine yet.
