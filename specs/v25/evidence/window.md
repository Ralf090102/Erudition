# 03: the install's window

Run on the Mac on 2026-12-31 (macOS 27.3), beside other work. The page checks are in `scripts/ui_checks/views.py`, one of them in `machines.py`; each is run by a word of its name:

```
env -u CLAUDE_CONFIG_DIR uv run --with playwright --with axe-playwright-python python scripts/ui_check.py --shots <folder> --only <words>
```

They use a real browser and a real server whose `erudition upgrade` is the stand-in of `tests/update_world.py`. It writes its record with the command's own code, and stops before each step until the check says go on.

## 1. An install, step by step

`the_window_shows_an_install_step_by_step`: ok. Before each of the seven steps the seven lines are held against the table of `prd.md`, states included. While the server is away the window stays and says "This page comes back by itself."; the bar at the top is hidden. After the reload "Restarting this page", then "Tidying up", then "0.23.0 is in use" with every step ticked. It closed between 5.5 and 8 seconds after that. No message came beside it, and a screen reader heard two sentences: "Installing 0.23.0." and "0.23.0 is in use."

`the_window_says_that_a_typed_text_holds_the_reload`, `two_tabs_that_both_press_install_show_one_run`: ok.

## 2. A failure at each step

`the_window_says_at_which_step_an_install_failed`: ok, for `published`, `fetched`, `installed`, `checked` and `in use`, as the owner and as `acme`, each but the first by "Try again" in the window. The reason is that of Home's line. The copied text names the failed step and no path, the owner's neither; only `acme`'s reason in the window has none.

`the_window_of_a_run_without_steps_has_its_reason`: ok. One that refused before it wrote anything, and one that goes back: `acme` has no "Try again" there.

`the_window_draws_the_steps_that_the_document_has`: ok. Seven steps, then six without `installed`, then seven again.

`page` and `tidied` can't fail in the window: once `in use` is done, the version is in use and the document says so.

## 3. Where it opens

`the_window_opens_by_itself_only_where_install_was_pressed`: ok. The tab that pressed, a work account's too. A second tab, `acme`'s and a run from a terminal: "Show steps" on Home, under Waiting and in Health, and no window until it is pressed.

`an_install_shows_its_steps_on_another_machine_too` (`Two`): ok. No running time; a failure has "Close" alone; what is left to do says "Do this at my-laptop."

`an_open_window_shows_the_last_install_and_the_next_one_opens_none`: ok. The critic's find: a window left open over a failure went when the pin was raised, and came back by itself for the next run from a terminal, or with the old failure. Now it is over once the document has nothing to show. A window that is there goes on with whatever run is the last one, as its title says.

## 4. Hidden, then the end

`a_hidden_window_leaves_the_end_to_a_message`: ok. Hidden over a reload, and hidden while the server is away. "0.23.0 wasn't installed." with "Show steps", which opens it; the line keeps "Show steps", in a tab opened later too. One that worked: "Erudition 0.23.0 is in use now.", once.

## 5. It stays while somebody is at it

`the_window_stays_while_somebody_is_at_it`: ok. 20 seconds under the pointer, 20 with the focus in it, 20 in a hidden tab; the 6 seconds begin again each time. The hidden tab was a fault that the check found: the time that had begun ran out there. The critic found the other half: hidden for a second only, the tab was shown again with the rest of the six seconds. They begin anew there too.

`the_window_stays_with_what_is_left_to_do`: ok. A line for each account with its command to copy for the owner, its own line alone for `acme`.

## 6. The keyboard alone

`the_window_is_used_with_the_keyboard_alone`: ok. "Show steps" by Enter puts the focus on the window's title, Tab goes to its buttons, Escape closes it and leads back to "Show steps"; in a view without that button to the view's title. Escape in the question of "Try again" closes the question alone.

## 7. Widths, day and night

`the_window_looks_right_at_every_width`: ok. Three states (at work, failed with 400 characters and its question open, two things left to do) with a version of 12 characters, in four views, at 1280, 900, 600, 599 and 400 px and at 640 x 450, which is 1280 x 900 at 200 % zoom, day and night. Nothing scrolls sideways, no message lies over the window or beyond the page, the last line of each view can be scrolled above it, axe finds nothing serious.

`the_window_comes_in_once_and_stands_still_with_reduced_motion`, `the_window_is_out_of_reach_behind_the_peek_and_the_rail`: ok.

36 screenshots, a dozen of them looked at beside `specs/v25/design/window.html`. One thing changed by that: the dot of the step at work had a hole.

## 8. A login that ends

`a_login_that_ends_takes_the_window_along`: ok. Signed out in a tab beside it, and `acme` out of the lock: within two seconds nothing of the window is in the document, the title, the history or the tab's storage. An account whose rights are narrowed loads its page anew and has the window again, since it may still see it.

## 9. A page without a window

`a_page_without_a_window_says_once_that_it_is_in_use`: ok. Back to a version made of the tag `v0.26.3`: its page says "Erudition 0.21.0 is in use now.", once, also over a reload. An install from that page into this version is told by the message too.

## 10. How late a step is

`python specs/v25/evidence/window_measures.py late 10`, with a second tab open and each step 0.3 to 3 seconds long:

```
120 steps: median 0.53 s, 95 % within 1.05 s, at most 1.46 s
```

The limit is 2.5 s. The first of the seven steps isn't counted: the watch begins once both tabs show the window.

## 11. The random walks

`env -u CLAUDE_CONFIG_DIR uv run --with playwright python scripts/walks/run.py --walks 300 --walkers 2`, on this branch as it was before `--foot` and the last changes to the checks:

```
285 walks, 12476 steps
```

With 14 whole ones of an earlier run that is 299; none broke off. The run was stopped by hand shortly before the two hours that its command had.

None of the failures is about the window. 12 have a name that no path of `paths/open/` has. Each was played again on the branch that this one began from (`v25/02-steps-document`) and fails there in the same way; six of them, one of each kind, were played on `v0.26.3` too, with the same end. So they are older faults:

| What was found | How many |
|---|---|
| An account's deny rule is written after another machine pushed, while the page does something else | 7 |
| A line for the inbox is refused beside a draft that isn't shown, and the page says that it is done | 1 |
| A draft is approved, and the page says "already handled elsewhere" | 1 |
| The date of a pairing made about midnight is wrong | 1 |
| A text typed into a memory is gone once that memory is deleted, two presses later. Not looked into: this may be the rule asking too much | 1 |
| A search shows a note while the account's access can't be read | 1 |

The saved paths were played on 04's last commit, which has all of this one: `server-away.md`.

## 12. An idle page

`python specs/v25/evidence/window_measures.py idle` and `… idle 0.26.3`, nobody touching the page, no install and no failure:

| | `/api/changes` | `/api/ping` | `/api/install` | all |
|---|---|---|---|---|
| this version, the first five minutes | 286 | 2 | 0 | 580 |
| 0.26.3 | 286 | 2 | 0 | 576 |
| this version, the five after them | 20 | 273 | 0 | 313 |
| 0.26.3 | 20 | 270 | 0 | 310 |

The clock is the page's own, turned on second by second; the few pings and proofs between the two versions are its rounding.

## Each check red once

Each against a page that breaks its rule, in a copy of the repo:

| Check | The page | What it said |
|---|---|---|
| step by step | closes after 3 seconds | it closed before its time |
| step by step | the bar isn't hidden | the bar says it too |
| at which step it failed | the failed step is shown as at work | the window has "Checking who published it, at work" |
| a run without steps | no window without steps | never happened |
| only where Install was pressed | opens in every tab | no "Show steps" to press |
| two tabs that both press | opens in Health only | the window has None |
| a hidden window | a reload forgets it | no "Show steps" after the reload |
| while somebody is at it | the pointer and the focus don't count | it closed under the pointer |
| what is left to do | closes all the same | never happened |
| the keyboard | Escape does nothing | never happened |
| every width | messages stand where they always do | a message lies over the window |
| every width | the view has no more room at its end | the end of the view stands behind the window |
| comes in once | comes in at each load | it moves in again after a reload |
| behind the peek | stays in reach | (the assertion on `inert`) |
| a login that ends | what is kept for the tab stays | the storage still has it |
| a page without a window | another key in the storage | never happened |
| a typed text | closes before the reload | None |
| another machine | has a running time | 'time': '0:02' |
| the steps that the document has | draws a list of its own | the window has seven lines, the one that was taken out among them |

## The other checks

- The page checks: `server-away.md` has the run of all of them, on 04's branch.
- `pytest tests/test_updates.py tests/test_doctor.py tests/test_ui_static.py tests/test_walk_map.py tests/test_code_rules.py`, `ruff check erudition tests`, `mypy erudition` and `mypy --platform linux erudition`: `server-away.md` too.
- One fault of the checks themselves came up in the last run: three of them read the window as soon as the page's reload was asked for, while the old document was still there. They wait for the new document now (`documents` in `views.py`).

## After the critic's round

Three cures, each with a check that was red without it: the two above, and what a hidden window keeps for its run, which is gone with the run's end. `two_tabs_that_both_press_install_show_one_run` counted the runs before the stand-in had written its own down, and could fail on a busy machine: it waits for that now. Left as it is: on a touch screen the browser takes the last tap for a pointer that rests there, so a finished window that was tapped stays until something else is.

The release's reviewer found that a step which a later version adds would have broken this page: a page that a typed text holds gets that version's list, and drawing a step without a name threw at each look. It is left out now, and what comes after it isn't shown as at work (`the_window_leaves_out_a_step_that_a_later_version_added`; without the cure the check finds no window at all). And the check of the window that doesn't come back held its rule only by chance, 3 times of 6: it waits for Home's line about the failure first now.
