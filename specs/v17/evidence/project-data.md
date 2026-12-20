# v17 ticket 08: the project's data

What `/api/project` gives the project view (11) and the links graph (12). Every JSON example below is cut from `tests/fixtures/page/*.json` by `tests/test_project.py::test_each_example_in_the_shape_file_comes_from_the_fixtures`, so it can't drift from the code: after a change to the fixtures, `PAGE_FIXTURES=write env -u CLAUDE_CONFIG_DIR uv run pytest tests/test_ui_routes.py tests/test_page_data.py tests/test_project.py -k "every_route or shapes_file or shape_file"` writes all three. The prose is by hand. `<vault>` stands for what differs between runs. The code is `erudition/project.py`; the route is `Server.project` in `erudition/ui.py`.

The measurements are at the end.

## Asking: `POST /api/project`

Body `{"path": "<vault-relative path of a project note>", "page": 0}`. `page` (a whole number from 0, default 0) picks which twenty Activity items come back; every other part is the same on every page.

- A path that isn't a note, or a note the account may not read: **404** with the same body as every other route's missing note, byte for byte (the canary sweep checks it against `01-Projects/Nope/Nope.md`).
- A note the account may read that isn't a project: **400** with the reason, `"<path> isn't a project note: its type is <type>."` (or `it has no type`). A project is a note whose `type` is `project`, or, without a `type`, one the note interface's `locations` map to `project`.
- `page` that isn't a whole number from 0: **400** `"page is a whole number from 0."`; no `path`: **400** `"path is missing."`.

<!-- example: a note that isn't a project -->
```json
{
 "error": "01-Projects/Bakery/Oven.md isn't a project note: its type is note."
}
```

<!-- example: a note that isn't there or can't be read -->
```json
{
 "error": "There is nothing here to show: no such file, or no access to it."
}
```

## The document

<!-- example: a project -->
```json
{
 "path": "01-Projects/Bakery/Bakery.md",
 "name": "Bakery",
 "title": "Bakery",
 "letter": "B",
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
    "date": "2026-03-09",
    "decision": "prices in one table.",
    "why": null,
    "beat": null,
    "line": "2026-03-09: prices in one table."
   },
   {
    "date": "2026-03-01",
    "decision": "one form for all orders, simpler than two.",
    "why": null,
    "beat": null,
    "line": "2026-03-01: one form for all orders, simpler than two."
   }
  ],
  "all": [
   {
    "date": "2026-03-09",
    "decision": "prices in one table.",
    "why": null,
    "beat": null,
    "line": "2026-03-09: prices in one table."
   },
   {
    "date": "2026-03-01",
    "decision": "one form for all orders, simpler than two.",
    "why": null,
    "beat": null,
    "line": "2026-03-01: one form for all orders, simpler than two."
   }
  ],
  "total": 2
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
    "line": "- [ ] Holiday menu page",
    "done": false,
    "done_on": null,
    "section": null,
    "depth": 0,
    "in_thread": false
   },
   {
    "text": "Photos of the cakes",
    "line": "- [ ] Photos of the cakes",
    "done": false,
    "done_on": null,
    "section": "Later",
    "depth": 0,
    "in_thread": false
   },
   {
    "text": "Order form",
    "line": "- [x] Order form ✅ 2026-03-10",
    "done": true,
    "done_on": "2026-03-10",
    "section": null,
    "depth": 0,
    "in_thread": false
   }
  ],
  "writable": true,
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
   "since": "2026-03-10T07:45:00.000Z",
   "waiting_known": true,
   "tokens": 48500,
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
   "link": "https://app.t3.codes/threads/env-page/thread-bakery"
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
  "page": 0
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
 }
}
```

### Header band

- `path` (the note's own spelling), `name` (its file name without `.md`, as the rail names projects), `title` (its H1, else `name`), `letter` (the tile letter, `name`'s first, upper case).
- `counts`: `objectives_done` and `objectives_total` (0 and 0 without an Objectives section), `waiting` (= `waiting.total`), `threads` (= the length of `threads`), `last_touched` (the newest Activity item's `at`, so a day or a day and time; `null` with no activity). No count of finished threads (T4).

### Facts

- `why`: `{"text", "more"}`, the first paragraph of `## Why` as one line (its lines joined by a space; a `###` heading or a blank line ends it), and whether anything follows it in the section. `null` without the section.
- `state`: as `why`, plus `changed`: the day the lines under `## State` last changed, by `git blame` of those lines in the vault (the newest commit among them; a line not yet committed counts as the file's own time), in this machine's time zone. `null` when the vault isn't a git repo, git can't answer within 5 s, or the section is empty.
- `decisions`: `{"items", "all", "total"}`, `null` without a `## Decisions` section. Read from the section's top-level list items and from its spill notes, the notes beside the project note whose name holds "Decisions" (the note interface's spill rule, and the same rule `home` uses for "new since you last looked"); a spill note the account may not read is left out whole. Each item is `{"date", "decision", "why", "beat", "line"}`, taken apart from the one-line form `YYYY-MM-DD: <decision>. Why: <why>. Beat: <option>.`; `why` and `beat` are `null` when the line has no `Why:` or `Beat:`. A line without the leading date isn't taken apart: it is given whole in `line` with the other four `null`. Order: dated lines newest first (lines of one day in the notes' order), then the undated ones in the notes' order. `items` is the newest 3, `all` every one, `total` their count.

### Work

- `waiting`: Home's Waiting on you for this project only, in its shape (`{"items", "totals", "total"}`, `WAITING_KINDS` order, the first 5 of each capped kind): the project's listed threads that wait on an answer (`question`, with the question's text when 05 gives it), the note's `blocked` frontmatter (`blocked`), its drafts (`draft`, by the draft's `[[project]]`), and `error` when a Daily that may hold drafts couldn't be read. Doctor's checks, access changes and quiet machines are never a project's.
- `objectives`: `{"items", "writable", "done", "total"}`, `null` without a `## Objectives` section. Read through `objectives.read`, so ticking an item is the existing `/api/objectives` route with its `line`. Open items first in the note's order, then done ones by their `✅` date, newest first (done without a date last). An item: `text`, `line`, `done`, `done_on` (the `✅` date or `null`), `section` (its `###` heading, `null` above the first), `depth`, `in_thread`. `in_thread` is true for an open objective of 12 characters or more whose whole text a listed thread of this project holds in its title, case and runs of spaces aside. "next" (the first open one) is the page's to mark.
- `threads`: the rows of `/api/active` (05's shape, `ridge` only on the fullest of all the viewer's threads) whose `project.path` is this note.

### Activity

`{"items", "total", "page"}`: twenty items of page `page`, newest first, and the count of all. Three sources only:

- the project's Log lines of the last 365 days (for an account only when it may log to the project, as `recent_log` has it): `{"kind": "log", "at", "text", "outcome"}`, `at` a day, or a day and `HH:MM` when the line starts with a time (taken off `text`, as Home does); `text` and `outcome` are the line's two sides of `→`, `outcome` `null` for a line of another shape (then `text` is the line without its `- `);
- objective ticks: `{"kind": "tick", "at": "<done day>", "text", "outcome": null}`, left out on a day when a Log line of this project holds the objective's text (case and spaces aside);
- dated decisions: `{"kind": "decision", "at": "<day>", "text": "<decision>", "outcome": null}`.

Within a day the timed Log lines come first, newest first; then the untimed Log lines in the order Home lists them (the Daily's newest line first), then the ticks and then the decisions, each in its note's order. Lines such as "Thread started" or "Memory saved" exist only as Log lines.

### Links

`{"nodes", "edges", "points", "total", "more"}`, built from the search index's `page_links` (wikilinks and in-vault markdown links), brought up to date once per request (`search_index.current_index`; without FTS5 the notes are read instead). **Web links aren't stored in the index, so there are no web nodes** (plan amendment, 01 §3): 12 draws four kinds.

- `nodes`: the notes linked from or to the project, the 40 with most links first (ties by title, then path). A node: `path` (what to open), `title` (its H1, else its file name), `kind` (`project` for a project note, `memory` under the interface's memory folder, `daily` for a Daily note, else `note`), `links` (how many notes it links with, either way, the project included).
- `edges`: `[path, path]` pairs of shown nodes that link with each other, either way. The project's own edge to each node is implied.
- `points`: the notes one step further (linked with a shown node, not the project and not a node), as bare points: `{"of": [the shown nodes' paths it links with]}`. No name or path of their own.
- `total`: how many notes the project links with; `more`: those beyond the shown 40, for "N more in the list".

A note the account may not read is absent from `nodes`, `edges`, `points`, `total`, `more` and every node's `links`, as if it didn't exist; so are links from it. Here is the same Bakery for acme, which may read Bakery's folder and not Garden or the Daily notes:

<!-- example: the same project for acme, its links -->
```json
{
 "nodes": [
  {
   "path": "01-Projects/Bakery/Oven.md",
   "title": "Oven",
   "kind": "note",
   "links": 1
  }
 ],
 "edges": [],
 "points": [],
 "total": 1,
 "more": 0
}
```

## What the account may see

Every part goes through `access.AccountView`, and the canary sweep (`tests/test_canary_v6.py`) asks `/api/project` for every planted path in every broken state of the vault, as both work accounts. Three filters joined `PAGE_FILTERS`, each shown red when given the personal account's view instead: `project._files` (the note, its spill notes, every link; red with the personal project's Why and the personal notes linked with Tundra), `project._log_entries` (red with a personal Log line about a shared project the account may read but not log to), `project._waiting_page` (red with a Daily's path in the drafts error). `objectives.read`, the active rows and the waiting question keep the filters 05 and v15 gave them. `test_a_work_projects_links_leave_out_the_personal_notes_it_links_with` checks a work project that links to a personal note and is linked from another: none in nodes, edges, points or counts.

## Measured

**On the real vault: not run.** The eval asks for `/api/project` on the real vault as the work account, warm, under 300 ms. The page refuses to start as the work account on this machine, as 01 found (§5), and reading the vault folder outside the vault tools is what this account doesn't do:

```
$ uv run erudition ui --link          # this branch, as the work account
⚠️ erudition ui stopped. The full error is in `erudition access show tuncarp`, from the personal account.
```

Rechecked on 2026-12-20 from `v17/08-project-data-b`: the same refusal. The real-vault bar stays unmeasured until the smoke run (14), after `erudition doctor` from the personal account.

So, as 01 did for the links, the route was timed on synthetic vaults shaped like the real one, with the page's own server over HTTP (`ui.Server`, logged in as each account, the request the page sends). Each vault: N notes of about 4.8 KB with 15 wikilinks, 3 in-vault markdown links and 2 web links each; 131 notes readable by the account `work` (one zone, as the work account reads 131 today, 01 §3); a project note in that zone with 25 objectives, 60 dated decisions and 60 links; 365 Daily notes with three of its Log lines each; 300 commits of the project note (for `git blame`). Cold is the first request (it builds the search index); warm are the ten after it.

```
$ uv run python timing.py <scratch>/v2000 2000 300
vault 2000 notes (131 readable by work), 300 commits of the project note
  personal: status 200, nodes 40 of 425, points 916, activity 1164; cold 4992 ms, warm 287, 224, 236, 236, 227, 205, 244, 193, 231, 192 ms
  work: status 200, nodes 5 of 5, points 9, activity 1164; cold 127 ms, warm 117, 128, 132, 152, 170, 160, 168, 154, 170, 180 ms
$ uv run python timing.py <scratch>/v5000 5000 300
vault 5000 notes (131 readable by work), 300 commits of the project note
  personal: status 200, nodes 40 of 425, points 1145, activity 1164; cold 38927 ms, warm 527, 404, 478, 571, 791, 736, 460, 415, 352, 302 ms
  work: status 200, nodes 0 of 0, points 0, activity 1164; cold 300 ms, warm 273, 229, 202, 244, 247, 223, 186, 243, 246, 187 ms
```

- **The work account holds the bar** on both: 117 to 180 ms warm at 2,000 notes, 186 to 273 ms at 5,000.
- **The personal account doesn't at 5,000 notes** (302 to 791 ms). Profiled warm: the index's own stat walk before it answers (`search_index.sync_index` → `_note_mtimes`, a `rglob` of the whole vault, about half; search pays the same), and resolving the links of 425 first-step notes (the 365 Dailies that name the project each count as one) through `reader._Files.note_for`. The eval's bar is the work account's; the personal one is reported, not fixed: a faster walk belongs to `search_index`, which this ticket doesn't touch.
- `git blame` of State's lines cost about 60 ms at 300 commits, and grows with the note's history. Its answer is kept per note (its time and size) and per state of the repo's index, so a warm request doesn't run it (`project._last_change`).
