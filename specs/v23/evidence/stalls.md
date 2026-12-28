# What the pauses found (v23/17)

`pytest -p stalls --stalls=<seed>`, Ubuntu with Python 3.15 where nothing else is said.

## The four known ones, and the fifth

Seeds 1 to 100 for each, before the cures (714997bf) and in 0.25.0:

| Row of the prd | Before | 0.25.0 | The same seed again, ten times on the Mac |
|---|---|---|---|
| 1, a file that counts as freshly written | all 100 | none | seed 1: 10 |
| 2, a thread joins a group | 31 and 45 | none | 31: 10, 45: 10 |
| 3, the walk's path of a group | 17, 24, 32, 33, 56, 92, 93, 95 | 12, 24, 33, 77, 92, 95: the fifth | 92: 10; 17: 5 |
| 4, documents of one look | 19 of them | none | 1: 10 |

With the fifth cured, row 3's two paths fall for none of the hundred. Under load alone (five copies at once, 20 runs each) none of the four fell once.

## Five seeds over the whole suite

About 18,500 tests for each seed, 17 to 22 minutes a shard. What fell, each judged by whether it is true of Erudition as released. **Nothing was lost and no account was told too much in any of them.**

| Test | Seeds | What it took for granted | Cure |
|---|---|---|---|
| `test_changes.py::test_ten_tabs_share_one_build_while_a_note_changes` | 1, 2, 4, 5 | that ten questions come within the second that one look serves | a build for each look, counted by the time that went by |
| `test_ui_live.py::test_t3_code_that_knows_later_is_asked_again_a_few_times_and_not_too_often` | 1, 5 | that three tries fit into the 2 s it looked on: the third came 2.02 s in, and the question after it was then taken for a fourth that came too soon | it asks until the third try, by the server's own clock, and then once more with the third long ago |
| the same test and three beside it | none; 03's runs under load | that the first round of T3 Code's threads was over once 100 looks went by | they wait until the round asked about both threads. Behind it a small fault of Erudition's: a server whose watch began late asked T3 Code twice for one wish (`T3Watch._run`), which is cured |
| `test_page_data.py::test_a_done_threads_word_holds_until_it_writes_and_only_while_the_watch_looks` | 1, 5 | that a round and the question after it lie within 0.3 s | the test moves the clock and waits for nothing |
| `test_inputsread.py::test_asked_again_with_nothing_changed_it_reads_nothing` | 3, 5 | that the first answer is there at once and not "reading" for a moment | the builds are counted from the first full answer on |
| `test_door.py::test_with_anything_else_between_tailscale_and_the_door_it_opens_nothing` | 2 | that `tailscale` answers within the 1 s that the test set for the one case in which it is silent | the short limit is for that case alone, and so in the test beside it |
| `test_doctor_summarizer.py::test_an_unreadable_help_warns` | 3 | the same of `claude --help` | the same |
| `test_syncing.py::test_a_turn_with_nothing_to_send_never_asks_the_network` | 4 | that git takes no time | git's own time is taken off what the turn may wait, and the turn may ask git twice |
| `test_model_concurrency.py::test_writers_never_lose_an_acknowledged_write` | 2, 4 | nothing: it starts hundreds of programs, and with each a second late it ran into pytest's 300 s | the plugin's: slow programs cost a test a minute at most |
| `test_render_installed.py::test_cli_versions`, `test_doctor_summarizer.py::test_a_claude_that_cannot_start_warns_the_summarizer_and_fails_mcp`, `test_summarise.py::test_a_summarizer_that_cannot_start_falls_back` | 1, 2, 5 | nothing: a file that is no program was run as a script by the shell that delayed it | the plugin's: such a file gets no pause |

Each passes three times with the seeds it had fallen for.

## Five other seeds, 6 to 10, with those cures in

| Test | Seeds | What it took for granted | Cure |
|---|---|---|---|
| `test_changes.py::test_only_the_thread_that_started_is_looked_up_when_one_does` | 6 | that the two watches over T3 Code, which look every thread up at their own pace, are through before it counts | it counts what the page's question looks up |
| `test_changes.py::test_what_is_built_again_and_again_without_a_change_doesnt_make_the_server_look_more_often` | 9 | that things stand still 0.6 s later, by its own clock | it asks until the server itself takes them for unchanged |
| `test_pins.py::test_the_time_limit_is_for_the_whole_request` | 10 | that PyPI's slow answer ends by itself alone, and not because Erudition gave it up | only an answer that came to its own end counts as one |
| `test_updates.py::test_a_look_that_fails_is_said_in_health_alone` | 10 | that an answer of the page within 1.5 s didn't wait for PyPI, and a slower one did | a test of its own: PyPI is silent until the page has answered |
| `test_changes.py::test_a_thread_leaves_the_list_when_its_idle_hours_are_over` | 6, 8, 10 | that two questions are through within the 1.5 s before the idle hours end | a minute before they end, which the test's clock then passes; an answer is judged by when its question was asked |
| `test_vaultscan.py::test_notes_that_stay_in_use_are_waited_for_together_and_once` | 7 | that nothing but the notes in use holds a look up: a lock came 0.98 s late, and the look had 0.8 s | that they are waited for together is told by how often each was tried |

Each still fails when what it tests is broken: each build counts as a change, nothing that was looked up is kept, the limit isn't for the whole request, the page waits for PyPI, a thread leaves a second early or 2.5 s late (by its last record, and by its file), each note is waited for by itself. The review of this ticket broke the first ten again and found that three had lost something with their cure: that an account's question doesn't wait for another account's thread, that a question waits for T3 Code's word no longer than it should, and that a fourth try doesn't come late either. All three hold it again; the second does so by the clock and carries `own_clock`. None is left for the backlog, so the mark `falls_when_stalled` that the prd planned for such tests went out again.

## All ten again, with every cure in

29 of the 30 shards were green. Seed 9 found one more, which it hadn't the first time (two threads can swap places between two runs):

| Test | Seed | What it took for granted | Cure |
|---|---|---|---|
| `test_inputsread.py::test_a_question_left_unanswered_long_ago_is_a_new_one` | 9 | that the sessions are placed within the half second for which a question waits, so that the first question has them read | it asks until one is being read, as a page does |

It falls with seed 9 in 3 of 3 tries on the Mac, passes with the cure in 3 of 3 and with seeds 1 to 10, and still fails when a round never ends.

## A planted one

A test with sixty waits that lets none take 0.04 s, alone in the workflow on a throwaway branch: all three shards red and `Stalls` with them. Its message, the same as on the Mac with that seed:

```
seed 2, 1 pauses
  wait at tests/test_planted.py:168, pass 1: 0.34 s
again: uv run pytest -p stalls --stalls=2 tests/test_planted.py::test_it_takes_a_fast_machine_for_granted
```
