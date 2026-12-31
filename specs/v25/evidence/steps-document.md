# 02: the steps as a document of the page

Run on the Mac on 2026-12-31, beside other work, each file with `env -u CLAUDE_CONFIG_DIR uv run pytest -q -n 1 <file>`. `updates.install` makes the document, `/api/install` gives it.

## The final form, for ticket 03

`GET /api/install`, with a login's key like `/api/home`, at both of the page's addresses. The topic is `install`, for `/api/changes` and `live.js`. Every key is always there.

| Key | |
|---|---|
| `state` | `installing`, `failed`, `not back`, `done` or `none` |
| `to`, `from` | versions. `from` can be null where nobody knows the one before |
| `back` | whether the run goes back to an older version |
| `at` | when the run began, with milliseconds and the offset; null where nobody knows |
| `steps` | null where nobody knows them, else each step in its order: `key`, `done`, `seconds` |
| `again` | the version is made a second time, without uv's cache |
| `why` | of `failed` and `not back`: the reason, as Home's line has it |
| `left` | of `done`: `account` and its `to_do`, each with a `line` to read and a `command` to copy; empty where nothing is left |
| `details` | of `failed` and `not back`: the text for "Copy details". Its reason is the one that a work account is told, for the owner too, with a line that names `.erudition/upgrade.log` where the command said more |

- The keys of the steps: `published`, `fetched`, `installed`, `checked`, `in use`, `page`, `tidied`. Going back has the last four. A version that is there already has no `installed`: after a click the document has seven steps until the run has written its record, and then six. The step can join again in the middle of a run.
- The step at work, or the one that failed, is the first with `done` false.
- `seconds` is null for a step that isn't done, and for `tidied` where the run ended before it could write that down.
- `at` moves once by up to a second, early in a click's run: until the run has written its record, it is the moment of the click.
- `steps` is null while a run from a terminal works that writes none, and for a failure without a record. The window then has the state and the reason alone.
- While the new version's page takes over, the question fails as every other does; the next server says the same of the same run.

`installing`, just clicked:

```json
{"state": "installing", "to": "0.23.0", "from": "0.22.0", "back": false, "at": "2026-12-31T05:40:43.413+00:00",
 "steps": [{"key": "published", "done": false, "seconds": null}, {"key": "fetched", "done": false, "seconds": null},
           {"key": "installed", "done": false, "seconds": null}, {"key": "checked", "done": false, "seconds": null},
           {"key": "in use", "done": false, "seconds": null}, {"key": "page", "done": false, "seconds": null},
           {"key": "tidied", "done": false, "seconds": null}],
 "again": false, "why": null, "left": [], "details": null}
```

`installing`, two steps later: the same with `"at": "2026-03-10T08:59:58.250+01:00"`, and `{"key": "published", "done": true, "seconds": 0.412}, {"key": "fetched", "done": true, "seconds": 1.103}` as the first two.

`failed`:

```json
{"state": "failed", "to": "0.23.0", "from": "0.22.0", "back": false, "at": "2026-03-10T08:59:58.250+01:00",
 "steps": [{"key": "published", "done": true, "seconds": 0.412}, {"key": "fetched", "done": true, "seconds": 1.103},
           {"key": "installed", "done": true, "seconds": 2.31}, {"key": "checked", "done": false, "seconds": null},
           {"key": "in use", "done": false, "seconds": null}, {"key": "page", "done": false, "seconds": null},
           {"key": "tidied", "done": false, "seconds": null}],
 "again": false, "why": "its MCP server doesn't answer", "left": [],
 "details": "Erudition 0.23.0 wasn't installed: its MCP server doesn't answer. 0.22.0 is still in use.\nBefore: 0.22.0\nBegan: 2026-03-10 08:59:58 +01:00\nSystem: macOS-27.3-arm64-arm-64bit-Mach-O, Python 3.15.2\n\npublished: 0.4 s\nfetched: 1.1 s\ninstalled: 2.3 s\nchecked: failed\nin use: not begun\npage: not begun\ntidied: not begun\n"}
```

`not back`:

```json
{"state": "not back", "to": "0.21.0", "from": "0.22.0", "back": true, "at": "2026-03-10T08:59:58.250+01:00",
 "steps": [{"key": "checked", "done": false, "seconds": null}, {"key": "in use", "done": false, "seconds": null},
           {"key": "page", "done": false, "seconds": null}, {"key": "tidied", "done": false, "seconds": null}],
 "again": false, "why": "its doctor fails what the version before didn't", "left": [],
 "details": "Erudition 0.21.0 isn't in use again: its doctor fails what the version before didn't. 0.22.0 is still in use.\nBefore: 0.22.0\nBegan: 2026-03-10 08:59:58 +01:00\nSystem: macOS-27.3-arm64-arm-64bit-Mach-O, Python 3.15.2\n\nchecked: failed\nin use: not begun\npage: not begun\ntidied: not begun\n"}
```

`done`, as the owner has it. The account `acme` gets the second entry of `left` alone:

```json
{"state": "done", "to": "0.23.0", "from": "0.22.0", "back": false, "at": "2026-03-10T08:59:58.250+01:00",
 "steps": [{"key": "published", "done": true, "seconds": 0.412}, {"key": "fetched", "done": true, "seconds": 1.103},
           {"key": "installed", "done": true, "seconds": 2.31}, {"key": "checked", "done": true, "seconds": 1.908},
           {"key": "in use", "done": true, "seconds": 0.067}, {"key": "page", "done": true, "seconds": 1.64},
           {"key": "tidied", "done": true, "seconds": 0.204}],
 "again": false, "why": null,
 "left": [{"account": "personal", "to_do": [
             {"line": "erudition bootstrap, since 0.23.0's doctor asks for it (PowerShell guard)", "command": "erudition bootstrap"}]},
          {"account": "acme", "to_do": [
             {"line": "erudition bootstrap --scope acme, since 0.23.0's doctor asks for it (hooks)", "command": "erudition bootstrap --scope acme"},
             {"line": "see erudition doctor --scope acme, which fails notes", "command": "erudition doctor --scope acme"}]}],
 "details": null}
```

`none`:

```json
{"state": "none", "to": null, "from": null, "back": false, "at": null, "steps": null, "again": false, "why": null, "left": [], "details": null}
```

## Check 1: what lies on the disk against the document

`test_updates.py::test_the_document_says_what_the_last_install_did`: 27 rows, each for the owner and for a work account, 54 passed. Beside it the runs from a terminal, what is left to do, and the details. The reader of the record has 37 tests in `test_installsteps.py`. All were red before there was a function (55 and 37).

Each rule taken out, and how many tests turn red:

| Taken out | Red |
|---|---|
| 4: the record's `states` needn't name the state's `at` | 5 |
| 4: the record may be for another version | 2 |
| 4: what lay there before the click counts | 7 |
| 4: the same, for a click whose run has only said that the one before was cut short | 2 |
| 3: a state for another version than the document's counts | 2 |
| 3: a failed run for the version in use is `done` | 2 |
| 3: `done` for a version that is no longer in use | 2 (0 at first: the row was missing) |
| 3: `done` without a record | 2 |
| 5: no plan for a click without a record | 12 |
| 5: a plan in every case | 9 |
| 6: a step that this version doesn't know is shown | 3 |
| 7: `tidied` as the record has it | 4 |
| 8: everybody is told of all accounts; the owner of itself alone | 3; 2 |
| 9: the owner's reason for everybody | 2 |
| `at` is an old click's | 1 |

Over HTTP, with a stand-in for the command that writes its steps with the real code: `test_a_click_is_followed_from_step_to_step` (also by a server that begins in the middle), `test_an_account_that_left_during_an_install_hears_no_more_of_it`.

## Check 2: the same as Home's line

`told()` in `test_updates.py` makes the row and the document of the same moment for every row above and compares `state` and `why` with the line's own words. It is how all these tests get their document.

## Check 3: a work account

`/api/install` is in the sweep of `tests/test_canary_v6.py`, whole and with each thing broken that the page reads. `test_an_account_is_told_of_an_install_without_a_word_of_another`: refused, failed, installing, not back and done, for two accounts, with a marker of each account in the reason, in the log and in what every doctor found. None is told, nor a slash, nor another account's name. The whole file: 165 passed.

Red once: told of every account (2), and with the owner's reason (4). `test_an_install_told_as_the_owner_is_told_it_is_caught` stays and shows it at each run.

## Check 4: when it is old

`tests/test_changes.py`: 244 passed. Its vault now lies on a machine whose last install is done, so `install` is in every test over all topics, `test_documents_of_one_look_are_what_each_is_alone` among them. New rows say what moves its tag: a step (the document alone), a failed install and a doctor's result by the version in use (Home too). A newer pin moves Home alone. `test_updates.py` has the same for an install at work, a failed one and a refused one, and by the clock: a run counts for an hour, and going back that failed for a day.

Red once each: `steps.json` not named (6), the doctors' results not named (5), a name that stands for two things (11). Without the pin's name nothing is red: the vault's own walk sees that file too. It is named as the rule asks.

Found by these tests: `left` read the access lock from the disk at every look. It takes the look's own now.

## Check 5: who gets an answer

`test_an_install_is_shown_at_the_door_and_begun_at_the_machine_alone`: 200 at the door with the same text as at the machine, 403 "elsewhere" for `/api/upgrade`, and 403 for both without a login. Red once: with the route in none of the lists (2).

## Check 6: the command's last lines

The seven tests of the last lines in `test_versions.py`, which didn't change, run with the code before the ticket and after it, and every output written down: 55 lines each, `diff` finds nothing. For two accounts:

```
↷ upgrade: to do: erudition bootstrap, since 0.11.1's doctor asks for it (PowerShell guard)
↷ upgrade: to do: erudition bootstrap --scope acme, since 0.11.1's doctor asks for it (hooks, deny)
```

## Check 7: what it costs

On the built vault of `tests/test_page_speed.py` (1,000 notes, 60 sessions), 40 times each, three runs, at a load of 20 by other work. The walk of the vault is left out: every topic shares it.

| | By the clock, median | Of the processor, median | At most | `Run.goes_on` beside it |
|---|---|---|---|---|
| a click at work | 3.5 to 3.8 ms | 3.2 to 3.3 ms | 4.4 ms | 9.8 to 11.9 ms |
| failed | 2.8 to 3.2 ms | 2.6 to 2.8 ms | 3.9 ms | 0.01 ms |
| done | 3.3 to 3.7 ms | 3.1 to 3.2 ms | 4.2 ms | 0.01 ms |

Allowed are 5 ms. By the clock single ones took up to 58 ms, which the processor's time shows to be the other work.

How: a test with the fixtures `built` and `server` that plants `update_world.Machine` in each state, and then, 40 times:

```python
look = server.documents.look()
server.documents._slots.clear()
began, own = time.perf_counter(), time.thread_time()
server.ask("install", None, look)
```

`Run.goes_on` is wrapped to take its own two times, which are subtracted.

## Check 8: topics in one question

`test_ui_static.py::test_a_page_asks_for_all_that_a_view_follows_in_one_question` reads from the scripts what each view follows, adds what every view follows and `install`, and holds the sum to `TOPICS_A_QUESTION`. The most are five: a thread's page and Memories, of eight.

## Check 9: an old doctor's result

Brought about with real processes (`olddoctor.py` beside this file, which says how it is run): an old version's doctor begins, the new version's check runs and ends, then the old one ends.

0.26.3 as released, once its doctor has ended too (`olddoctor.py <v0.26.3> 0.26.3 <v0.26.3> 0.27.0`):

```
results by: {'acme': '0.26.3', 'personal': '0.26.3'}
left: erudition doctor, which says whether 0.27.0 needs erudition bootstrap there
left: erudition doctor --scope acme, which says whether 0.27.0 needs erudition bootstrap there
session: doctor (today): ❌ version, ❌ user_config, ❌ skills, +5 more → run erudition doctor
```

With this code, from one version to the next (`olddoctor.py <this> 0.27.0 <this> 0.27.1`):

```
results by: {'acme': '0.27.1', 'personal': '0.27.1'}
left: erudition bootstrap, since 0.27.1's doctor asks for it (user config, skills, hooks, merge guard, PowerShell guard)
left: erudition bootstrap --scope acme, since 0.27.1's doctor asks for it (settings, mcp, reach)
session: doctor (today): ❌ user_config, ❌ skills, ⚠️ summarizer, +4 more → run erudition doctor
```

Going back (`… <this> 0.27.1 <this> 0.27.0 back`) is the same with the versions the other way round: the result of the version that is in use stays.

The one fact that makes it safe: a run stays silent only where a whole result lies that was written after the run began, by the version that counts here, and that is looked at again at the moment of the rename. So nobody is left without a result, and none that is older stays.

In the tests: `test_doctor.py` ("leaves_what", 13 cases, 6 red before), `test_doctor_brief.py` (6 cases of the session's line, 3 red before), `test_updates.py` (the page begins no doctor during an install, and a round of doctors ends where one begins, 2 red before).

It can't cure the doctor of 0.26.x: at the install of this version by one of those, the fault can still happen once. From this version on it is gone.

## All tests

`test_updates.py`, `test_code_rules.py`, `test_hook_loads.py` 267 passed; `test_changes.py` 244; `test_doctor.py`, `test_doctor_json.py`, `test_doctor_brief.py`, `test_installsteps.py`, `test_ui_static.py` 405, and `test_installsteps.py` once more after its cure 116; `test_canary_v6.py` 165; `test_ui_server.py` 257, 2 skipped (for Windows alone); `test_upgrade.py` and `test_ui_live.py` 173, 1 skipped; `test_versions.py` 567, 20 skipped, and its tests with real wheels 13, 1 skipped, among them the upgrade from the newest release on PyPI to this code. The new tests that wait passed with the seeds 251, 252 and 253 of `stalls`. `ruff check erudition tests`, `mypy erudition` and `mypy --platform linux erudition` are clean.

## After the release's reviewer

They read 01 to 04 as one piece and found one false statement here: a click's run without a record had "its steps, none done" also after the switch. 0.26.x writes none, and the server of 0.27.0 already answers while that run ends, so its page could offer "Show steps" with "Checking who published it" at work. The steps are known only until the switch now: two rows more in `ON_THE_DISK` (after the switch, and tidying up), red before. `tests/test_updates.py`: 197 passed.
