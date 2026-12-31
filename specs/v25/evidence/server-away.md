# 04: what the page says while its server is away

Run on the Mac on 2026-12-31 (macOS 27.3), beside other work. The page checks are in `scripts/ui_checks/views.py`, one in `machines.py`; `window.md` says how to run them. The server is ended with SIGKILL, and the page's clock is turned on.

## The words

`away()` in `server.js` is the one place that makes them. The bar has all of it, the lines on Home, under Waiting and in Health have it while an install is why (`installAway`), and the window has what its title doesn't say (`awayLine`).

| | The bar and the lines | Below the window's title |
|---|---|---|
| no install was seen | Erudition doesn't answer. This page is from 09:00 and comes back by itself. (the bar alone) | |
| … and no login | Erudition doesn't answer. Run `erudition ui` again. | |
| an install, up to 90 s | Installing 0.23.0. This page comes back by itself. | This page comes back by itself. |
| after 90 s | Erudition hasn't come back since the install of 0.23.0 began. Run `erudition ui` again. | Erudition hasn't come back since the install began. Run `erudition ui` again. |

Beside a thread the last sentence is "Ask the agent in this thread to open Erudition again.", on another machine's page "Go back to desk-pc and open my-laptop again."

## 1. The two faults, on 0.26.3's page

This branch with `erudition/ui_static/` of the tag `v0.26.3` laid over it, in a copy of the repo:

```
FAIL a tab that saw no install says only that nobody answers
  waiting for locator("#gone").filter(has_text="Erudition doesn't answer. This page is from 09:0") to be visible
FAIL bar home and health say the same while an install has the server
  AssertionError: never happened
```

Both are ok on this page.

## 2. The words at 5, 88 and 91 seconds

- `a_tab_that_saw_no_install_says_only_that_nobody_answers`: ok. The same sentence at each time, "Installing" nowhere, and a line for the inbox is "Not added to the inbox: Erudition doesn't answer."
- `bar_home_and_health_say_the_same_while_an_install_has_the_server`: ok, on Home, in Health, under Waiting and beside a thread. The run was begun in a terminal. The words turn between 90.0 and 90.6 seconds after the tab's own last answer, in each of the four tabs.
- `the_window_and_its_line_say_what_the_bar_says`: ok. No calm bar up to 90 seconds; the red one after them stands beside the window. No step was ticked meanwhile.
- `an_install_that_keeps_another_machines_server_says_the_way_back` (`Two`): ok.

88 and not 89: the tabs' last answers are up to a second apart, and the measured moment of the turn says more than either.

## 3. The server comes back

`nothing_about_the_server_stays_once_it_is_back`: ok. After 5 seconds, twice after 60 with a moment's answer between them (the 90 seconds count from that again), after 120 in the same version and after 120 in the new one. Within 7 seconds the bar is gone or the page has loaded anew, and neither "doesn't answer" nor "hasn't come back" stands on it.

What was to be said at the end of the 90 seconds isn't said once the server is back: the page's clock goes past that moment and the bar stays empty.

`a_page_that_a_text_holds_blames_no_install_that_is_over`: ok. The critic's find: a page of the old version that a typed text holds still awaits the end of its install, so a later silence of the new server was laid on that install ("Erudition hasn't come back since the install of 0.23.0 began"), though it had come back. The install is a reason only until the new version's server has answered.

## 4. "has stopped"

```
$ grep -rn "has stopped" erudition/ui_static README.md
$
```

A machine that "has stopped reporting" gets that sentence from `erudition/home.py`.

## Each check red once

| Check | The page | What it said |
|---|---|---|
| no install seen | 0.26.3's | above |
| the same everywhere | 0.26.3's | above |
| the same everywhere | the words turn with the next question alone | at 91 seconds a line and the bar differ from the words wanted |
| the window | its line stays after 90 seconds | never happened |
| once it is back | the bar keeps its words | never happened |
| another machine | the way back is left out | never happened |
| once it is back, the moment of the turn | the timer turns the words whether the server is back or not | the bar said "Installing 0.23.0. …" |
| a page that a text holds | the install is the reason for as long as the page keeps it | the bar isn't "Erudition doesn't answer. …" |

## The other checks

- All page checks (654), in two halves, before `--foot` and 02's last commit were merged in: 652 ok. The two red ones were faults of the checks. "what changes ten times a second is loaded every one and a half" measured a gap of 0.54 s on the loaded machine, and was ok four times of four alone. "every state of this machines version reads well" pressed the new "Show steps" for the version's button, which it no longer does.
- On the last commit, those whose name has `window`, `install`, `version`, `health`, `ten_times`, `server`, `waits`, `quiet`, `message` or `answer`: 55 and 98 ok, none red. The run before that had one red, "the window says that a typed text holds the reload": `window.md`, "The other checks".
- `scripts/walks/run.py --saved`, `--part 1/2` and `2/2` with two walkers each, on the last commit but the checks' last change: each path in `paths/` holds and each in `paths/open/` still fails, as it is known to. The first part reached its limit of 15 minutes on the loaded machine ("it took too long"), with 8 of its paths not played; those were played one by one with `--path`.
- `pytest tests/test_updates.py tests/test_doctor.py tests/test_ui_static.py tests/test_walk_map.py tests/test_code_rules.py`: 465 passed.
- `ruff check erudition tests`, `mypy erudition`, `mypy --platform linux erudition`: nothing found in 90 files.
- Not run: the whole of `pytest`, which CI has.
