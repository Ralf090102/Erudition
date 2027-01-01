# v26/02 saved-answers: the seven checks

Run on 2027-01-02 on the Mac (16 GB, Darwin 27.3), `-n 3`, from the branch of this ticket. All tests are in `tests/test_threads.py` and run as `env -u CLAUDE_CONFIG_DIR uv run pytest -q -n 3 tests/test_threads.py -k <keywords>`. The saved answers there are files that a stand-in writes as Claude Code would; that Claude Code still names and places them so isn't shown by them.

After the last change: `tests/test_threads.py`, `tests/test_thread_hook.py` and `tests/test_code_rules.py` together, `342 passed in 95.74s`. Before the last test-only changes, also `test_hooks_scope`, `test_canary_v6`, `test_canary`, `test_hooks`, `test_hook_loads`, `test_doctor_reach` and `test_hook_inputs`: `534 passed in 285.71s`. `ruff check` on the three changed files passes.

## Red before the change

The tests of this file against `threads.py` and `hook_start.py` as they were (with the one new constant the fixture sets added): `42 failed, 189 passed`. Among them both kill tests:

    E   AssertionError: killed before event 0:
    E   assert ['projects/-code/session/tool-results/mcp-t3-code-t3_thread_read-1-abc.txt'] == []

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

`-k` over the edge cases' tests: `83 passed`.

| Edge case | Test |
|---|---|
| Config folder missing, a link, can't be listed | `without_a_config_folder`, `config_folder_that_is_a_link`, `cannot_be_listed` |
| A folder that leads into another account's | `another_accounts` (left alone, nothing written) |
| A folder named like an answer, a named pipe, another tool's answer | `named_like`, `named_pipe`, `another_tool` |
| A link that leads out, at the file, `tool-results`, session and project | `never_followed`: the file outside is unchanged |
| 5,000 sessions | check 6 |
| A file held by another program | check 2 |
| Two starts at once | `two_starts` (two processes, 20 answers) |
| The list damaged, held, or a folder | `damaged_list`, `held_list`, `list_that_is_a_folder` |
| More than 500 names | `newest_500` |
| An account approved since | `approved_since` |
| An answer of a linked machine's question, or without a thread's id, looked at by a session with a thread of its own | `not_taken_from_the_session` (8 forms): no word left, map of projects unchanged |
| The session's own thread, run by another account | `counts_for_nothing` |

## 5. Nine and eleven minutes

`-k ten_minutes`: `2 passed`. Also what an older release's killed filter left beside an answer (`<answer>.<number>.tmp`): kept at nine minutes, deleted at eleven.

## 6. 5,000 session folders

`pytest -m speed -n 0 tests/test_threads.py`: `1 passed`, `it took 0.015 s, the limit on this machine is 0.050 s`.

100 projects of 50 sessions, three of four with a `tool-results` folder, 100 of them with an answer that was dealt with before. This is the look itself, once the folders' change times are recorded; the test is not held on Windows.

| Look | Time |
|---|---|
| The first one, with no list (measured once, not held) | 144 ms |
| The second | 22 ms |
| From then on | 11 to 15 ms |
| A prototype that lists every `tool-results` folder at each start | 92 to 142 ms |

The list file is 266 KB at that size.

## 7. The real saved answers of the work account

A trial that only lists and reads the real folder; judging would run on copies in a temp folder. Numbers only.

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
