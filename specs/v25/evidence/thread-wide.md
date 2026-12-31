# The thread's page uses a full window (v25/07)

## `room.js`, which 08 uses too

`erudition/ui_static/room.js` says which form a view is drawn in. It has one function:

```js
import {isWide} from "./room.js";
```

- `isWide()` is true from 1100 px of room on. The room is the width of `#main` less the page's two sides of 36 px. A scrollbar that takes room counts as room: a form higher than the window would else take away what it was chosen for.
- A view calls it each time it is drawn, in `view()`. That is all: when the room crosses 1100 px, the page is drawn anew by itself, also while a text is half typed (it has to be an open edit then). A view that didn't call it since it was entered isn't drawn by that.
- The view's own element, the one that stands in `#app`, says `spread` in its class then. `style.css` lets the view grow up to 1640 px, from its left edge. (The first commit said `wide`, which is the class of a note's tables: their ground came with it.)
- No line in `ui.py`: its `static_files` reads the whole folder when the server starts.
- In page checks, `with_room(page, 1100)` of `scripts/ui_checks/shell.py` makes a window that leaves a view that much.

Check: `ui_check.py --only room_says`. Red without the file (`Failed to fetch dynamically imported module`), red while the answer was kept over a drawing (`[1, 1, 0]`: drawn again at 900 px after 1000 px), and red when a view that never asked was drawn. It counts the drawings that `room.js` starts, since the page also draws when news come.

Since that commit the file also keeps the second column. An element of the class `beside`, with the first column's element right after it in the page, stays in sight and scrolls by itself while the first one is the longer of the two; `app.js` puts it back where it was after each drawing and on the way back to the view. A view without such an element is none of its business. `--gone` is the height of the bar of a lost server.

**With ticket 03:** `--foot`, on the page's root element, is the room that something over the page's lower edge takes from the column. The install's window sets it (`place` in `installwindow.js`). The page check `the_right_column_ends_above_an_installs_window` opens that window beside a story of 300 events and scrolls the column to its end at three places of the page: the last row stands above the window. Red when `thread.css` leaves `--foot` out (848 px against the window's upper edge at 609).

## The checks

All are in `scripts/ui_checks/thread.py` under "a full window (v25/07)", run with `ui_check.py --only <words>`. The made-up threads: a story of 1, 5 or 300 Log lines ten minutes apart, put over the page's own answers (`made_up_thread`), and a context made from a seed (`grown_thread`): 20 to 160 steps, one in eight of 8k to 30k tokens and the others of up to 2.5k, a limit of 167k or 367k, compacted where it is full, and in three threads of five up to four times more at any place; each step's largest item is a file with a short or a long name.

Each check was red once against a copy of the page with one line broken, 32 breaks in all; below, what was broken.

### 1. Below 1100 px nothing moved

A script took every box in the band and the view (place, size, letters, colour, border) and a picture of the whole page, from 0.27.1 (ticket 06's build, with the critic's line for Settings) and from this one, in turn: the thread at 400, 699, 700, 900, 1048 and 1099 px, unfolded at 400, 900 and 1048, "How it got here" at 400 and 1048, with 100 % and 1,000 turns and without a chart at 400, 700 and 1048, and Home in windows of 400, 900, 1280 and 1920 px.

`thread-1048: 418 and 418 boxes, 0 other; pixels that differ: None`, and so for all 18, but for Home at 1920: no box, 31 pixels by one step of grey, which two runs of the old build differ in as well. One run of three met the line "Syncing…" at one width in the old build.

`with_less_room` keeps the numbers: the small chart's width, height and letters and the panel's letter sizes, at 700 and 1048 px of room, on Home and on the thread. It passes on 0.27.1's page too. Red with a chart 4 px higher and with another letter size in the panel.

### 2. The panel over both columns

`full_window`: at 660 (1920 px at 200 %), 1048, 1099, 1100, 1380, 1616 and 2200 px, with a share of 100 %, 1,000 turns and a question of 600 characters. Red with the panel over the story alone, and with a view that grew on over 1640 px.

### 3. The column stays

`right_column_stays`: 300 events at the start, in the middle and at the end, as it opens, with every group unfolded, with 320 px taken at the foot and with the bar of a lost server; the mouse wheel over it scrolls it, and the page goes on at its end. `another_machines_strip`: the same under the strip of another machine's page. On paper the column stands whole beside the story. Red without the room at the page's end, without `--gone`, without `--foot`, without the strip, and without the rule for paper.

### 4. One and five events

`column_longer`. Red when the column always scrolled by itself.

### 5. The chart's letters and names

`names_at`: 50 charts (seeds 0 to 49) at each of four widths, 200 in all: letters of 9 px, 220 px high, no name over a label, a dot, another name or the edge; no label over another; each name is the step's largest item and that item's size, stands within 20 px of that step's own dot, and every dot's tip says it. Two names or more at 1100, 1380, 1616 and 2200 px of room: 40, 42, 43 and 43 of 50. A name that has no place is left out (in some of the 200 it is, and the check wants that). One with six compactions, one with a name that turns the direction of writing. Red with names over labels, with labels over each other, with a name beside another step's dot, and with the name's direction let out.

`one_of_its_form`: a dot has the focus while the window goes over 1100 px both ways. The chart is each time the one of its form, with letters of 9 px in the wide one, the focus is on the same dot, and the chart follows its width and the news. Red as it was built first: the wide chart stayed in the narrow form (`0 0 304 220` at 700 px).

### 6. An account

`account_sees_at`: the thread took in a note that its account may know of, one that it may not, and a file of another repo. The account reads "Oven.md", "a vault note" and "a file" at the jumps and in the tips, and the garden's name stands nowhere in the panel; the personal account reads all three names. Red with one more letter in the name, and with the items given to the page as they are. `pytest tests/test_canary_v6.py`: see the end.

### 7. Nothing jumps

`nothing_jumps`: page at 5,000 px, column at 200: news, a group unfolded with the mouse and folded with the keyboard, news with the focus in the column, an objective ticked, a note and Back. `outgrows`: a group that makes the column the longer one moves nothing under the pointer, nor does a story that becomes the longer one. Red without each of the four lines that keep the places.

`goes_to_a_place`: news take away the switch that has the focus, the last of 30. The focus goes to the head of its group, which is brought into sight, in a column that scrolls by itself and in one that goes with the page. Whoever had scrolled away from the switch stays where they look (at first the column went back to the focus). Red without the line that brings it into sight, with the page's place put back after the focus and not before, and for one who had scrolled away.

`story_that_goes`: the critic's second round found that a press on "All N" in the story, whose button goes with it, took the page from 0 to 435 px: the focus went to a place in the column, which was then brought into sight. Only who was at a place in the column is followed there now. Red with the line as it was. `goes_to_a_place` also holds a column that scrolls by itself with the page at its top; red when "in sight" asks the window alone.

`columns_place`: Back from another address in the same tab, Back from another machine's page, and that page's link back: a new document each time, with the page and the column where they were. Red without the column in what the page writes down as it leaves, for each of the two ways. **A reload begins at the top**, in 0.27.1 as well and in every view (in the backlog).

### 8. Tab, a half-typed text, axe

`tab_follows`: at 400, 900 and 1380 px; what the focus comes to is in the window; axe finds nothing, day and night. `half_typed`: a wish for the compaction and a draft, over 1000, 1380, 600 and 1200 px: text, focus, cursor, and the field in sight. Red with the column after the story, without the cursor put back, and without the field brought into sight.

### 9. No empty half

`no_half`: without a chart, without both, without Compacting, without a context, and without anything beside the story. Red when one part alone took the first half.

### 10. The edge cases

1, 5, 300 events: 3 and 4. All groups unfolded: 3. No context, no project, no drafts: 9. The long question, 200 % zoom: 2. Another machine: 3. Six compactions, the account: 5 and 6. The reader over the column: `note_opens_over`. From 1500 to 1000 px while a text is typed: 8. Beside the ticket's list: `scrollbar_that`, where scrollbars take 15 px of the room, no form is drawn for ever anew (red when the room was taken without them). The walks' windows have a fourth width, 1500 px, so the release's walk goes through the wide form.

### 11. How long a drawing takes

300 events, all shown, at 1380 px of room: the browser's own count of the main thread's time for a drawing (script, layout and paint), 0.27.1 and this one in turns, 80 turns of 8 drawings each, beside other work.

`80 turns: median old 31.6 new 32.7 = 1.034; lower quartile 30.5 31.7 = 1.040; median of the turns' ratios 1.039; sums 1.035`

Entering the view from the Log, 30 turns: `ratio of medians 1.015`.

## The runs

- Page checks of the thread, Home and the shell, 382 in two halves side by side: 379 passed. Three measured in several looks and met a redraw between two of them while the machine was at a load of 130; they measure in one look now and pass (`today_s_lines`, `subagents_rows_at`, `room_says`).
- After the critic's round, all of them once more, 386 in two halves: 385 passed. The other one, `a_refusal_moves_no_focus_in_another_thread`, stands in for a thread that the server doesn't know, and a question for news that came in time under load said so. It answers that question too now, and passes with one asked on purpose.
- After the critic's second round and its cure: `story_that_goes`, `goes_to_a_place`, `nothing_jumps`, `outgrows`, `tab_follows`, `one_of_its_form`, `full_window`, `right_column_stays`, `columns_place`, `half_typed`: passed. `tests/test_ui_static.py` 138 and `tests/test_code_rules.py` 44 passed. All page checks run once more before the release.
- `run.py --saved` (before that round; no saved path has a window that gives the wide form): the second half `all played in 896 s, as it should be`. The first reached its limit of 15 minutes beside other work; the 11 paths it hadn't come to were played alone, `all played in 54 s, as it should be`. Of 322 paths, 298 hold and 24 fail as known.
- A random walk of five minutes on the thread's page in windows of 1300 to 1920 px, in a copy: one new failure, which 0.27.1 has as well, three times of three (in the backlog as `R1-5`).
- Five minutes more after the critic's round: one new failure, three times of three on 0.27.1 too: a misjudgement of the walker, cured since ([walk-finds](walk-finds.md)).
- `pytest tests/test_canary_v6.py tests/test_walks.py`: 780 passed. `tests/test_ui_static.py tests/test_code_rules.py tests/test_walk_map.py tests/test_ui_check.py`: passed.
- Not run: check 12 (the release and its walk of 20 minutes) and check 13 (the user's), which aren't this ticket's builder's.

## The release

On `release/0.28.0`, with 0.27.0 and 0.27.1 in it, on the Mac.

**A fresh reviewer of the whole diff** said "ship with fixes". They broke eight rules on purpose, and each had a check that went red. Their findings:

- **The install's window took its height off the right column where the two don't even meet:** in a window of 2560 by 800 px the column was 170 px high. Now it keeps its height there, and `the_right_column_ends_above_an_installs_window` holds it (red before: 291 px less). Where they meet, up to about 2,240 px, the column still ends above the window, so that its last row can be reached: beside a failed install with a long reason that leaves 270 px in a window 900 px high and 70 px in one of 700, until somebody presses Close.
- README named the room for the window ("1100 px or more beside the rail"). It says "a window of about 1,400 px or more" now, and that the column scrolls by itself.
- A reload for a new version begins at the top of the page: known, in the backlog.

**What ran, on the release's code:**

| | |
|---|---|
| All page checks, in three parts side by side | 692 checks, 2 failed. Both were faults of the checks: a server that is killed in the middle of an answer leaves a message in the browser that the check didn't know, and a route of one check was still under way as the next began. Both were provoked on purpose, cured, and pass |
| Screenshots of 0.27.1 and 0.28.0 side by side | the wide thread is new; everything else differs by the version number, or by what had loaded at that moment |
| Twelve old finds of the walker, played again | eleven were misjudgements and are cured with a planted fault each, one is Erudition's and is saved as an open path ([walk-finds](walk-finds.md)) |
| All saved walks, in three parts | 328 paths, 0 failed |
| `test_ui_static`, `test_code_rules`, `test_ui_check`, `test_walk_map`, `test_walks` | 849 passed |

The random walk of 20 minutes found one new failure, which 0.27.1 has as well and which is a known one under a wrong name ([walk-finds](walk-finds.md), 7). The speed tests ran beside the pull request's second round of checks and before the merge; their result stands with 0.29.0's. The first round was red with Python 3.11 alone: a page check used a backslash inside an f-string, which 3.11 can't read.
