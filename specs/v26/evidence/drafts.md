# v26/05 drafts: what the plays found, and the checks

On the Mac (10 cores, 16 GB, macOS 27.3, Python 3.15.2), 2027-01-02, with another build's plays beside it. The summariser is a stand-in that counts what it was asked, everywhere here; no real one was asked. Windows and Linux are played on GitHub by the coordinator.

## Before the change: every moment against 0.30.1's code

19 operations, `tests/operations/drafts.py`, played in parts with `env -u CLAUDE_CONFIG_DIR uv run pytest tests/test_moments.py --moments all -n 2 -k "<name>"`: 1,100 plays or so, each in a home and a vault of its own. What follows each is the next digest of a session that went on, once after a decision and twice after a digest. A play of the tool, the page and the second account finds the same unless it says so.

| Operation | At | What happened | What should have |
|---|---|---|---|
| a draft discarded, by the tool, the page, the command and the second account (5 operations, the same in each) | killed at 6, 8, 9, 10 and `7+half` (between the note and `digest-state.json`), moved at 6 to 10, held at 10 and while `digest-state.json` is read, full at 7 and 8: 15 moments of each | the draft waits again, with new words, and the state says `pending` | it stays discarded |
| a draft approved or edited, by all of them (8 operations) | none | – | – |
| `erudition pending approve` and `discard` | moved at 1 and 2, full at 2, held while `machines.toml` or `note-interface.toml` is read | a traceback (`FileNotFoundError`, `OSError`, `PermissionError`) | a sentence. Nothing was changed by then |
| every digest (5 operations) | killed at 2, between making `digest.lock` and writing a name into it | the lock is empty, and each digest says `already running` for ten minutes; the session that went on isn't drafted meanwhile | the next one takes it over |
| every digest | full at 1 | a traceback, and the same empty lock stays | a sentence, and no lock |
| every digest | moved at 1; held while `machines.toml` or `note-interface.toml` is read | a traceback | a sentence |
| three sessions and commits of two days | killed at 31 of 49 moments and in 6 halves, from the second session on | the sessions that were drafted are asked about once more, all of them | one summary at most is paid for twice |
| the same | moved at 8 to 53, full at 12 of 14 moments, held when `digest-state.json` is replaced | the vault is away or the disk is full, and the summariser is asked about every session that is left; nothing of it is kept | it stops asking once it can't keep what it paid for |
| the same | held when `git-counted/<day>.json` is replaced | the commits of that day are in the Daily and never again among those counted | the next run counts them |

Three things in the plays were the plays' own, and are cured in `drafts.py`: a transcript has to grow as old as Erudition's files do, else each session has gone on; so have the commits; and Python tries its folder for temp files once in each process, with a name by chance.

## 1. Every moment, after the change

All 19 operations in the four ways: **1,498 plays, no fault, `KNOWN` is empty.** Played on the code after the critic's first round, in parts, each `pytest tests/test_moments.py --moments all -n 2 -k "<part>"`, at a load of 13 to 17 from other builds:

| Part | End of the output |
|---|---|
| the page's decisions | `24 passed in 139.99s` (300 plays) |
| digests of one session, by both accounts | `16 passed in 160.80s` (470) |
| three sessions and the commits of two days | `4 passed in 157.41s` (296) |
| decisions by the tool and the command | `32 passed in 87.54s` (432) |

The third part was red once before, at three moments, with `BlockingIOError: [Errno 35]` at a fork: another build had used up the Mac's processes at 21:47. Played again after that it was green.

`NOT_PLAYED` has one line: the lock on a disk without links (exFAT). A test takes that way.

**Before and after, of the table above:** each of its lines but the second was red, and is cured.

| Fault | Cure |
|---|---|
| a discarded draft comes back | the note decides (D16), read before the summariser is asked and again under the writers' lock |
| summaries paid for twice | each is on the disk before its line, and each session's state right after it. Once the state can't be written, no further summary is asked for; the sessions that are left are owed |
| an empty `digest.lock` | its text is written beside it and takes its place by a link (on Windows by a rename, which replaces nothing there) |
| tracebacks | one line that names the file, and exit 1 |
| counted commits that weren't kept | their days are owed, and counted again |

## 2. The table of the ticket, and a decision meanwhile

`tests/test_digest.py`, `env -u CLAUDE_CONFIG_DIR uv run pytest -q -n 2 tests/test_digest.py`. Before the change `test_the_note_decides_what_became_of_a_draft` was 13 red and 13 green, now all 26 are green. The whole file: 121 passed.

| What | Test |
|---|---|
| the 13 rows, each with a session that is over and one that went on | `test_the_note_decides_what_became_of_a_draft` |
| approved, edited, discarded, moved, deleted or reworded while the summariser is asked | `test_what_is_decided_while_the_summariser_thinks_stays` (6). The stand-in answers only once the decision is made |
| a Daily cut in half beside `merge-running.json`, `MERGE_HEAD`, a rebase or `index.lock` | `test_nothing_is_concluded_from_a_daily_that_git_is_writing` (8): nothing counts as discarded and nobody is asked; with the whole Daily the next run renews it. Since the critic's round nothing is begun either, with the Daily there or not: `test_nothing_is_begun_while_git_is_at_work` (8) |
| a session past midnight whose first run was killed | `test_a_session_that_goes_on_past_midnight_…` (2) |
| two copies after a merge; a line in another day's Daily; one without its `^id`; a dry run; a refused summary | one test each |

Eighteen rules were taken out of the code one at a time, and each time at least one test turned red. One stayed green at first, and its test was sharpened.

## 3. Thirty sessions

A run over thirty sessions, ended before and after each replace, link, delete, fsync, new folder and question to the summariser: 710 moments, in two halves of 355. Then a second run.

```
both halves: 710 moments, asked in both runs together: {30: 590, 31: 120}, wrong: [], 78 s
```

"Wrong" would be a session without exactly one draft, or whose state isn't `pending`. Here the run ends by an exception in one process, and its locks are given to a process that is gone. Real kills are in 1, with three sessions.

## 4. A renewal that was killed, and a person's words

- Killed at each moment, then the session goes on twice: in 1 (`digest a session that went on`, by both accounts, 210 plays), and `test_a_renewal_that_was_killed_isnt_taken_for_a_persons_words`, with a second kill between the two and with a state of before.
- A person's words after a kill before the state was written, for a draft that was new and for one of 0.30.1: in the critic's round below.
- A line that a person changed is there word for word after the session went on twice, and can be approved: `test_a_line_that_a_person_changed_stays_…`.
- With the state of 0.30.1 such a line is renewed, as before, and protected from then on: `test_a_draft_of_a_version_before_…`, and in 6 with the real 0.30.1.

## 5. Files that are held

Each was red first. On the Mac by a stand-in that refuses the file; **on Windows with a file that is really held it is still to be played, by the coordinator.**

| What is held | Now | Test in `test_written_back.py` |
|---|---|---|
| the folder of transcripts, or one project's | `a folder of sessions can't be listed (slug: Permission denied); its sessions wait for the next run`; the next run that can list it starts from where the first one that couldn't did | `test_the_sessions_of_a_folder_…` (2), `test_a_session_that_ended_while_…` |
| a repo's `user.email`, its worktrees | the repo is skipped as failed, not as one without an address, and its days are owed | `test_commits_are_looked_for_again_…` (2) |
| a file of counted commits as it is replaced | its days are owed | `test_commits_whose_count_…` |
| one that stays unreadable for more than a day | doctor warns (`test_doctor.py`, `test_a_day_of_counted_commits_…`, 5) | |
| the template of a Daily (04 raises there) | nothing is written, the summary is kept, the next run drafts it. **The code did so already** | `test_a_daily_isnt_begun_…` |
| a Daily while drafts are decided | `Not found: <id>. 1 Daily note couldn't be read, where it may be: try again`. It said `No pending line` | `test_digest.py`, `test_a_draft_isnt_called_unknown_…` |

Doctor's line: `⚠️ summarizer: .erudition/git-counted/2026-12-01.json can't be read since 2027-01-01, so the digest counts no commits (close the program that holds it, or delete it: a commit of that day that is rebased later then counts once more)`.

## 6. The update

`erudition-mcp==0.30.1` from PyPI in a venv of its own drafts 200 sessions in a made-up vault, with a home of its own. By its commands 40 are approved and 30 discarded. By hand one approved line is deleted from the Log and one waiting line reworded. Then the new version digests, with `last_run` set back 25 days so that it looks at all of them.

```
200 sessions, the new version's first digest: 200 skipped (70 reviewed, 130 unchanged), asked 0, 0.3 s
four went on: 2 updated, asked 2
1,000 sessions, its first digest: 1000 skipped (70 reviewed, 930 unchanged), asked 0, 1.4 s
```

Every Daily is the same byte for byte after the new version's first digest, and 0.30.1 changes nothing when it runs once more on the new state. Both call themselves 0.30.1, since a release alone raises the number; they were started by their paths.

**What the state costs:** to draft 1,000 sessions at once takes 57.9 s where 0.30.1 takes 44.4, one after the other at a load of 16 to 20. On a quieter Mac, before the critic's round, it was 29.8 against 23.0. So about 30 % more, or 7 to 14 ms a session, with a stand-in that answers in milliseconds.

## The critic's first round, on `9ec19e09`

Fail, on three points. Each was put into a test first. On the code as it was, 24 of the 119 tests in `test_digest.py` and 3 in `test_written_back.py` were red. About four of the 24 were red only because the state had no `wrote` yet.

| Point | Red before | Now | Test in `test_digest.py` |
|---|---|---|---|
| a person's words after one kill | a run was killed after the line and before the state, a person changed the line, the session went on: their words were written over | the state knows the line from the summary that is owed, and the person's stays. A killed renewal of a draft of 0.30.1 too | `test_words_of_a_person_after_a_run_that_was_killed_stay`, `test_words_of_a_person_stay_after_a_killed_renewal_of_a_draft_of_a_version_before` |
| a merge keeps two lines of the digest's own | both counted as a person's and stayed for good | the state keeps a sum of 16 characters of each line it wrote for a draft, the last 200. Both are known, and they become one at the next renewal | `test_lines_of_its_own_that_a_merge_kept_become_one_again` (2, a real merge), `test_what_it_wrote_is_kept_for_as_many_renewals_as_it_says` |
| a Daily is missing while git is at work | the digest began a new one, in the way of the merge | git is asked first. While something is under way every session waits | `test_nothing_is_begun_while_git_is_at_work` (8) |
| git is asked only once | a git that began or ended beside the reading wasn't seen | asked before and after each reading, and a changed index counts as well | `test_a_git_that_begins_or_ends_beside_the_reading_is_seen` (2, one of them red) |
| a full disk | one question in each run, for nothing | the state is written once before a run's first question. If that fails, nobody is asked | `test_no_further_summary_is_asked_for_once_one_cant_be_kept` (2) |
| a git that can't be asked | counted as none | counts as at work. A vault or a machine without git goes on as before | `test_a_git_that_cant_be_asked_counts_as_at_work_and_none_doesnt` |
| a Daily without any text | its drafts counted as discarded | says nothing, and the session waits | `test_a_daily_without_any_text_says_nothing` |
| a discarded draft's word | `reviewed`, also for a line that was only gone | `gone from its note` | `test_a_draft_that_is_gone_isnt_called_reviewed` |

**The six breaks that no test saw** have one each, and each break is red now: `test_a_decision_right_before_the_draft_is_written_isnt_undone`, `test_that_a_draft_is_gone_is_said_only_once_no_other_writer_is_at_work`, `test_a_session_that_waited_for_git_is_looked_at_by_a_run_that_comes_much_later`, `test_a_refused_draft_that_is_deleted_by_hand_doesnt_come_back`, `test_a_draft_that_was_found_again_stays_in_its_day_past_midnight`, and in `test_written_back.py` `test_commits_are_looked_for_again_…` with git's exit code 128.

**The critic's own plays on the new code:**

- A disk of 20 MB that was really full, 24 KB free: five runs asked nobody, where five were asked before. Each run says `No space left on device; 1 of the sessions wait for the next run`.
- Checkouts beside the digest, 410 of them: 331 looks wait, 8 find the draft, none calls it discarded.
- The words after a kill are kept, the two lines become one, an empty Daily waits, and a merge that is undone brings the whole Log back.

## 7. What the moments cost a pull request

In [moments-cost.md](moments-cost.md).

## Further runs

- On the last code: `test_digest` with `test_code_rules` `240 passed`; `test_written_back`, `test_digest_logged`, `test_pending`, `test_verdicts` `211 passed`; `test_gitsource`, `test_doctor`, `test_digest_hooks`, `test_ui_drafts`, `test_transcript` `222 passed, 1 skipped`; `test_hooks`, `test_home`, `test_smoke`, `test_random_kills`, `test_model_concurrency`, `test_health`, `test_doctor_json`, `test_server_scope` `347 passed`; `tests/test_ui_static.py -k sentence` `2 passed`; `mypy erudition` `Success: no issues found in 91 source files`; `ruff check` clean.
- Three seeds of `stalls` for the tests that wait (`-p stalls --stalls=1`, `2`, `3`, `-k "lock or thinks or right_before or other_writer or soon_done or beside_the"`): `23 passed` each.
- **Not run whole here:** `test_canary.py` and `test_canary_v6.py`, which take about nine minutes on this Mac. Of them `-k "draft or pending or digest or sweep or both"`: `18 passed`. CI runs them all.

## Listed, and not to be seen

- **Commit lines lowered or doubled by an interruption:** never, at 277 moments with commits of two days.
- **An approved or edited draft that comes back:** at no moment, before the change neither.

## Decisions of the builder

1. A decided draft whose Daily can't be read counts as decided, as before; an error for each of them would come with every digest.
2. Two lines with one id become one when the digest wrote both. When one of them isn't its own, both stay until it is decided. An older line of its own that a person puts back counts as its own.
3. While git is at work every session waits, also one without a draft (the coordinator's decision; mine was the opposite). A merge that waits for a person for days therefore holds the drafts back for days, and the digest says `waiting for git`.
4. "The digest can't be told of …, so they may be drafted again" isn't said any more: the digest reads the decision in the note.
5. Doctor's warning stands under the check `summarizer`. An ID of its own (`digest`) would be clearer and needs one line in `tests/test_doctor_json.py`, which isn't among this ticket's files.
6. A run waits up to 2 seconds in all for a git that is at work, since a commit at a session's end runs beside the digest and is soon done. My addition: `test_a_git_that_is_soon_done_is_waited_for`.
7. 200 sums a draft are enough: a merge brings back lines from when the two machines last met, so what counts is the renewals between two syncs. 200 are 4 KB. After more, an older line counts as a person's and stays.
8. "Gone from its note" is read from this machine's `verdicts.jsonl` and isn't kept in the state. A draft that was discarded on the other machine reads so too.
9. What the digest asks git stands in `digest.py`, since `git_utils.py` isn't among them either.

## Lines for the backlog

- **To strike:** of "More of the same, found by v22/09's readers" the draft called unknown while its Daily is held, the `git-counted` file that holds all commit lines (doctor names it now; the lines still wait), and the repo whose `user.email` couldn't be read. Of "A lock file whose holder was killed" the digest.
- **New: after 60 days the state forgets a draft.** A session that goes on then and whose draft was discarded gets a new one, in the Daily of the day it ended. As before.
- **New: a summary that is paid for and killed between the answer and the disk** is asked for once more: one for each kill, as the ticket counts it.
- **New: an id anywhere in the note counts as approved.** A draft whose line stands under a second pending heading further down, or under `## Notes`, is taken for reviewed and isn't renewed.
- **New: a `state.lock` that is held holds up the others.** The digest waits 10 seconds for it while it has the vault's lock, and no other writer gets on meanwhile.
- **New: when the folder of Dailies is changed in the interface,** a session that goes on gets its draft once more in the new folder, and the old one stays where it was.
- **New: a draft that git takes back before it was committed** (a hard reset, a stash that is dropped) counts as discarded and doesn't come back.
- **New: a Daily that is cut off while git shows no sign of work** counts the same way, until the line is back.
- **New: `append_log_line` doesn't ask about git** when a Daily is missing, so it still begins one in the middle of a merge. 06 cures it in the undo (`plan.md`, Amendments). The digest's commit lines wait, see below.
- **New: a template that stays held costs 5 seconds for each day of which a Daily is to be begun**, at every digest, under the writers' lock (with 04).

## The critic's second round, on `cb4b172c`: pass

All three points of the first round held: 82 kills with a person's words, 159 made-up histories of two clones, 2,067 checkouts beside the reading. What it named before 0.31.0 was done after the merge:

- **A commit line began a Daily that a cut-off merge had taken away,** and the undo then left that file. Now it waits while git is at work and the Daily isn't there, is owed, and the run says `git repos skipped: <project> (waiting for git)`. `test_a_commit_line_begins_no_daily_while_git_is_at_work` was red before. Into a Daily that is there it is written as before.
- **Five breaks that stayed green** have a test, each red with its break put in: `test_what_one_failed_write_left_is_looked_at_by_a_run_that_comes_much_later`, `test_what_it_wrote_is_kept_for_as_many_renewals_as_it_says` (the last ones, not the first), `test_a_draft_whose_run_was_killed_is_known_though_its_session_logged_itself_since`, `test_a_decided_draft_whose_daily_is_held_is_no_error`, `test_a_draft_that_a_merge_left_waiting_beside_its_line_in_the_log_is_an_approved_one`.

GitHub played `cb4b172c` at every moment on Linux and Windows, all green (run 53308082165).

## What may differ on Windows and Linux

- Windows makes the lock by a rename, so that moment is another event, and a rename under a reader's hand is tried again for a second.
- `tests/operations/drafts.seen` was written on the Mac. The lines of `digest.py _run_lock` are taken out by hand, since that function doesn't write any more; `_has_taken_its_place` and `_is_made` have to show on both other systems.
- The tests of a folder that can't be listed refuse it by `os.listdir` and `os.scandir`, which is what `Path.iterdir` calls from Python 3.11 on.
- On exFAT or a network disk without links the lock is made in two steps, as before, and can be left without a name.
