# v21/03: how fast the page is

Measured on 2026-12-23 and 24 on a Mac with ten cores, on built vaults only. The numbers of the real vault come with 06, when 0.21.0 is installed (eval check 5).

**Answer: on a built vault of 1,000 notes and 60 sessions the four targets are met, on Windows too, and the first Inputs question of a server takes a fifth of what it took.** The ticket's supposition about Inputs was wrong: a question with nothing changed was never the 650 ms.

## What took the 650 ms of a second Inputs question

The ticket supposes that an answer nobody kept was built again. That costs about 110 ms. Two other things cost more, and on a machine in use one of them holds at nearly every question:

1. **A session of the project was running.** Its transcript grows between two questions, and was then read again from its first line: 635 ms with a transcript of 6 MB, 265 ms with one of 0.9 MB.
2. **A note had changed, any note.** Which project each session's folder belongs to was then looked up anew, and each lookup reads every project's note: about 110 ms a folder, 3.9 s in all here.

So keeping the answer by its stamps, as the ticket has it, is the smaller part. What meets the target is that a session that grew is read on from where it ended, and that a session's folder is placed by the notes the server has already read (see "The place of a session" below).

### Before and after

1,000 notes, 40 more projects, 60 sessions of 0.9 MB and one of 6.2 MB. The median of seven questions. Both columns were taken one after the other at a load of 46 to 53, since other agents tested on the same machine, so **processor time is the number to compare**. "After" is the state of 2026-12-23; the second and the last row have fallen further since.

| The question comes after | Before: processor, wall | After: processor, wall |
|---|---|---|
| nothing changed | 140 ms, 415 ms | 39 ms, 39 ms |
| another note changed | 2,710 ms, 5,124 ms | 124 ms, 126 ms |
| a session of 0.9 MB grew | 167 ms, 196 ms | 51 ms, 52 ms |
| the session of 6.2 MB grew | 344 ms, 432 ms | 62 ms, 64 ms |
| the server started (all 61 are read) | 6,513 ms, 11,824 ms | 6,460 ms, 15,199 ms |

The numbers in the section above are wall times from an earlier run at a load of 12 to 16. `pace.a_pass()` was 126 ms before and 116 ms after; it is 90 ms on this Mac when it is idle.

## The place of a session

At first the place of a folder was kept until a project changed its `repo:`. The review broke that: a project's note or a worktree's `.git` that couldn't be opened during the one placing left "belongs to no project" standing until the server ended, whatever changed later. A failed read says the same there as "there is none".

Now nothing is kept of what the disk says. At each question a session is placed by the notes and settings of the vault's state that the server holds, and by two questions to the disk, which are asked again at the next look: what git's files make of its folder, and whether the vault lies in that repo or the folder in the vault. A table of 25 rows holds it, for both accounts: ten things a placing reads, each unreadable, gone and back, or half written, at every moment or only between the look at the vault and the placing. The answer right after, after another note changed and after a session went on is each time what a new server says. On the earlier code 18 of the 25 rows failed.

One row failed on Python 3.11 only, each time: a work account's right to a note is judged by where its path leads, and up to Python 3.12 that raises for a folder that can't be entered. The account is refused then, which is right, but the refusal was kept. An account's rights are therefore asked again at each look too, for all that a question about Inputs judges. For a work account with 60 sessions that costs nothing that can be told from the noise (asked again: 22 ms of processor time before, 18 after, at a load of 13).

That also ended the slow first question, which read every project's note anew for each folder. Milliseconds, the median of 5 (60 sessions) and 3 (195) alternating runs in one process, at a load of 12; `pace.a_pass()` was 61 and 81 ms. The answers were equal in all three states of the code:

| 60 sessions in 60 folders: wall, processor | Before the ticket | 2026-12-23 | Now |
|---|---|---|---|
| the first question | 1,106, 1,070 | 1,098, 1,095 | **205, 205** |
| asked again | 26, 26 | 14, 13 | 10, 10 |
| after another note changed | 890, 859 | 20, 20 | 17, 17 |

| 195 sessions in some 150 folders, 130 of the project | Before the ticket | 2026-12-23 | Now |
|---|---|---|---|
| the first question | 22,670, 20,485 | 18,410, 17,236 | **427, 410** |
| asked again | 48, 48 | 31, 31 | 76, 56 |
| after another note changed | 26,959, 22,853 | 38, 38 | 74, 74 |

With many sessions a repeated question costs a little more than on the 23rd, since the disk is asked about each folder every time.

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

What the review found, each on the code it reviewed:

| Finding | Before | Now |
|---|---|---|
| A wrong place for a folder is kept | `18 failed, 7 passed` | 25 passed |
| A transcript edited in place keeps its counts | 4 of 6 cases failed | 6 passed |
| Another project's session that grew keeps the answer from being kept | failed | passed |
| Each kept answer holds an old state of the vault | 9 states alive, 2 for a work account | 1 |
| The script ends with a traceback and the note changed | `7 failed, 12 passed` | 19 passed |
| The same for a signal that comes while it puts the note back or signs out | 2 failed | 2 passed |
| A work account's right that couldn't be judged for a moment stays refused | 3 of 3 failed | 3 passed |
| A refusal under Decisions is told to no screen reader | failed | passed, for Roadmap, Inputs and earlier lines too |

A transcript is read on only when it grew. One that grew and was changed in its middle as well is taken for one that only grew: no known program does that.

## Broken on purpose

Each of these fails at least one test. The names are the tests' own.

**1.**
- The project document gives every decision: `test_eighty_decisions_give_the_newest_three_and_their_number`.
- `/api/decisions` without the project's access rule: `test_all_decisions_are_given_under_the_projects_own_access`, and the canary sweep for both work accounts.

**2.**
- The lock left out of the stamps: `test_what_the_lock_takes_away_is_gone_from_the_kept_answer[an account]`.
- What the disk says of a folder kept for good, kept with the state of the vault, or asked at no later look; the projects' notes looked for on the disk; the files a session read kept wherever they lay: 4 to 16 tests each, most of them rows of the table.
- An account's rights asked at no later look, taken as they were found for the vault's state, or what was made of them kept with it: `test_an_accounts_right_that_couldnt_be_judged_for_a_moment_is_judged_again`.
- Whether the vault is apart from the repo asked at no later look: `test_a_folder_that_comes_to_lead_into_the_vault_is_the_repos_no_more`.
- A file read on whatever its size, or unless it is smaller; one changed in place that keeps its folder: `test_a_transcript_edited_in_place_is_read_whole_again`.
- A grown session of another project not looked at, or a transcript without a session never taken as known: `test_a_session_of_no_concern_that_grew_leaves_the_answer_kept`.
- The scan held by the config folders, by what may be told of the repo or by a refusal: `test_kept_answers_hold_one_state_of_the_vault_alive`.
- Whether a transcript lies in the account's own folder asked once, asked again only when the file or only when the folder leads elsewhere, or not asked: `test_a_session_that_comes_to_lead_to_another_accounts_counts_no_more` and `test_a_session_counts_no_more_when_its_accounts_folder_comes_to_lead_past_it`.
- The repo always said to be here, or asked at no later look: `test_the_repo_is_said_to_be_here_or_away_when_nothing_else_tells`.
- An answer kept while a session is still being read: seven tests.
- Nothing read on; the thirty days' clock left out; a reader believed that couldn't open its file, at the beginning or by the end; nothing kept at all: one or two tests each.
- An answer kept without its viewer: `test_inputs_kept_without_their_viewer_are_caught`, in the canary sweep.

Three of these passed at first, on the 23rd. The files of the test's world were younger than 50 ms, and a stamp that young never equals a later one, so everything was read again whatever was left out. The world's files are now made older. On the 24th four more passed: the vault that is apart, the account's folder that leads elsewhere, and either half of the look at whether a reader could open its file. Each has a test now.

**3.**
- A change asks nothing again, a change closes the list, a refusal takes the open list away: `opened decisions stay open over a change that arrives`.
- A refusal isn't said: `decisions that cant be read leave the newest`.
- A press while it loads asks twice, or no word while it loads: `all decisions are asked for when a person opens them`.
- A late answer taken, or dropped only after closing or only after a newer question: `an answer that comes late changes no list of decisions`.
- A refusal without a role: `what the project view couldnt read is told to a screen reader`.

**4.** Each target without what it was reached by:

| Taken out | The script says |
|---|---|
| what was read of the vault | missed, 1,009 vault files read in 1 s |
| tags that stay the same | missed, 3 documents sent |
| the notes that didn't change | missed, Home 153 ms, under 66 |
| decisions on demand | missed, 142.0 KB |
| where each session belongs | missed, Inputs 818 ms, under 268 |
| a session read on (12 MB) | 220 ms instead of 16 |

## Clocks and Pythons

The tests of Inputs, of a session's repo, of the script, of the project's document and of the routes (271) and the canary sweep's of the project (20) also pass on Python 3.11 and with every clock and every file time moving in steps of 15.6 ms, as Windows' clock does; the 271 pass on 3.15 as well.

On a Windows machine the script's tests ran 15 times without a failure on the first round's code. In 44 measurements there Home came as near as 1.38 times below its limit, and without its improvement no nearer than 2.4 times above it, so the limit has 1.3 times more room on Windows. The second round's code hasn't run there yet.
