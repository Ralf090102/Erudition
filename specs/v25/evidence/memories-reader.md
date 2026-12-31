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
- **The mark** takes a moment and a day: `at` of the newest memory listed and `decided`, the day of the newest decision listed. When there are more than are listed and one of the two kinds isn't among the listed, that kind stays new after the press.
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

A table of 24 written lines: both parts, one, none, brackets after the day, "Why:" twice, "Beat:" before "Why:", a day there isn't. `test_what_is_new_and_the_projects_page_say_the_same_of_each_decision` writes all 24 into a project's note, and into one beside it, and compares what `/api/memories` and `/api/decisions` say of each, by `id`.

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
- The address is written 300 ms after the last choice or letter, and at once when the view is left. A load of the page asks for the address as it was, whatever `pagehide` writes, so the page's own reload waits until it is written (`settles` in `holds`; `isSettling` in `state.js` is what the reload asks).
- A view may say with `S.focus`, while it is drawn, where the focus of a control that went is to go (`app.js`).

Each check was red once against a copy of the page with one thing broken, 54 breaks in all; they stand below what they broke.

