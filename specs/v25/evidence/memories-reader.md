# 08: Memories as a list and a reader

The server's half (branch `v25/08-data`): `erudition/decisionline.py`, `home.py`, `project.py`. The page's half comes after 07.

## The document, for the page's builders

`POST /api/memories` has the parts that it had. Only `new` got more, and only its decisions did:

| Key of a decision in `new.items` | Is |
|---|---|
| `id` | 16 signs, the hash of its note's path and its line. The address is `?open=decision-<id>`. It was `null`. It stays when the line moves in its note, and it is another one when the line is reworded. Two lines of one note that are word for word the same have two ids |
| `title` | what was decided, without its reason. **It was the whole line after the day**, reason and all |
| `aside` | what stands in brackets right after the day ("user"), without them, or `null` |
| `why`, `beat` | the text after "Why:" and after "Beat:", or `null` |
| `kind`, `path`, `project`, `at`, `side` | as they were. `at` is the day alone, and `side` is there, and true, only for a decision from a note beside the project's ("Open the note" with `path`) |

A decision with all of them:

```json
{
 "kind": "decision",
 "title": "The menu is written in one file.",
 "path": "01-Projects/Kitchen/Kitchen-Decisions.md",
 "project": "Kitchen",
 "at": "2026-12-29",
 "id": "a1045321240a7511",
 "aside": "user",
 "why": "two of them said different things.",
 "beat": "a file for each day.",
 "side": true
}
```

What to know when drawing it:

- **How many go beyond** is `total - items.length`, as today. `total` counts all. Up to 200 are named, and fewer when their lines are so long that the part would pass 100 KB: at 400 letters a line about 180 are. So "All n" says `items.length`, and the button "Mark all n seen" says `total`.
- **The mark** takes a moment and a day: `at` of the newest memory listed and `decided`, the day of the newest decision listed. All that is older counts as seen with it, listed or not. When there are more than are listed and one of the two kinds isn't among the listed at all, that kind stays new after the press, so the button then takes fewer than it names.
- **The field "Only those with…"** finds a decision by its whole line: that is `at`, `aside`, `title`, `why` and `beat` together. No key repeats the line.
- **A memory in `new.items`** has no text, project or description. They are in the same answer under `memories`, by the same `id`.
- **A line that has a day, but neither "Why:" nor "Beat:"**, is `title` whole. One without a day is never new.
- **An old server** gives `id: null`, no `aside`, `why` or `beat`, and the whole line as `title`: the reader then shows it whole and writes no address.
- **An old page** with this server shows a decision's title without its reason, until it loads itself anew.

The answer of the test vault, held to the fixtures by `tests/test_page_data.py::test_each_example_in_the_shapes_file_comes_from_the_fixtures`. An example in a newer version's evidence stands for the one of the same name in an older file (`tests/shape_files.py`), so `specs/v17/evidence/page-data.md` keeps the form of its time:

<!-- example: new since the mark -->
```json
{
 "items": [
  {
   "kind": "memory",
   "title": "Deploying the shop",
   "path": null,
   "project": null,
   "at": "<time>",
   "id": "3f9847c3a7a411fad32272c018a32910"
  },
  {
   "kind": "memory",
   "title": "Garden tools",
   "path": null,
   "project": null,
   "at": "<time>",
   "id": "ac8aadfe64c50bc978fce51dc0f8e770"
  },
  {
   "kind": "memory",
   "title": "Writing style",
   "path": null,
   "project": null,
   "at": "<time>",
   "id": "da250113d445d6c9de24e5b49191b618"
  },
  {
   "kind": "decision",
   "title": "prices in one table.",
   "path": "01-Projects/Bakery/Bakery.md",
   "project": "Bakery",
   "at": "2026-03-09",
   "id": "a1f8e7c96b127384",
   "aside": null,
   "why": null,
   "beat": null
  }
 ],
 "total": 4,
 "state": "ok",
 "message": null,
 "fix": null,
 "marked_at": null,
 "days": 7
}
```

## Check 1: a decision's line is taken apart at one place

```
env -u CLAUDE_CONFIG_DIR uv run pytest -q -n 0 tests/test_decisionline.py
28 passed, 5 deselected
```

A table of 24 written lines (38 since the release's reviewer): both parts, one, none, brackets after the day, "Why:" twice, "Beat:" before "Why:", a day there isn't. `test_what_is_new_and_the_projects_page_say_the_same_of_each_decision` writes them all into a project's note, and into one beside it, and compares what `/api/memories` and `/api/decisions` say of each, by `id`.

Two things differ from before on the project's page, since Home's reading was taken for both. A line whose day has no colon after it ("2026-03-08 one menu.") has a day and stands among the dated ones; it was given whole, at the end. A day that isn't one ("2026-02-31:") is no day; it was taken for one.

Broken on purpose, each red:

| Broken | Red |
|---|---|
| a part begins at the last "Why:" | the table, "Why: twice" |
| any date is a day | the table, "a day there isn't" |
| brackets stay in the title | the table, 3 lines |
| an id without the note's path | 4 tests |
| two of one line have one id | `test_an_id_stays_when_the_line_moves_…` |
| boxes count as decisions | `test_only_list_items_are_decisions_…` |
| the title is the whole line | `test_what_is_new_and_the_projects_page_say_the_same_…` |
| the project's page finds its own day | the same, and `test_a_decision_line_that_does_not_parse_…` |

The old reader looked for `\s+Why:`, whose time grows with the square of a run of spaces (20,000 spaces: 0.56 s). The new one takes 0.6 ms for them, and `test_a_line_of_any_length_is_taken_apart_in_no_time` (`speed`) holds it over 800,000 signs.

## Check 5, the document's part: up to 200, small and quick

```
env -u CLAUDE_CONFIG_DIR uv run pytest -q -n 2 tests/test_page_data.py -k "two_hundred or 100_kb or whatever_its_length"
9 passed
env -u CLAUDE_CONFIG_DIR uv run pytest -q -n 0 -m speed tests/test_page_speed.py -k two_hundred
'the memories' took 0.035 s, the limit on this machine is 0.118 s
```

With 0, 12, 13, 51, 200 and 250 new ones, 0, 12, 13, 51, 200 and 200 are listed and all are counted. With 250 lines of about 1,000 bytes the part stays under 100 KB and the newest are listed. A single line of 150,000 letters is listed.

The time is that after a change of the note, on the built vault of 1,000 notes and 40 projects with 200 new decisions of 400 letters, held to Home's target (50 ms on the quiet Mac, here in the machine's own pace). Beside other work: up to three workers built on this Mac. It took 83 ms before a note's lines were read once for all its decisions and not once for each; Home and the project's page read them the same way and gained too.

Red: 50 listed (3 cases), no end to the bytes, a long line alone left out; and with every note read anew "'the memories' took 0.146 s, the limit on this machine is 0.096 s".

What a page check draws in under 200 ms is the page's half.

## Check 8, the canary's part

`uv run pytest -q -n 2 tests/test_canary_v6.py`: 152 passed in 361.15s, beside other work.

`plant_threads` now writes a decision of today with every part into each project's note, so all routes are asked for them in every broken state of the vault. An `id` is a hash and holds no marker: `page_leaks` looks for the ids of the other accounts' decisions, and `test_the_id_of_a_hidden_decision_is_caught` shows that it finds one. `test_a_work_account_counts_and_lists_only_its_own_new_items` holds the ids that an account gets to its own.

# The page

`erudition/ui_static/memories.js` and `memories.css`. The checks are in `scripts/ui_checks/views.py` under "Memories in two halves (v25/08)", run with `ui_check.py --only <words>`. Their vault has so many new things as each needs (`lately(n)`): decisions with and without a reason, one of them with "(user)", and three memories; the newest memory by its file isn't new.

What the next build has to know:

- The reader is `room.js`'s second column (`beside`). It stands after the list in the page, since Tab reaches the list first, so it says `data-stays="always"`: it stays in sight beside a list of any length. The thread's column behaves as before.
- The address is written 300 ms after the last choice or letter, and at once when the view is left. A load of the page asks for the address as it was when it began, so the page's own reload waits until it is written (`settles` in `holds`; `isSettling` in `state.js` is what the reload asks). Whoever presses the browser's reload within those 300 ms loses the last letter or choice.
- Only `app.js` listens for `pagehide`. Chromium ends the page's questions after the first listener, and while `memories.js`, which loads earlier, had one of its own, a line for the inbox that waited was lost as its tab was reloaded. A saved walk found it; `test_only_one_script_hears_that_the_page_goes` holds it now.
- A view may say with `S.focus`, while it is drawn, where the focus of a control that went is to go (`app.js`).

Each check was red once against a copy of the page with one thing broken, 61 breaks in all; they stand below what they broke.

## Check 2: the narrow form is 0.28.0's

A script of this ticket took every box of the band and the view (place, size, letters, colour, words) at 400, 700, 808 and 1099 px of room, in five states: folded, a memory open, To tidy open, a memory deleted, nothing new. The page of `v25/07-thread-wide` with 08's server against this one:

```
closed 400: 275 and 275 boxes, 2 other; page 1659 and 1659
tidy 700: 276 and 276 boxes, 2 other; page 2587 and 2587
none 1099: 169 and 169 boxes, 2 other; page 1549 and 1549
```

So in all 20. The two are the button ("Mark seen" is "Mark all 9 seen", and wider) and the day of a decision ("8 Mar" is "8 Mar (user)", decision 10). Against 0.28.0 with its own server, whose decisions are titled by their whole line, the shorter titles move what stands under them.

## Check 3: what is shown first, and what marks as seen

`two_halves_in` at 1100, 1380, 1616 and 2200 px, `button_alone`, `before_the_button`, `fold_opened_last`: 4 ok. Red with the newest memory chosen first, with halves of 50 %, with a choice that marks as seen, with the view's own choice in the address, with the next row shown after the button, with a memory that a person had chosen given up after it, with "Mark all 1 seen", with a fold that isn't chosen in the wide form, with a choice that opens no fold in the narrow one, and with the button pressed below 1100 px hiding what was opened before it (a random walk found that one: the reader then said that the memory isn't there any more).

## Check 4: the keyboard

`by_keyboard`: 200 new ones, all unfolded; one Tab into the list, Down five times, Tab into the reader, Edit, typed, another one chosen, back to the text, Save, "Next" to the last row, Back to Home. `held_over_200`: 199 presses of Down, 25 ms apart, write the address once, after the last. One step takes 18 ms beside other work, and a held key comes about every 30 ms. Red with each row a stop of Tab, with keys that work in the field, with "Next" still on at the last row, with a text dropped at another choice, with each step written, and with the chosen row left out of sight.

## Check 5: every new one can be reached

`every_new_one`: 12, 13, 51 and 250 new (0 is in `states`, 1 in `button_alone`); "All 13", "All 51" and "All 200" with "and 50 more", in both forms. `next_goes_on`: from the twelfth to the thirteenth. `drawn_in_time`: 200 rows drawn in 13 ms, half of 20 drawings within 15 ms, beside other work; the limit is 200 ms. Red with thirteen at first, without "and n more", with the focus lost at "All n", with "Next" ending at the twelfth, and with a list that takes 250 ms.

## Check 6: the word in the field

`word_in_the_field` in both forms, `moment_late`, `word_narrows`, `a_word_that_narrows_the`: 4 ok. `scripts/walks/paths/memories-narrowed-as-the-page-loads-itself-anew.json` is `R1-4`, moved up: `holds … (4 of 4 steps)`. Red without the word in the address, with a word that holds the reload up, with a reload that doesn't wait for the address (the last 300 ms of a word were lost so in the first build), with a link and with another field that don't, with a decision found by its title alone, and with a chosen one that goes because the word leaves it out.

## Check 7: Back to `?open=`

`back_to_an_open`: a memory, To tidy and what was deleted, from a note, from the Log and from a new tab, at 1380 and at 900 px. Red with the first row shown, and with a fold that stays closed.

## Check 8: when the chosen one goes

`what_goes_gives`: a line that leaves its note, a file that goes, the last row deleted here and brought back by Undo. `account_loses`: the project is taken from the account while somebody types in the field; its decision leaves the list and the reader in one drawing, 1.2 to 1.4 s after the access changed in three runs: the page asks once a second, so the ticket's "within a second" is that question and its answer, and the machine did other work beside it. The check allows 2 s. `outlives_another`, `keeps_the_caret`: a text being changed over another choice, a word that doesn't fit, another version, the 1100 px both ways and its memory's end. `long_memory_scrolls`, `stays_in_sight_beside`: 40 KB, news, and the next one, as long, from its top; under another machine's strip and over 320 px taken at the foot. Red with the row before chosen, with nothing chosen again after Undo, with a reader that keeps what the list lost, also for one drawing only, with the focus lost with its row, with a lost decision that waits for the typing, with a text of what is gone left out, with the text gone below 1100 px, with a row that says nothing of it, with a row that the word hides, with a place that is kept for the next one (two ways), with a deleted memory chosen in place of To tidy, under which its text was being changed (`under_to_tidy_whose`), or as the fold that was opened last (`fold_whose_memory_is_gone`), and with a reader that doesn't stay, goes under the strip or over the foot.

## Check 9: the table "States"

| Row of the table | Check |
|---|---|
| loading, nothing at all, no new one, no memory but new ones, one that isn't there, the list couldn't be loaded, not up to date, some left out, what is new couldn't be read | `wide_forms_states` |
| the word leaves nothing | `word_narrows` |
| being changed, its memory gone | `outlives_another`, `keeps_the_caret` |
| To tidy, deleted | `done_in_the_reader`, `what_goes_gives` |
| an account that may not change it | `reader_says` |
| an old server | `old_servers` |

Red with the first one shown for one that isn't there, with "gone" said of what can't be read, without the lines over both halves, with a text under To tidy that goes with its group, with a group's memories under each other, without the line of who may change it, and with an address for a decision that has no `id`. `one_memory_in_two` and `two_decisions` hold the rows that look alike: red with both marked, with one key for two, and with a title of as many lines as it needs.

## Check 10: axe, and what is told

`two_halves_look`: axe finds nothing at 1100 px in both appearances with a decision, a memory, To tidy and an edit chosen; the narrow form is in the checks that were there. `told_once`: a click, a key and "Next" are told once each by the title, and news tells nothing. Red with a choice that isn't told, with one told again by news, with a reader without a name, and with a chosen row that is hard to read.

## The runs over everything

- **All checks of Memories**, old and new, on the last state: 49 played, 48 passed. `the reader stays in sight beside a long list` asked for the reader's place while the page was being drawn anew and got none, the check's own fault: these checks now measure in one step of the page. Those that were changed for it passed again, and it is still red with a reader that doesn't stay. The screenshots of `two_halves_look` (a decision, a memory, To tidy and an edit, at 1380 and 1616 px in both appearances) match the ticket's drawing.
- **All 686 page checks** in eight parts, before the cure of the third walk's find, two at a time beside a random walk: 683 passed. The three others: `the wide forms states` read a list before it was filled (the check's own fault, cured); `a form whose line comes back another way finds it again` and `what changes ten times a second is loaded every one and a half` (0.53 s between the first two loads, for 1.45) failed at a load of 35 to 40. All three passed alone afterwards. The last two hold parts that this ticket doesn't touch.
- **The saved walks** in two halves: the second `all played in 707 s, as it should be`. The first reached its 15 minutes with 146 held and none failed, and what was left was played one by one. Together all 302 paths hold and the 23 in `open/` fail by their names. The 40 that touch Memories were played again after the last cure: all hold.
- **Random walks at Memories** (`run.py --at memories`): the first found a memory that the reader lost at 1100 px (cured, `memory-edited-as-what-is-new-is-marked-and-the-window-gets-wide.json`), and that the judge took a row's "Being changed", which is this tab's alone, for a fault; the second a gap in the judge, which looked for the form of a memory that isn't the chosen one. The third found that a memory whose file went while it was changed under To tidy was then the chosen one, and "isn't there any more" (cured, `memory-gone-while-it-is-changed-under-to-tidy.json`, red on the page as it was). The fourth found nothing in the view, and one write into an account's settings that 0.26.4 makes too (`specs/backlog.md`, under v25/07's walk).
- **Tests**: `test_ui_static`, `test_code_rules`, `test_walk_map`, `test_page_data`, `test_decisionline`: all passed; `-m texts`: 11 passed; ruff and mypy (here and `--platform linux`) find nothing. The whole suite wasn't run here.

## After the critic's round

Each cure has a check that was red without it; 11 breaks more, all red once.

| What the critic found | Check | What it said when red |
|---|---|---|
| The reader left a form when what was chosen before came back | `edit_makes_the_views` | `Garden tools` for `Writing style` |
| The button took the form begun on the view's own choice | `edit_makes_the_views` | `Later` for `The rolls` |
| Tab into the list landed on "Mark all 13 seen" | `tab_goes_to_a_row`: with a word, and with an address that names nothing | `mark seen` |
| Nothing saw a view that chooses anew as news arrives | `news_above_the_views`, before and after the button | `Doors open at six.` for `The menu is written in one file.` |
| "All n" may count what the word leaves out | `every_new_one` | `as many as the word leaves` |
| The arrow keys may scroll the page | `by_keyboard` | `the page scrolls under rows that are in sight` |
| The narrow form may lose a description | `fold_opened_last` | the summary without "Where they are." |
| A press on a half-shown row moved the page | `half_shown_row` | `(162, 128)`: 34 px |

- **An edit is a person's choice** from the moment the focus is in its form, so also in one that was begun before and is shown again. A text whose memory is gone, over what is chosen, isn't: once its memory is back, that is chosen again (`keeps_the_caret`, red with the exception left out).
- **The saved walk** `memory-edited-beside-the-list-while-another-is-chosen.json` left the text only by "Next", so a page that drops it at a press on another row held 12 of 12 steps. It now presses another row too, and fails there at step 13 of 14. A text dropped in `choose` itself it found before as well, at step 11.
- **The walks' judge** pressed the chosen row in the new tab also where the address names one, so an address that names another memory was never found. It now presses there only the other row of the same memory. A page broken so is among the teeth (`run.py --teeth --only "names another memory"`): `nothing found` before, `R4 memories/app/In your notes` now.
- **A lost title in the page's hidden `status`** (`eval.md` 8): an account chooses a decision, which is told by its title, and loses the project. The status keeps a title now only while its row is what the reader shows. `no_word_of_a_lost` searches the whole document, its fields, its title and the tab's storage for the title's words, in the page as it was (not loaded anew):

  | How | Without the cure | With it |
  |---|---|---|
  | nothing at all is left | the title | empty |
  | the window got narrow after the choice, and a fold is open | the title, though other rows are left | empty |
  | the word in the field leaves no row | "Nothing to tidy", the next row, told in its place | the same |

  The words are gone 1.3 to 1.4 s after the access changed: the page asks once a second, and the check allows 2 s, as `account_loses` does. Whoever goes to another view leaves no title there either: `leaveSearch` in `app.js` empties the status.

Runs: Memories' checks 58 ok, in two halves; those of the thread and the shell that share the code 51 ok; the 40 saved walks that touch Memories hold; a random walk there of seven minutes with the changed judge, `new failures: 0`; `test_ui_static`, `test_walk_map` and `test_code_rules` 197 passed, `-m texts` 11 passed, ruff finds nothing. The other views' page checks weren't run again.

## After the second critic

`FAIL` on one path of prd 6, cured by the coordinator with a check that is red without it; no third round.

- **An edit that was left and is shown again** (Edit in what the view chose, type, go to Log and back by a link, then "Mark all seen") lost its form to the newest memory, since only a focus in the form made it the person's choice. Now the drawing decides: the row that is shown and has an unfinished text is the person's choice, whoever chose it. It replaces the listener for the focus. The one exception is a row that stands in for a memory that went with an unfinished text itself: that one is chosen again once it is back. `an_edit_that_was_left` holds the button and "what was chosen before is back"; with the old rule: `('Later', '…/#/memories')`.
- **No check saw a row that the keys choose half in sight.** `keys_choose_is_in_sight` goes down 24 rows and up again. Without the scrolling, and with one only for rows that are wholly out of sight: `('ArrowDown', 'Step 3 is done by hand.', 894.6, 953.7)` in a window of 900 px.

Runs: 113 page checks with a word of this view, none failed.

## The release

On `release/0.29.0`, with 0.28.0 in it, on the Mac.

**A fresh reviewer of the whole diff** said "ship with fixes". They broke thirteen things on purpose; eleven had a check that went red. Their findings:

- **A page check was red on the release's code, the page was right:** `the_reader_stays_in_sight` set the room that the install's window takes by hand, and since 0.27.0 the window writes that itself. The check opens a real window now, also under the strip of another machine's page. Red with a reader that doesn't heed the window: `(None, 600, … 'height': 880 …)`.
- **Days written in another way were no longer new on Home:** "2026-03-08. One menu.", "2026-03-08—One menu.", "2026-03-08) …", "2026-03-08/09: …" and "2026-03-08..2026-03-09: …" counted in 0.28.0 and didn't here, and "2026-03-08 - One menu." had the hyphen in its title. All have their day again, and what stands between the day and the words isn't part of the title. Fourteen lines more in the table, nine of them red before. What begins with a day and goes on as a name ("2026-03-08.md", "2026-03-08-ovens", "2026-03-08's menu") is no dated decision, on purpose.
- **The word in brackets after the day was gone from the project's page:** "2026-03-08 (user): …" stood there whole in 0.28.0, and without "(user)" here. It stands in the muted line under the decision now, and beside the day in 0.30.0's page.
- In the backlog: the rail's "Memories" leaves the word in the field behind, and `untell` in the wide form has no check of its own.

**All page checks**, in two parts side by side: 728 checks, 2 failed.

- `the_reader_stays_in_sight`, as the reviewer said (above).
- `another_machines_page_opens_and_back`: a word that is typed in the field, or a row that is chosen, was lost on the way back when the tab went to another machine's page within 0.3 seconds. What was chosen is written into the address a moment after the last move, or at once by a press on a link, and a machine in the rail is a button. It counts as a link now. The check types and presses in one step of the page: red without the cure, `a word that was typed right before the tab left`. A page that a person loads anew within those 0.3 seconds still begins without the last choice.

**Two tests that `Daily Mac` found red on 0.27.1**, both by a Mac that had too much to do, and neither by a fault of Erudition's:

- `test_a_server_that_crashed_was_not_running`: the test went on once what had started the server was gone, and the server itself could still answer. `kill` waits for the server's own end now. With a kill that takes hold half a second later: two tests red before, none now. In 0.28.0 already.
- `test_a_server_stays_while_other_machines_may_open_its_page`: a server that ends one second after its last use had to hear the switch within that second (in use it's eight hours). The switch is on before that server begins now. With a second and a half before the press: red before, passed now; three seeds of `stalls` pass.

**What ran after the cures, on the release's code:**

| | |
|---|---|
| The page checks that open Memories or a project, in two parts | 183, 0 failed |
| Screenshots of 0.28.0 and 0.29.0 side by side | Memories is new; everything else differs by the version number, or by what had loaded at that moment |
| All saved walks, in three parts | 332 paths, 0 failed |

Beside the pull request's checks, before the merge:

| | |
|---|---|
| The speed tests, on the quiet Mac | 392 passed in 310 s |
| A random walk of 20 minutes, two walkers (seed 1798731757) | 3,776 steps on the page and 973 of the server alone; 61 known failures, none new |

For 0.28.0, the speed tests passed on the quiet Mac (385 in 373 s) before its merge.
