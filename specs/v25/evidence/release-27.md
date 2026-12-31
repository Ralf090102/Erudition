# v25/05: 0.27.0 before its release

On the Mac this is built on (macOS 27.3, Python 3.15) and on GitHub's machines, 2026-12-31. The times of the Mac are its own (UTC+8).

## The checks

| Check | Result |
|---|---|
| every test on the Mac | 19,534 pass, 194 skipped, 2 fail (one run of 48 minutes, four workers, on the tickets together before the release's last changes): `test_an_install_told_as_the_owner_is_told_it_is_caught` still expected the reason in the copied details, which 02 had taken out. Cured. The files that changed since ran again on the release branch: 553 pass |
| every page check on the Mac | 658 in two halves at the same time, 44 minutes, two failed: both faults of the checks, below. With their cures they pass. After the page's last change (below) the 154 that are about an install or a server that is away ran again: one failed, a fault of the check once more (below), cured; the others pass |
| the screenshots | those of every view looked at, 1280 and 400 px, day and night, and the window's at 1280, 900, 640 and 400. One old fault seen: at 900 px "WARNINGS" runs into the label beside it in Health's header. 06 cures it for every view, with 0.27.1 |
| every saved walk | 321 in three parts, none failed, the open ones as they are known |
| a random walk over the whole page | 6 minutes with two walkers, before the page's last change: nothing new, and none of the known faults met. The 299 walks of 03 ([window](window.md), 11) were before the last changes. No walk presses Install: it runs from the repo, where there is no such button |
| the new tests with pauses (`stalls`) | seeds 2701 to 2703 over `test_installsteps`, `test_updates`, `test_doctor` and `test_doctor_brief`: 424 pass with each of two, one failed with 2701, a fault of an older test, below |
| `pytest -m speed -n 0` on the Mac | 385 pass in 5 minutes, nothing else running |
| `Speed` on `main` | [52916541378](https://github.com/Ralf090102/Erudition/actions/runs/52916541378) on f5383c5c: green |
| the window from another machine, as an account with fewer rights, and with the old version's page open | page checks `an_install_shows_its_steps_on_another_machine_too`, `the_window_opens_by_itself_only_where_install_was_pressed` and `a_page_without_a_window_says_once_that_it_is_in_use`; the last also below, with 0.26.4 as it is on PyPI |
| a fresh reviewer of the whole diff | "ship with fixes": six findings, five cured with a check that was red before, one in the backlog. Worst: the page made up steps after the switch while an older version installs this one |

## A real install

`scripts/install_proof.py`: two versions built from this branch, a home of their own, the real page server in a real browser, the button pressed there, and the real `erudition upgrade`. What stands outside is written down by a process that knows no line of Erudition's. Seconds since the press.

| Run | Rounds | It ended as | The server was away for | The window was behind the record by | It closed after the end by |
|---|---|---|---|---|---|
| `press`: Install, from this version to the next | 3 | in use, three times | 0.32 to 0.35 s | 1.5 s at most | 6.8 to 6.9 s |
| `back`: Install, then "Go back" | 3 and 3 | in use, then back, each time; from a terminal there and back again, exit 0 | 0.28 to 0.36 s | 1.6 s at most | 6.1 to 6.9 s |
| `breaks`: a version whose check fails | 3 | "0.90.3 wasn't installed", the old one in use throughout; from a terminal exit 1 | never | 0.9 s at most | it stays |
| `released`: from 0.26.4 as it is on PyPI, and back to it | 1 and 1 | in use, then back | 0.33 and 0.32 s | 0.26.4 has no window: its page says one message, and so does the new one when it goes back | no window |

- The limit is 2.5 s behind the record. The time in which nobody could tell the page anything doesn't count.
- What stands outside and the record agree within a second for each step, in every run.
- After an install `doctor` and `upgrade --check` say the same with `steps.json` and without it.
- `breaks` took 4.4 and 4.9 s, and 23 s once. A version whose check fails is installed a second time past uv's cache, so that try fetches each dependency from PyPI again. The window shows "Installed" once the second try has it.

## What an install costs

`install_proof.py times --rounds 5`, in turns, each in a fresh home:

| From | Seconds, each round | Middle |
|---|---|---|
| 0.26.4 as it is on PyPI | 3.14, 3.26, 3.75, 4.21, 5.58 | 3.75 |
| this branch | 2.98, 3.29, 3.82, 3.93, 3.99 | 3.82 |

The two middles are 0.07 s apart, and one version's own rounds up to 2.4 s: the steps cost nothing that shows.

## What the runs before the release found

| Found by | What | What became of it |
|---|---|---|
| all page checks | `approve_edit_and_discard` waited for the heading `## Log (pending)` to go. Since 0.26.4 it stays, on purpose, and CI runs no page check | the check looks for drafts under it |
| all page checks | `only_the_personal_account_is_offered_to_go_back` asked what the window shows at the moment in which the page loaded itself anew | it asks the page that comes. In 40 reloads with 480 questions the old form failed 37 times, the new one never |
| `install_proof.py press` on a quiet Mac | **a fault of the page:** the window showed the last steps 2.7 s after the server was there again. When a load that the page makes meets the moment in which the server is away (Home's document did, once the install took only 2.2 s), the page counts it as gone, and then it asked only every five seconds | a visible tab that knows of the install asks each second while its server is away for it, for 90 seconds at most. With the same outage the window now comes 0.8 s after the server. The page check `a_tab_whose_server_an_install_took_away_asks_each_second` was red before |
| `install_proof.py breaks` | a fault of the script: it took "installed" for told once, but that step stands undone again while the version is installed a second time | it forgets a step that the record takes back |
| the page checks after that | `the_window_is_used_with_the_keyboard_alone` went to "Try again" without waiting for it. That button comes with Home's document, a moment after the window's own | it waits. With Home's answer 2.5 s late the old form fails and the new one passes |
| `stalls`, seed 2701 | `test_clicks_at_the_same_moment_start_one_run`: eight clicks at once, each asks `ps` with the lock to itself, and a `ps` that takes 1.4 s longer uses up the ten seconds that a click waits. The eighth was told "Another program is writing to the vault. Try again.", as it should be, and one install ran | three clicks at once. Without the lock it is red six times of six |
| CI on the pull request | the canary test above, and `test_the_page_begins_no_doctor_while_an_install_goes_on`, which a doctor run of a moment could overtake | cured; the second holds the run until it was seen |
