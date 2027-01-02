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

All 19 operations in the four ways: **1,439 plays, no fault, `KNOWN` is empty.** Played in parts, each `pytest tests/test_moments.py --moments all -n 2 -k "test_every_moment and (<part>)"`:

| Part | End of the output |
|---|---|
| one session, new and gone on | `8 passed in 44.53s` (197 plays) |
| three sessions and the commits of two days | `4 passed in 93.84s` (277) |
| discards, and the second account's digests | `28 passed in 98.71s` (469) |
| approving and editing | `20 passed in 65.37s` (266) |
| the second account's decisions | `24 passed in 112.48s` (345, 115 of them counted above too) |

After these, only the words changed that `resolve_pending` says while a Daily is held. The 142 plays of a held file by the tool and the command were played again: `8 passed in 23.04s`.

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

`tests/test_digest.py`, `env -u CLAUDE_CONFIG_DIR uv run pytest -q -n 2 tests/test_digest.py`. **Before the change `test_the_note_decides_what_became_of_a_draft` was 13 red and 13 green, now all 26 are green.**

| What | Test |
|---|---|
| the 13 rows, each with a session that is over and one that went on | `test_the_note_decides_what_became_of_a_draft` |
| approved, edited, discarded, moved, deleted or reworded while the summariser is asked | `test_what_is_decided_while_the_summariser_thinks_stays` (6). The stand-in answers only once the decision is made |
| a Daily cut in half beside `merge-running.json`, `MERGE_HEAD`, a rebase or `index.lock` | `test_nothing_is_concluded_from_a_daily_that_git_is_writing` (8): nothing counts as discarded and nobody is asked; with the whole Daily the next run renews it |
| a session past midnight whose first run was killed | `test_a_session_that_goes_on_past_midnight_…` (2) |
| two copies after a merge; a line in another day's Daily; one without its `^id`; a dry run; a refused summary | one test each |

Eleven rules were taken out of the code one at a time, and for each at least one test turned red. Three stayed green at first. Two of them got a test of their own (a decision while the summary is refused; no further summary once one can't be kept). The third was a rule that nothing needs, and it is gone: the lines that a renewal replaces aren't kept.

## 3. Thirty sessions

A run over thirty sessions, ended before and after each replace, link, delete, fsync, new folder and question to the summariser: 703 moments. Then a second run.

```
part 0: 703 moments in all, 352 played, asked in both runs together: {30: 291, 31: 61}, wrong: [], 58 s
part 1: 703 moments in all, 351 played, asked in both runs together: {31: 61, 30: 290}, wrong: [], 58 s
```

"Wrong" would be a session without exactly one draft, or whose state isn't `pending`. Here the run ends by an exception in one process, and its locks are given to a process that is gone. Real kills are in 1, with three sessions.

## 4. A renewal that was killed, and a person's words

- Killed at each moment, then the session goes on twice: in 1 (`digest a session that went on`, by both accounts, 210 plays), and `test_a_renewal_that_was_killed_isnt_taken_for_a_persons_words`, with a second kill between the two and with a state of before.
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
old: sessions: 200 pending, 0 updated, 0 skipped, 0 refused
decided by the old one: {'approved': 40, 'discarded': 30, 'pending': 130}
new: sessions: 0 pending, 0 updated, 200 skipped (70 reviewed, 130 unchanged), 0 refused 0.1 s, asked 0
states after it: {'approved': 40, 'discarded': 30, 'pending': 130}
four went on: sessions: 0 pending, 2 updated, 198 skipped (70 reviewed, 128 unchanged), 0 refused asked 2
the old one again: sessions: 0 pending, 0 updated, 200 skipped (70 reviewed, 130 unchanged), 0 refused
```

Every Daily is the same byte for byte after the new version's first digest, and after 0.30.1 ran once more on the new state. With 1,000 sessions the same: the first digest takes 0.6 s and asks for nothing. Both call themselves 0.30.1, since a release alone raises the number; they were started by their paths.

**What the state costs:** to draft 200 sessions at once takes 4.7 s where 0.30.1 takes 4.3, and 1,000 take 29.8 s where it takes 23.0. The stand-in answers in milliseconds, a real one in half a minute.

## 7. What the moments cost a pull request

In [moments-cost.md](moments-cost.md).

## Further runs

- `tests/test_code_rules.py` `119 passed`; `tests/test_ui_static.py -k sentence` `2 passed`; `mypy erudition` `Success: no issues found in 91 source files`; `ruff check` clean.
- Three seeds of `stalls` for the tests that wait (`-p stalls --stalls=1`, `2`, `3`, `-k "lock or thinks or renewal"`): `21 passed` each.
- The files of the changed modules, and `test_random_kills`, `test_smoke`, `test_hooks`, `test_home`, `test_health`, `test_doctor_json`, `test_model_concurrency`, `test_server_scope`: green.
- **Not run whole here:** `test_canary.py` and `test_canary_v6.py`, which take about nine minutes on this Mac. 123 of their tests passed before I ended that run, and after the merge of the plan's branch the 11 that sweep both accounts or take out a filter of drafts. CI runs them all.

## Listed, and not to be seen

- **Commit lines lowered or doubled by an interruption:** never, at 277 moments with commits of two days.
- **An approved or edited draft that comes back:** at no moment, before the change neither.

## Decisions of the builder

1. A decided draft whose Daily can't be read counts as decided, as before; an error for each of them would come with every digest.
2. Two different lines with one id, of which one isn't the digest's, count as changed by a person: both stay until it is decided. Two that are the same become one.
3. Git at work holds back only what the digest would conclude from a missing line. A session without a draft gets its draft meanwhile, since a merge can wait for a person for days.
4. "The digest can't be told of …, so they may be drafted again" isn't said any more: the digest reads the decision in the note.
5. Doctor's warning stands under the check `summarizer`. An ID of its own (`digest`) would be clearer and needs one line in `tests/test_doctor_json.py`, which isn't among this ticket's files.
6. `_is_git_at_work` stands in `digest.py`, since `git_utils.py` isn't among them either.

## Lines for the backlog

- **To strike:** of "More of the same, found by v22/09's readers" the draft called unknown while its Daily is held, the `git-counted` file that holds all commit lines (doctor names it now; the lines still wait), and the repo whose `user.email` couldn't be read. Of "A lock file whose holder was killed" the digest.
- **New: after 60 days the state forgets a draft.** A session that goes on then and whose draft was discarded gets a new one, in the Daily of the day it ended. As before.
- **New: a summary that is paid for and killed between the answer and the disk** is asked for once more: one for each kill, as the ticket counts it.
- **New: a template that stays held costs 5 seconds for each day of which a Daily is to be begun**, at every digest, under the writers' lock (with 04).

## What may differ on Windows and Linux

- Windows makes the lock by a rename, so that moment is another event, and a rename under a reader's hand is tried again for a second.
- `tests/operations/drafts.seen` was written on the Mac. The lines of `digest.py _run_lock` are taken out by hand, since that function doesn't write any more; `_has_taken_its_place` and `_is_made` have to show on both other systems.
- The tests of a folder that can't be listed refuse it by `os.listdir` and `os.scandir`, which is what `Path.iterdir` calls from Python 3.11 on.
- On exFAT or a network disk without links the lock is made in two steps, as before, and can be left without a name.
