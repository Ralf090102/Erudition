# v26/02 saved-answers: the seven checks

Run on 2027-01-02 on the Mac (16 GB, Darwin 27.3), from the branch of this ticket, with what the critic's first round asked for. All tests are in `tests/test_threads.py` and run as `env -u CLAUDE_CONFIG_DIR uv run pytest -q -n 2 tests/test_threads.py -k <keywords>`. The saved answers there are files that a stand-in writes as Claude Code would; that Claude Code still names and places them so isn't shown by them. Other builds were running on the Mac (load 13 to 45), so the times here are long ones.

After the last change:

- `tests/test_threads.py`, `tests/test_thread_hook.py`, `tests/test_code_rules.py`: `355 passed in 164.26s`.
- `test_canary_v6`, `test_hooks_scope`, `test_canary`: `335 passed in 512.06s`. `test_hooks`, `test_hook_loads`, `test_doctor_reach`, `test_hook_inputs`: `252 passed in 132.63s`.
- The new and changed tests that wait, with `-p stalls` and the seeds 1, 2 and 3: `26 passed` each.
- `ruff check` on the changed files passes.

## Red before the change

The tests of this file against `threads.py` and `hook_start.py` as they were (with the one new constant the fixture sets added): `42 failed, 189 passed`. Among them both kill tests:

    E   AssertionError: killed before event 0:
    E   assert ['projects/-code/session/tool-results/mcp-t3-code-t3_thread_read-1-abc.txt'] == []

## After the critic's first round

Each test was run against the code as it was before the cure.

| Point | Test | Red |
|---|---|---|
| 1. A held list is taken for an empty one | `held_list_empties_nothing` (a linked machine's open thread, its own `t3_queue` answer) | `assert b'' == b'{"thread": ...ition": null}'` and `assert b'' == b'{"items": [...ursor": null}'`: both answers emptied |
| | `held_list_leaves_the_look_out` | `assert (b'{\n "thread...is shown."\n}' == b'{"thread": ...ition": null}'`: judged at that start |
| 2. Answers that can't be cleared starve the older ones | `starves_none` | `where False = all(...)`: the older ones stayed raw |
| | `tried_in_turn` | `assert (b'WORK-' not in b'{"thread": ...` |
| 3. "Not there" at the read notes a listed file as dealt with | `says_not_there[still listed]` | no line: `assert ("⚠️ A saved answer about other threads couldn't be cleared: ..." in [...])` |
| 4. A date in the future | `ten_minutes[dated in a month]` | the file was as before |

The filter's own write to the list (`_keep_dealt`) did not take a held file for empty: it reads with `json_to_change`, which raises `Held`, and writes nothing. `held_list_for_no_empty` holds that and was green before.

Tests where the code was right, each run against a variant broken on purpose (`-n 0`, a process group of its own with a limit of time and memory; no process of it was left):

| Variant | Red |
|---|---|
| A link is taken as a file | `never_followed[file]`, `[tool-results]` |
| Links are followed at the read | the same two |
| Any note is taken for the filter's | `note_of_t3_codes_own_is_not_taken[conversation only]` |
| A folder with a held leftover is recorded as clean | `cant_be_deleted` |
| Those that can't be cleared go last but take no turns | `tried_in_turn` |
| No line for one there was no time for | `starves_none` |

The critic's trials, run again: the link is kept, the older answers are cleared at the second start, the held list changes no size, the "not there" read gives the line, the future date is cleared. Unchanged, as expected: more than 500 answers in one session (`q6`, `p6`: those that fell off the list are the newest, so they come first again), and a raw answer that carries a note in the filter's own words with only messages in it (`p12`).

## 1. Killed at each file event

`-k wherever_the_filter_is_killed`: `2 passed`.

`erudition hook thread-filter` runs as a process of its own that ends with `os._exit` before its nth file event (open, rename, remove, mkdir, truncate, below the test's folder), for every n until it ends by itself. A start follows, eleven minutes later by the file's time. Two answers: a closed thread of another account, and one that can't be filtered. No file below the account's folder held a word of the thread after any of them. The first had 20 kill points, 11 of which left the file raw and 9 already filtered; the test fails if no kill lands on one side of the replacing.

## 2. Held at the replace

`-k held_answer`: `4 passed`.

The stand-in refuses `os.replace` onto the file (and, in a second case, the read too), as Windows would; a really held file isn't tried. While held, each of two starts says `⚠️ A saved answer about other threads couldn't be cleared: <path>. Delete that file.`; the start after it is free clears it and says nothing.

## 3. Filtered once, looked at again without the list

`-k "keeps_its_content or form_the_filter_writes"`: `25 passed`. Each of the six tools with an own, an open and a closed thread, and the seven forms the filter writes for a linked machine or an unknown thread.

**Where it doesn't hold as written:** `t3_queue` and `t3_pending_request` answers never name their thread (checked in the installed app's schemas: `{items, nextCursor}`, `{queuedRunId, text, truncated}`, `{requestIds}`, `{requestId, questions}`). So an own or an open one, which the filter left unchanged, is emptied when it is looked at again without the list, by behaviour 4 ("an answer that names no thread is emptied"). A closed one keeps its bytes, since it holds the filter's note. So 4 of the 18 cases are emptied and the other 14 keep their bytes. The test asserts exactly this.

## 4. The edge cases

`-k` over the edge cases' tests: `84 passed`.

| Edge case | Test |
|---|---|
| Config folder missing, a link, can't be listed | `without_a_config_folder`, `config_folder_that_is_a_link`, `cannot_be_listed` |
| A folder that leads into another account's | `another_accounts` (left alone, nothing written) |
| A folder named like an answer, a named pipe, another tool's answer | `named_like`, `named_pipe`, `another_tool` |
| A link that leads out, at the file, `tool-results`, session and project | `never_followed`: the file outside is unchanged |
| 5,000 sessions | check 6 |
| A file held by another program | check 2 |
| Two starts at once | `two_starts` (two processes, 20 answers) |
| The list damaged, held, or a folder (refused as this machine and as Windows refuse it) | `damaged_list`, `held_list`, `list_that_is_a_folder` |
| Answers that stay unclearable; a read that says "not there" | `starves_none`, `tried_in_turn`, `says_not_there` |
| A raw answer with a note of T3 Code's own | `note_of_t3_codes_own` |
| A leftover that can't be deleted | `cant_be_deleted` |
| More than 500 names | `newest_500` |
| An account approved since | `approved_since` |
| An answer of a linked machine's question, or without a thread's id, looked at by a session with a thread of its own | `not_taken_from_the_session` (8 forms): no word left, map of projects unchanged |
| The session's own thread, run by another account | `counts_for_nothing` |

## 5. Nine and eleven minutes

`-k ten_minutes`: `4 passed` (just written, nine, eleven, dated a month ahead). Also what an older release's killed filter left beside an answer (`<answer>.<number>.tmp`): kept at nine minutes, deleted at eleven.

## 6. 5,000 session folders

`pytest -m speed -n 0 tests/test_threads.py`: `1 passed` (limit 0.050 s). Before the critic's round it took 0.015 s. The listing is unchanged; timed again with other builds running, the third to the eighth look took 32 to 47 ms.

100 projects of 50 sessions, three of four with a `tool-results` folder, 100 of them with an answer that was dealt with before. This is the look itself, once the folders' change times are recorded; the test is not held on Windows.

| Look | Time |
|---|---|
| The first one, with no list (measured once, not held) | 144 ms |
| The second | 22 ms |
| From then on | 11 to 15 ms |
| A prototype that lists every `tool-results` folder at each start | 92 to 142 ms |

The list file is 266 KB at that size.

## 7. The real saved answers of the work account

Run before the critic's round and not again: there was no saved answer for its changes to act on. A trial that only lists and reads the real folder; judging would run on copies in a temp folder. Numbers only.

| | |
|---|---|
| Session folders | 369 |
| With `tool-results` | 273 |
| Files in them | 1,073 |
| Of a T3 Code server | 68 |
| Saved answers of the six filtered tools | 0 |
| Left beside an answer by a killed filter | 0 |
| **Would change** | **0 of 0** |
| Walking and listing every folder, best of 5 | 14.1 ms |

So this account had nothing to judge, and the trial says nothing about how real answers are judged. Among the saved files is one answer of `t3_thread_list`, which isn't one of the filtered tools.

## On the PC

Windows 11 Pro 10.0.26300 with Defender on, 2027-01-02, at 1bf1e8f1. Made-up sessions, each with the saved results of the speed test; two runs of each size.

| Sessions | First look | Least of five later ones |
|---|---|---|
| 400 | 49 and 63 ms | 12 ms |
| 1,000 | 107 and 118 ms | 29 ms |
| 5,000 | 529 and 537 ms | 132 and 134 ms |

The listing of this account's real folder there (104 sessions in 102 projects) took 13 ms, where a start on an empty made-up vault takes 403 to 424. So the listing gets no limit of its own.

## The critics

Round 1 (d880f70f): **fail**, three points: a list held for a moment was taken for an empty one, so two answers that were the account's own were emptied; answers that can't be cleared used up each start's 200 ms, and five older ones behind them stayed raw unsaid; a file that is listed but reads as "not there" was noted as dealt with. All three cured at 1bf1e8f1, with a date in the future and three tests.

Round 2 (1bf1e8f1, another critic): **pass**. Eleven breaks of the cures each went red. Two of its remarks were cured by the coordinator afterwards, each with a test that was red before: the 200 ms began before the listing, so a slow listing left time for one answer only; and a list in a folder that can't be looked into counted as none. The rest is in `specs/backlog.md`.

The release's reviewer (676dce94): **not yet**, one point. The same fault as the first one of round 1, in the two files that an answer is judged by: with the map of projects or T3 Code's settings held for a single read, or the settings half written, the account's own answer counted as nobody's and was emptied (3,117 bytes to 0). Now both are read once before the first answer is touched, and if either can't be read, the look is left out at this start. The test was red in all three cases before.

A fresh look at that cure alone (d53fd572): **release**. It found three rarer relatives: an answer that can't be read for over 20 ms, this machine's name when `scutil` fails, and git when it gives no answer five times. The first two go to ticket 06, which plays the look at every moment; the third is in the backlog.
