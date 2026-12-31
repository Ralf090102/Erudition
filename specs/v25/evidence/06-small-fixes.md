# 06: small fixes

The base is `4c3114e9`, whose page is 0.26.3's: 0.27.0 wasn't out when this was built. "Red there" means that the new check ran against the base's `erudition/ui_static/`. The checks are run with

```
env -u CLAUDE_CONFIG_DIR uv run --with playwright --with axe-playwright-python python scripts/ui_check.py --shots <folder> --only <words>
```

## Check 1: what is open is counted

`check_what_is_open_is_counted_and_not_the_share_done` (`project.py`). The Bakery has 20 open and 4 done: "20 open" in the sidebar, 20 in its band, "20 open" in its head, and "Show all (4)" under the list. The Cellar has 30 done: 0 in all three. The Kiln has no `## Objectives`: nothing in the sidebar, "None" in the band. No `.mini`, no `.progress` and no share of 24 or 30 stands in any of 15 views.

Red there: `AssertionError: PROJECTS DONE`.

## Check 2: one face for small labels

`check_a_small_label_has_one_face_whatever_it_is` (`shell.py`) goes through 15 views, the Story with its commands and "How it got here". `check_a_projects_small_labels_have_one_face` (`project.py`) takes a project with a long roadmap, 22 decisions and 31 earlier lines.

Red there: on a thread `button.text mono: How it got here`, `Show commands`, `Hide commands`, `What fills it` and `All 40`, and in the project `['button.head-link mono: All 22', 'button.text mono: 1 more', 'button.text mono: 2 more', 'button.text mono: 31 earlier', 'button.head-link mono graph-part: As a list', 'button.head-link mono list-part: As a graph']`.

## Check 3: the band

`check_no_figure_of_the_band_reaches_into_the_next` (`home.py`), on Home and on a project, at 400, 700, 900, 1000, 1280 and 1920 px, with 1234, 2345 and 4321 or more in it and a day under "Touched". A word is as wide as its letters and as high as its line.

From 900 px on the sidebar can't be shut, and below that it is a sheet over the page. So "open and shut" is measured under 900 px only.

Red there: `{'#/ at 900': ['2345 / 4325', '4325 / 1234'], '#/project/… at 900': ['2345 / 1234']}`.

Now three or more counts have a row of their own under the name while the band has less than 760 px of room, which with the sidebar is a window of up to about 1060 px.

## Check 4: a group's name in the panel

`check_a_groups_name_stands_whole_in_the_panel` (`home.py`): names of 30 and 60 characters at 13 widths from 400 to 1920 px, two lines at most; one word of 60 letters, two lines; three long words that break badly, three lines at most.

Red there: cut at 51 of the 52, on one line each.

A longer name is still cut, after three lines, and whole in its tip (`check_a_lone_thread_of_a_group_is_its_card_with_the_groups_name`, which held it to one line before).

## Check 5: a folded group that waits

`check_a_folded_group_that_waits_names_the_thread_that_waits` (`home.py`): the third fullest waits; two wait; Home's panel shows the one that waits; nobody waits and one works, where the fullest stays.

Red there: `{'Weekly digest 22%': 'Import the old tickets 36%'}`.

## Check 6: Back to one of "3 more open"

`check_back_from_one_of_the_others_leads_to_its_name_in_the_open_list` (`home.py`), with the keyboard alone, on Home and on a project. The thread that began to work meanwhile is a card by then and has the focus. A new visit begins with the list folded.

Red there: `AssertionError: ('false', 'title')`.

## Check 7: two ticks at once

`check_two_objectives_ticked_at_once_keep_their_ticks` (`project.py`) holds both answers back, lets them go in either order, with and without leaving the view between, and has the list read in between. `check_undo_or_a_refusal_of_one_tick_leaves_the_other` takes the first back while the second has no answer, and then refuses the second.

Red there: in all four, for example `the answer to Holiday menu page first: ['Photos of the cakes'] stood without its tick, the other (False, None)`.

Two more after the critic's round: `check_a_tick_that_is_written_but_not_answered_takes_no_second_press` (red without the line in `readBack` that finds the objective on its new line: `(2, False, 'true')`, a second change went out) and `check_undo_before_the_list_was_read_again_empties_the_box` (red without the loop in `tick` that takes over the first tick's lines).

## Check 8: the reason once

`check_why_an_objective_failed_is_said_once_when_its_group_opens` (`views.py`) opens and closes the group four times after the refusal: at the foot while it is closed, beside the objective while it is open.

Red there: `(True, ['Not saved: Another program is writing to the vault. Try again.', '“Photos of the cakes”: Not saved: Another program is writing to the vault. Try again.'])`.

## The other runs

| What | How it ended |
|---|---|
| every page check, `ui_check.py` without `--only` | 643 checks, 1 failed: check 1's own, which compared the head's small capitals with a word in lower case. Corrected, it passes (`ok what is open is counted and not the share done (6 s)`); the page didn't change after that run |
| `scripts/walks/run.py --saved --part 1/2 --walkers 2`, then `2/2` | 162 and 160 paths, 0 failed, "all played … as it should be". All 24 open paths still fail as is known, so none moves up. With one walker and in one part it ends after 15 minutes, before the last paths: "it took too long" |
| `tests/test_ui_static.py`, `test_code_rules.py`, `test_walk_map.py`, `test_walks.py`, `test_ui_check.py`, `test_themes.py` | 871 passed |
| `pytest -m texts` | 11 passed |

Home, a project and a thread were looked at on screenshots at 400, 900, 1280 and 1920 px, by day and by night.

## The critic's round

A fresh critic held the eight checks and broke the code in 20 ways. What they found, and what became of it:

- **The page scrolled sideways on Settings with a longer vault's name** (from 28 letters at 1100 px), by a line of the cure of 3 that wasn't needed. The line is gone, and `check_a_vaults_long_name_leaves_the_band_its_width` holds it: red with the line, `a vault's name of 30 letters at 1100 at 1100 px is 1194 px wide`.
- Two orders of ticks that no check held: under check 7.
- Check 4 failed once under load, because the panel was drawn anew between two of its questions. It asks in one go now.
- In the backlog: two objectives of the same text, as before v25.

## 9. The release

On `release/0.27.1`, with 0.27.0 in it, on the Mac:

| What | How it ended |
|---|---|
| every page check, in three parts at the same time | 672, none failed |
| every saved walk, in three parts | 322 paths, 0 failed, the open ones as they are known |
| the screenshots | compared with 0.27.0's by a script: 489 of 671 differ, nearly all by the sidebar's numbers. Looked at: Home, a project, a thread, Health, decisions and groups, at 400, 900 and 1280 px, by day and by night |
| `pytest -m speed -n 0` | 385 pass in 8 minutes, beside one walk of another run |
| a fresh reviewer of the whole diff | "ship", nothing to cure. They broke ten rules on purpose, and each had a check that went red |
| the page of 0.27.0 while this version's server answers | nothing in the server's documents changed, so it goes on as it was until it reloads |

Check 10 is the user's: it comes with the install.
