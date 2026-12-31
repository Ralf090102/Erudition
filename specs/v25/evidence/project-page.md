# 09: a project's page

The server's half (branch `v25/09-data`, on top of `v25/08-data`): `erudition/project.py`. The page's half (branch `v25/09-page`) starts at [The page](#the-page).

## The document, for the page's builders

`POST /api/project` has every key that it had. New, or different:

| Key | Is |
|---|---|
| `day` | today by the server's clock, `2026-12-31`. "Due" and the bars go by it, so the page labels them with it and not with its own clock: a page on another machine can have another day |
| `objectives.items[].due` | the day at the very start of the text, or `null`. On ticked ones too |
| `objectives.items[].shown` | the text without that day. Only there when `due` is one, so a row draws `shown ?? text` |
| `objectives.items` | the open ones in the order of `prd.md` 5, then the ticked ones, newest first, as before. Group by `section` in the order of `sections`: what comes before the first group has `section: null` |
| `objectives.items[].inset` | only on an open one that stands under a ticked one: the number of open ones it stands under. It joined with the page's half, which draws the row that far in |
| `objectives.next` | the place in `items` of the one that is next, or `null` |
| `activity.days` | 28 numbers, the oldest day first, today last. The same on each `page` |
| `decisions.items` | the newest 6, where it was 3 |
| `decisions.items[].id`, `aside` | as in Memories ([memories-reader.md](memories-reader.md)) |
| `decisions.items[].line` | the whole line, only for one without a day (its other parts are `null`). For all others it is now `null`, since the parts have the text already. The same in `POST /api/decisions` |

What to know when drawing it:

- **A tick names the line** by `before + text + after`, never by `shown`. `text`, `before` and `after` are the note's, letter for letter, day and all.
- **Due** ("due 30 Dec", in full from the start) is `due <= day`. The two are compared as texts.
- **The panel's one** is `items[next]`. The page must take this over: it draws "Next" itself today, as the first open objective that isn't in a thread, which since the new order can be one with a day to come, one in Later, or one under another.
- **A day in a text**: `2026-12-30: look at it`. The colon belongs to it, and words must follow. `2026-02-31: …`, a day alone, one without a colon ("2026-12-30 look"), one in bold and one further on in the text are text. That is stricter than a decision's line, where the colon may be missing.
- **In a group** those with a day come first, the earliest at the top. One that stands under an open one goes with it, whatever its own day, so `depth` still draws the indent. One under a ticked one is a row of its own among the others, with its own `depth`.
- **"62 entries in 28 days"** is the sum of `days`. `activity.total` counts all of the list, which goes back further. An entry with a day to come is in the list and in no bar.
- **Without an entry in 28 days** `days` is 28 zeros: that is "without those too" of `prd.md` 1.
- **An entry of a ticked objective** has the text with its day, as the note has it: Ticked “2026-12-30: look at it”.
- **An objective in a thread** is found by its whole text in the thread's title, without the day at its start, which can have come after the thread began. A text too short to be looked for alone is looked for with its day.
- **What stands under a ticked objective** stays together where the ticked one's day puts it, with its `depth`, with nothing above it, and with `inset` for how far in it is drawn. So a tick moves no other row, also where the ticked one is still in the note at a later load.
- **When the day ends** the document is old, and the tab that follows it hears of it at its next question: `day`, `next` and `days` are then of the new day.
- **An old server** gives no `next`, `due`, `day` or `days`.

An objective list with days, on 2026-03-10 (shortened to what differs):

```json
{
 "items": [
  {"text": "2026-03-09: Look at the prices", "before": "- [ ] ", "after": " ^prices", "due": "2026-03-09", "shown": "Look at the prices", "section": "Now", "depth": 0},
  {"text": "2026-03-20: Order flour", "before": "- [ ] ", "after": "", "due": "2026-03-20", "shown": "Order flour", "section": "Now", "depth": 0},
  {"text": "Ask what it costs", "before": "  - [ ] ", "after": "", "due": null, "section": "Now", "depth": 1},
  {"text": "Print the menu for the week", "before": "- [ ] ", "after": "", "due": null, "section": "Now", "depth": 0},
  {"text": "2026-03-01: A second oven", "before": "- [ ] ", "after": "", "due": "2026-03-01", "shown": "A second oven", "section": "Later", "depth": 0},
  {"text": "2026-03-05: Clean the oven", "before": "- [x] ", "after": " ✅ 2026-03-06", "due": "2026-03-05", "shown": "Clean the oven", "section": "Later", "depth": 0}
 ],
 "next": 0,
 "sections": ["Now", "Later"]
}
```

The answer of the test vault, held to the fixtures by `tests/test_project.py::test_each_example_in_the_shape_file_comes_from_the_fixtures` (it stands for the one in `specs/v17/evidence/project-data.md`):

<!-- example: a project -->
```json
{
 "path": "01-Projects/Bakery/Bakery.md",
 "name": "Bakery",
 "title": "Bakery",
 "letter": "B",
 "day": "2026-03-10",
 "counts": {
  "objectives_done": 1,
  "objectives_total": 3,
  "waiting": 2,
  "threads": 1,
  "last_touched": "2026-03-10"
 },
 "why": {
  "text": "People order cakes for pickup. Each lost order costs a day.",
  "more": false
 },
 "state": {
  "text": "The order form is live. Prices come next.",
  "more": true,
  "changed": "2026-03-09"
 },
 "decisions": {
  "items": [
   {
    "id": "a1f8e7c96b127384",
    "date": "2026-03-09",
    "aside": null,
    "decision": "prices in one table.",
    "why": null,
    "beat": null,
    "line": null
   },
   {
    "id": "40d2d8d1f73ee4fd",
    "date": "2026-03-01",
    "aside": null,
    "decision": "one form for all orders, simpler than two.",
    "why": null,
    "beat": null,
    "line": null
   }
  ],
  "total": 2,
  "stamp": "50177644f0b5"
 },
 "waiting": {
  "items": [
   {
    "kind": "blocked",
    "title": "Bakery is blocked",
    "detail": "Waiting for the price list",
    "note": {
     "path": "01-Projects/Bakery/Bakery.md",
     "open": "<vault>/01-Projects/Bakery/Bakery.md"
    },
    "command": null,
    "project": "Bakery"
   },
   {
    "kind": "draft",
    "title": "Planned the holiday menu",
    "detail": null,
    "note": {
     "path": "Daily/2026-03-05.md",
     "open": "<vault>/Daily/2026-03-05.md"
    },
    "command": null,
    "id": "d1",
    "date": "2026-03-05",
    "project": "Bakery",
    "what": "Planned the holiday menu",
    "outcome": "",
    "account": "acme",
    "line": "- [[Bakery]] Planned the holiday menu (auto:session, acme) ^d1"
   }
  ],
  "totals": {
   "question": 0,
   "error": 0,
   "check": 0,
   "access": 0,
   "update": 0,
   "blocked": 1,
   "machine": 0,
   "draft": 1
  },
  "total": 2
 },
 "objectives": {
  "items": [
   {
    "text": "Holiday menu page",
    "before": "- [ ] ",
    "after": "",
    "due": null,
    "done": false,
    "done_on": null,
    "section": null,
    "depth": 0,
    "in_thread": false
   },
   {
    "text": "Photos of the cakes",
    "before": "- [ ] ",
    "after": "",
    "due": null,
    "done": false,
    "done_on": null,
    "section": "Later",
    "depth": 0,
    "in_thread": false
   },
   {
    "text": "Order form",
    "before": "- [x] ",
    "after": " ✅ 2026-03-10",
    "due": null,
    "done": true,
    "done_on": "2026-03-10",
    "section": null,
    "depth": 0,
    "in_thread": false
   }
  ],
  "next": 0,
  "writable": true,
  "sections": [
   null,
   "Later"
  ],
  "done": 1,
  "total": 3
 },
 "threads": [
  {
   "thread": "thread-bakery",
   "title": "Order form",
   "project": {
    "letter": "B",
    "name": "Bakery",
    "path": "01-Projects/Bakery/Bakery.md"
   },
   "machine": "my-laptop",
   "state": "idle",
   "since": "2026-03-10T07:49:00.000Z",
   "waiting_known": true,
   "tokens": 48500,
   "compactions": 0,
   "compacts_at": 167000,
   "share": 0.2904,
   "near": false,
   "groups": null,
   "reserve": 33000,
   "frees": null,
   "turns_left": {
    "turns": 237,
    "mark": "≈"
   },
   "ridge": null,
   "link": "https://app.t3.codes/threads/env-page/thread-bakery",
   "compact": false
  }
 ],
 "activity": {
  "items": [
   {
    "kind": "log",
    "at": "2026-03-10",
    "text": "Fixed the form rejecting long names",
    "outcome": ""
   },
   {
    "kind": "log",
    "at": "2026-03-10",
    "text": "22 commits",
    "outcome": "latest: tidy the form"
   },
   {
    "kind": "log",
    "at": "2026-03-10",
    "text": "Fixed the order form",
    "outcome": "Live, two orders resent"
   },
   {
    "kind": "tick",
    "at": "2026-03-10",
    "text": "Order form",
    "outcome": null
   },
   {
    "kind": "decision",
    "at": "2026-03-09",
    "text": "prices in one table.",
    "outcome": null
   },
   {
    "kind": "decision",
    "at": "2026-03-01",
    "text": "one form for all orders, simpler than two.",
    "outcome": null
   }
  ],
  "total": 6,
  "page": 0,
  "days": [
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   1,
   0,
   0,
   0,
   0,
   0,
   0,
   0,
   1,
   4
  ],
  "stamp": "99a9417718a1"
 },
 "links": {
  "nodes": [
   {
    "path": "01-Projects/Garden/Garden.md",
    "title": "Garden",
    "kind": "project",
    "links": 6
   },
   {
    "path": "Daily/2026-03-05.md",
    "title": "2026-03-05",
    "kind": "daily",
    "links": 2
   },
   {
    "path": "Daily/2026-03-10.md",
    "title": "2026-03-10",
    "kind": "daily",
    "links": 2
   },
   {
    "path": "01-Projects/Bakery/Oven.md",
    "title": "Oven",
    "kind": "note",
    "links": 1
   }
  ],
  "edges": [
   [
    "01-Projects/Garden/Garden.md",
    "Daily/2026-03-05.md"
   ],
   [
    "01-Projects/Garden/Garden.md",
    "Daily/2026-03-10.md"
   ]
  ],
  "points": [
   {
    "of": [
     "01-Projects/Garden/Garden.md"
    ]
   },
   {
    "of": [
     "01-Projects/Garden/Garden.md"
    ]
   },
   {
    "of": [
     "01-Projects/Garden/Garden.md"
    ]
   }
  ],
  "total": 4,
  "more": 0
 },
 "grouped": []
}
```

## 0.27.1's page with this server

0.27.1's `project.js` reads each key that it read. It draws up to 6 decisions, since it draws all that it is given, and says "All 5" beside five that are all there; a day at the start of an objective is part of its text; "Next" can be on another row than `next`. The page checks that count three decisions (`scripts/ui_checks/project.py`: `check_all_decisions_are_asked_for_when_a_person_opens_them`, `check_decisions_that_cant_be_read_leave_the_newest`, `check_an_answer_that_comes_late_changes_no_list_of_decisions`) want six from here on. They changed with the page's half.

## Check 1: `due`, `shown`, `next`

`tests/test_project.py`: 15 forms of a text, each open, with a block id and ticked (`DUE`); 8 orders (`ORDERED`); 13 cases of `next` (`NEXT`); an objective with a day is ticked through `objectives.change` by `before + text + after`, and the note's line keeps its day and gets its tick; and at 19:00 eight hours west of UTC what is due goes by the day there, five hours later by the next one. The press on the page's box is the page's half's.

## Check 2: `activity.days`

`tests/test_project.py`: the 28 numbers against a count of the list's own entries by day over all its pages, for the owner, and for an account that may read the note and not log to it, which gets fewer; the first of the 28 days and the one before it; an entry of tomorrow. `test_the_document_gets_old_when_the_day_ends` holds the moment on the days on which the clocks change. `tests/test_changes.py::test_midnight_brings_a_project_its_next_objective_and_an_empty_day` plays 22:00 to 00:00 on an open page, for both accounts.

## Check 9: an account that may not log to the project

`tests/test_canary_v6.py`: `test_an_account_that_may_not_log_to_a_project_counts_nothing_of_its_log`, and in each state of the sweep `page_leaks` holds each project's bars and total to the entries that the viewer is given. `test_an_entry_that_only_a_projects_bars_count_is_caught` shows that it finds one more.

`uv run pytest -q -n 1 tests/test_canary_v6.py`: 154 passed in 1482.52s, beside other work (load up to 140).

## Check 10: what the document costs

`scripts/page_speed.py` holds the largest project page to its size, 45 KB. Its time was taken beside it: a server on the built vault of `tests/test_page_speed.py`, whose project got 60 open objectives (12 with a day), 110 ticked ones, 122 decisions and 716 entries. One line of the note changes 40 times, and each time the document is asked for; the number is the median of the server's processor time. Three states of the package took turns, each in a process of its own. **Other work ran on the machine (load 20 to 40).**

| | before 08 | 08 | 09 |
|---|---|---|---|
| time, three runs each | 69.7, 72.9, 71.4 ms | 59.0, 59.3, 59.3 ms | 60.7, 58.6, 59.7 ms |
| size, that project | 47.2 KB | 47.3 KB | 51.9 KB |
| size, the project that `test_the_largest_project_keeps_its_size_with_ten_more_threads` builds | 39.6 KB | 39.8 KB | 42.6 KB, under 45 |

Time: 1 % more than with 08, 16 % less than before it. Size: 7 to 10 % more, for the three more decisions and a `due` for each objective. With the text of each decision sent twice, as before, it would have been 14 %.

Not taken: `scripts/page_speed.py` on the real vault, since the installed server is 0.26. That belongs to the release.

## The tests see it

Each of 25 broken variants of `project.py` was put in and taken out again: 24 turn a test red (a day without its colon, a day alone, an impossible one, `text` without its day, `next` in a thread, in Later, under another or by UTC, bars of one page's entries, by UTC or a day off, midnight by the morning's offset, the Log of an account that may not log, …). The one that doesn't, digits of any script in the day, changes nothing: Python takes no such date.

## The runs

On 2026-12-31, beside other work on the machine (load 20 to 140):

- `tests/test_changes.py`: 233 passed. `test_home`, `test_project`, `test_page_data`, `test_ui_routes`, `test_decisionline`, `test_code_rules`, `test_declared_files` and `test_ui_static` together: 665 passed.
- `pytest -n 0 -m "speed or not speed" tests/test_page_speed.py`: 30 passed; the speed tests of `tests/test_decisionline.py`: 5 passed.
- The new tests that wait, with the seeds 1, 2 and 3 of `tests/stalls.py`: 5 passed each time.

## The page

`project.js`, `project.css`, the new `daybars.js`, and `fitLine` in `dom.js`: a part of the class `opens` shows one line, and its button is there only while that line is cut or something stands under it. No change was needed in `waiting.js`, `drafts.js` or `style.css`: `.project-panel` gives the colour roles the panel's values, so a draft's form and a question are in the panel's inks as they are.

How a few things were settled, where the ticket left them open:

- **Next stays on its row** ("Next · due 9 Mar") only while something that waits has the panel. Else the panel says it.
- **One ticked while it is Next** keeps the panel until the view is left, which then reads "Next · done".
- **The done ones** stand in a last group "Done", 3 at first and "37 more", as before.
- **Two groups of the same name** in a note are one group on the page.
- **A day more than half a year away** has its year ("due 2 Jan 2025").
- **A line with nothing under it** that isn't cut is a button that takes no press, so it is no stop of Tab.
- **"Updated 9 Mar"** stands under State, since the head with "Open the note" had no room for it.
- **One filled button:** while the panel holds one, "Add" of a new objective is outlined.
- **A decision that is open** stays open when its why gets other words: its key is its day and how it begins.

Found on the way: in 0.29.0 no objective of a project's page is indented under its parent (`.goal-list .objective` took the padding of `.in1` away). It is now.

And a project's page without its note ("Nothing is at this address", with a text in hand under it) was pulled apart over the whole height of the window, in 0.29.0 too: the rule that gives the columns their full height held without columns. `check_a_text_stays_when_its_projects_note_is_deleted` holds the parts together now; it was red before.

What was already so: of two objectives that are the same to the letter the server changes none, and the page says that it wasn't saved.

A page that holds its reload back for a text in hand can be given an older version's document, when the server went back: it has no `day` and no `days`, and the page broke over that. It now takes its own day and draws no bars (`check_a_server_that_went_back_leaves_the_text_in_the_panel`, red before).

## Check 1, on the page

`check_an_objective_with_a_day_is_ticked_with_its_day`: the rows say "due 9 Mar" and "20 Mar", their texts have no day, `2026-02-31: …` is text, and the note's lines read `- [x] 2026-03-09: Look at the prices ✅ 2026-03-10`.

## Check 3: the panel

`check_the_panel_shows_the_one_thing_that_leads`: a question, a draft, a blocked project, Next due, without a day and with one to come, the last days alone, and nothing. In each: one panel (none with nothing), no text in it in an ink that isn't the panel's, red only on a question, one filled button at most, also while an objective is being added, and axe.

## Check 4: a draft in the panel

`check_a_draft_is_changed_approved_and_discarded_in_the_panel`, and `check_a_text_begun_in_the_panel_stays`: through news, a question that comes, and another version; the reload follows once the text was dropped, and then the question has the panel. The focus is on the form's button there, since the page draws nothing while a person stands in a text.

## Check 5: only the box ticks

`check_only_the_box_ticks_an_objective` (a press on the text and "More" open and send nothing; six presses 15 px off the box's middle tick and untick; choosing words is no press), `check_the_objectives_go_by_the_keyboard_alone`, `check_ticks_and_an_undo_leave_every_row_where_it_is` (every row's place and indent to the pixel, also after the list was read again, with and without something in the panel), and beside them `check_what_stands_under_a_ticked_one_is_no_child_of_the_row_above` and `check_the_same_objective_twice_keeps_two_boxes`.

## Check 6: how high it is

`check_every_text_is_one_line_until_it_is_opened`, with 60 objectives, 85 decisions and 480 entries, one of 3,000 characters. Heights at 1380 px, the same vault with the package of `v25/08-page` and with this one:

| | Objectives | Decisions | Activity | together |
|---|---|---|---|---|
| 0.29.0 | 4,344 | 421 (3 of them) | 3,076 | 7,841 px |
| 0.30.0 | 1,087 | 258 (6 of them) | 771 | 2,116 px, 27 % |

It goes by how long the texts are. These have 119 characters on average, of 13 to 188; the lines of this repo's own backlog have 248 in the middle. With short ones, 55 on average, it is 5,582 and 2,097 px, **38 %, which is more than a third**: a row with its box can't be lower than 33 px.

## Check 7: every width

`check_the_project_fits_at_every_width`: 400, 700, 979, 980, 1380 and 1616 px of window, and 979 and 980 px of room, where the form changes, by night and by day: nothing wider than the view, the order, one stop of Tab for the bars, axe. `check_a_word_as_long_as_a_line_widens_nothing` has an address of 250 characters in each part, folded and opened. `check_the_last_days_are_bars_by_their_share_of_the_fullest` holds the bars, their keys and their tip, with the server's day another than the browser's.

## Check 8: what isn't there

`check_a_part_that_isnt_there_leaves_no_gap`: without objectives, without Why, without Why and State, without an entry.

## Each new check is red without its rule

22 broken copies of the page, one line each, against the new checks: all red. Among them: what is next leads before what waits, a text of the panel in the page's ink, two filled buttons, a question takes the panel from a draft in hand, a press on the text ticks, a box of 24 px, a ticked one goes to the done ones, two lines for a decision, 60 in a group, bars by their share of the sum, by the browser's day or in red, the days before what leads, an empty half of the panel, a parent that loses a child. Red bars were green at first; the check compares the bars' colours since.

## The walks

`maps/project.json` has the new controls (the bars, a decision, an entry, "More" of an objective, of Why and of State, "n more" of a group), and `maps/around.json` a new event: another program adds a long objective with a day. Once something was ticked on a project's page, the judge leaves out of the comparison with a new tab what is this tab's own by then: "Next", what each group counts, and which of the done ones are shown.

Two random walks of ten minutes on the project's page (`run.py --at project --minutes 10 --walkers 2 --page`) found three things:

- A project whose note was deleted never said so: a fault of this ticket, as the page copied the document it was given and so lost its tag. Cured; two page checks of the shell found it as well.
- An entry that was opened while the window was wide, and whose text has room on one line once it is narrow, stays open and can be closed. The judge took that for a difference from a new tab. It was the judge's mistake; the path is `entry-opened-while-wide-and-the-window-gets-narrow.json`.
- The bar says "This page reloads once your text is saved." beside a text whose project is gone, while a line for the inbox that didn't arrive stands in its field. The bar is right, since that line can be saved. The judge asks about the line now; the path is `line-comes-back-to-its-field-beside-a-text-of-a-renamed-project.json`, and it failed on `v25/08-page` as well.

What they met beside these is known (`R2-6`, `R2-8`, `R2-9`).

## The page's runs

On 2026-12-31, on the branch with `v25/07-thread-wide` and `v25/08-page` merged in:

- **Page checks of the project, Home, a thread and the shell**, in two halves: 480 checks, 2 failed, both "a note that is gone stays gone", from the fault named above. After its cure, those that had run before it, all of the project's, and all others that open a project's page: 246, 0 failed. After the last change to `project.css`, all 93 of the project's: 0 failed.
- **Tests:** `test_ui_static`, `test_code_rules`, `test_walk_map`, `test_ui_check` and `test_walks`: 840 passed, on the last state of the code. Before the last two merges and cures: `test_project` with three of these, 312 passed; `test_changes`, `test_page_data`, `test_ui_routes`, `test_canary_v6` with two of them, 1311 passed. No file of the server changed since.
- **The saved walks**, on the last state of the code: all 305 that have to hold do, and the 23 known faults fail as they are written down. The two parts ran beside the tests above and met the command's own time limit ("it took too long") after 290 of them; the 38 that were left were then played one by one with `--path`. An earlier run of both parts, before the last change, ended by itself: "as it should be".
- **The broken pages of the walks** (`run.py --teeth`), in two parts, since the judge changed: all 199 are found, each by its own rule.
- `ruff check erudition tests` and `mypy erudition` (also with `--platform linux`): nothing found.

Not run: the whole suite and all page checks in one go, which is CI's and the coordinator's (check 11).

## After the critic

The critic passed the ticket and named what no check saw. On the final code, with `v25/08-page` at c31b326 merged in:

- **An edited draft keeps the panel** also when nobody stands on it: `check_an_edited_draft_keeps_the_panel_once_nobody_stands_on_it` takes the focus out of the form, and then the project gets blocked. Red without the line in `firstOf` (the form is gone).
- **"Next" after the view was left:** `check_next_is_the_following_one_once_the_view_was_left` ticks it, goes Home and comes back. Red without `P.next = null` in `enter` ("Next · done" stands there still).
- **"More" says whether its text is open:** `cut()` in `dom.js` sets `aria-expanded` now, so in each view that cuts a text: the panel, State, a roadmap's amendments, the drafts and what waits on Home and in a thread. `check_each_more_says_whether_its_text_is_open` was red before.
- **Two groups of the same name** were played and stand in the backlog.
- **Check 6** was measured again: 2,116 px with the long texts (27 %) and 2,097 px with the short ones (38 %).
- **Check 10** was measured again, since `inset` had come. The same way as above, but with 10 open objectives under ticked ones and 954 entries; five runs of each state in turns, load 12 to 15:

| | before 08 | 09 without `inset` | 09 |
|---|---|---|---|
| time, the middle one of five | 66.0 ms | 54.0 ms | 53.7 ms |
| its five runs | 63.8 to 68.7 | 51.9 to 56.5 | 51.5 to 55.7 |
| size | 50.1 KB | 54.9 KB | 55.0 KB, 10 % more than before 08 |

Run: the 21 page checks of the project, Home, a thread and Settings that open a cut text or look at the panel, 0 failed; `test_ui_static` and `test_walk_map`, 156 passed; `ruff check erudition tests scripts/walks`, nothing found.

## The release

On `release/0.30.0`, with 0.27.0 to 0.29.0 in it, on the Mac.

**A fresh reviewer of the whole diff** said "ship with fixes". They broke twelve rules on purpose, and each had a check that went red. Their findings:

- **An install's window lay over the end of a project's page, and nobody could scroll it free:** the rule of this ticket's `project.css` for the page's own padding outranked the one with which every view leaves room for the window (v25/03), which this branch hadn't seen. `check_the_end_of_a_project_can_be_read_beside_an_installs_window` holds it at 1380 and 700 px. Red before: Activity and Links ended at 900 px, under a window that begins at 609.
- **A short objective with a day was "Next" though a thread works on it:** "2026-03-01: Buy flour" and a thread of that very name. Without its day the text is too short to be looked for in titles. With its day it is looked for too, up to the end of a word. `test_the_next_objective` has it, red before.
- README said that everything under the panel is one line, and what Next is less exactly than the page does it. Both sentences are put right, and its pictures of Home, a thread and a project are new.

**What ran after the cures, on the release's code:**

| | |
|---|---|
| All page checks, in three parts | 758, 0 failed |
| Screenshots of 0.29.0 and 0.30.0 side by side | A project's page is new, with its decisions, roadmap and inputs in it; everything else differs by the version number, or by what had loaded at that moment ("Syncing" and "Synced", "Show steps" under a failed install) |
| The tests of the modules that changed | 1,017 passed; `ruff`, `mypy` for macOS and for Linux |
| All saved walks, in three parts | 334 paths, 0 failed |
| The speed tests, on the quiet Mac | 392 passed in 308 s |
| A random walk of 20 minutes, two walkers (seed 1798734316) | 4,661 steps on the page and 1,162 of the server alone; 48 known failures, one new, which was the judge's own: [walk-finds.md](walk-finds.md), section 8 |
