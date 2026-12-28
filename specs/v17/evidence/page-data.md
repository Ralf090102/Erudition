# v17 ticket 05: the page's data

What the server gives the page beyond 0.17 (`/api/active`, `/api/thread`, `/api/split`, `/api/home`, `/api/memories`, `/api/seen`, `/api/settings`), for 04's rail, 06, 07, 08, 09 and 10. Every JSON example below is cut from `tests/fixtures/page/*.json` by `tests/test_page_data.py::test_each_example_in_the_shapes_file_comes_from_the_fixtures`, so it can't drift from the code: after a change to the fixtures, `PAGE_FIXTURES=write env -u CLAUDE_CONFIG_DIR uv run pytest tests/test_ui_routes.py tests/test_page_data.py -k "every_route or shapes_file"` writes both. The prose is by hand. `<vault>`, `<time>` and `<version>` stand for what differs between runs.

The measurements (real threads, real compactions) are at the end.

## Where the names differ from the plan

Read these before the examples; each keeps the 0.17 page drawing until its view ticket replaces it.

- **`thread_state`, not `state`, on `/api/thread`.** The document already has `state` (`ok`, `waiting` for "just started", `unreadable`, `unknown`), which 0.17's `thread.js` reads. T4's state (`working`, `waiting`, `idle`; `null` for a thread the viewer can't see or that wrote nothing) is `thread_state`. 07 reads `thread_state`; 13 may rename when it drops the old views. `/api/active` rows use `state`, as the contract says.
- **`fill_group`, not `group`, on parts and items.** A split's parts keep v16's `group` (`setup`, `conversation`, `notes`, `reserved`, `free`), which 0.17's `context.js` reads. The five groups of T3 are `fill_group`: `conversation`, `tools`, `servers`, `memory`, `system`, or `null` for the free space and the program's reserve. The `Messages` part is `conversation` as a whole; its share of Tool results is in `groups` and in each message item's `fill_group`.
- **Extra keys:** a row and the thread document carry `link` (T3 Code's own link to the thread, 01 §2; `null` until T3 Code has answered); `/api/active` answers `{"threads": [...], "problems": [...]}`, a problem being a row's project that couldn't be found (the rows stay, with `project: null`); an item that was sized as a share of its part keeps the program's own number as `listed`; a new item carries `id` (a memory's id, to open it in Memories; `null` for a decision).
- **`linked_machines` is not a setting** (01 §8). Other machines' threads are never in `/api/active`; machines are listed in `rail.machines`.
- **`today_lines`** is kept and checked, and `/api/home` returns it in `settings`; the Today column (06) cuts its list there. The server doesn't cut `activity`, which 0.17's Home still draws whole.

## Active threads: `POST /api/active`

Body `{}`. A row per thread of the viewer's own account bound to a T3 Code thread on this machine, in this order: by `share`, fullest first; a thread whose share isn't known last, newest write first.

- `state`: `waiting` when T3 Code holds a request open (`pendingRequestCount > 0`), `working` when T3 Code's `status` is `preparing`, `queued`, `starting`, `running` or `waiting`, `idle` otherwise. Without T3 Code's word (it didn't answer, or its word is over `t3_stale` = 30 s old), the transcript decides: `working` when its last timestamped record is under 2 minutes old, else `idle`; never `waiting`; `waiting_known` is then `false`.
- Listed: every working and waiting thread, and an idle one while its last write is under `idle_hours` old (`0` lists none idle).
- `since`: the transcript's last timestamped record, the time the idle limit is measured from.
- `title`: whole, its leading `$skill` words taken off. `project`: `threadpage.project_of`'s note, read again through the viewer's view.
- `tokens`, `compacts_at`, `share` as 0.17; `near`: `share * 100 >= near_limit`.
- `groups`: the five groups' tokens, adding up to `tokens` exactly (0.17's bar: the setup's parts and the notes as the kept split gives them, the rest the conversation, shared between Conversation and Tool results as the steps' items are). `null` until a split is kept: opening the thread page asks for one, as today.
- `reserve`: the window less `compacts_at` (the hatched part), `null` until both are known.
- `frees`: `{"tokens", "mark": "≈"}`, T6 as measured: Conversation and Tool results less all the last compaction left of the conversation (Claude Code's `postTokens`: the summary, the messages it kept and its file references), or 8 % of them for a thread that never compacted; `null` without `groups`. When the last compaction's `postTokens` wasn't recorded, what it kept isn't known: `{"tokens": null, "mark": "≈"}`. The plan's "less the summary" missed by 28 % on a real compaction (see the end).
- `turns_left`: `{"turns", "mark": "≈"}`, T6: the room before `compacts_at` over the median growth of the last 10 steps since the latest compaction; `null` before 5 steps, without `compacts_at`, or when the steps didn't grow.
- `compact` (v22): whether the viewer may ask for a compaction: its own account's thread, and T3 Code's command is there. The same as `context.compact` of the thread's document.
- `ridge`: on the first row only. `points` are the growth since the thread began (`[iso, tokens]`); `marks` are each compaction (`kind: "compaction"`, `tokens` the size it compacted at, label "Compacted") and the 3 largest steps since the latest compaction (`kind: "step"`, labelled with the step's largest item as the viewer may see it: a vault path, "a vault note", or the item's name).

The route reads kept data only: the transcript (read on from where the last read ended), the kept split, the kept limits, and T3 Code's word as the background refresh kept it. It never asks the program for a split and never runs `t3`. A bound thread whose transcript wasn't written within `idle_hours` is left unread unless T3 Code's kept word says it works or waits (bindings are kept 60 days, so this keeps a poll from rereading old transcripts). The refresh (`ui.T3Watch`) runs beside the server while a page asks for anything: every 15 s, and at once when the kept word is older than that; it asks `t3 thread show <id> --json --messages 0` (about 0.23 s each, 01 §1) for each bound thread on this machine written in the last 26 hours, and for each whose last word was that it works or waits (a thread waiting on a question writes nothing). Four asks run at once, the threads of accounts whose pages asked lately first; a refresh waits at most 15 s, an answer that comes later is kept when it comes, and a thread still being asked about isn't asked again.

<!-- example: a thread row -->
```json
{
 "thread": "thread-garden",
 "title": "Plan the beds",
 "project": null,
 "machine": "my-laptop",
 "state": "idle",
 "since": "2026-03-10T07:39:00.000Z",
 "waiting_known": true,
 "tokens": 56500,
 "compactions": 1,
 "compacts_at": 167000,
 "share": 0.3383,
 "near": false,
 "groups": {
  "conversation": 1919,
  "tools": 42467,
  "servers": 3300,
  "memory": 6114,
  "system": 2700
 },
 "reserve": 33000,
 "frees": {
  "tokens": 32386,
  "mark": "≈"
 },
 "turns_left": {
  "turns": 221,
  "mark": "≈"
 },
 "ridge": {
  "points": [
   [
    "2026-03-10T07:01:00.000Z",
    20000
   ],
   [
    "2026-03-10T07:03:00.000Z",
    30000
   ],
   [
    "2026-03-10T07:05:00.000Z",
    167000
   ],
   [
    "2026-03-10T07:05:00.000Z",
    12000
   ],
   [
    "2026-03-10T07:06:00.000Z",
    50000
   ],
   [
    "2026-03-10T07:08:00.000Z",
    51900
   ],
   [
    "2026-03-10T07:11:00.000Z",
    52000
   ],
   [
    "2026-03-10T07:14:00.000Z",
    52500
   ],
   [
    "2026-03-10T07:17:00.000Z",
    53000
   ],
   [
    "2026-03-10T07:20:00.000Z",
    53500
   ],
   [
    "2026-03-10T07:23:00.000Z",
    54000
   ],
   [
    "2026-03-10T07:26:00.000Z",
    54500
   ],
   [
    "2026-03-10T07:29:00.000Z",
    55000
   ],
   [
    "2026-03-10T07:32:00.000Z",
    55500
   ],
   [
    "2026-03-10T07:35:00.000Z",
    56000
   ],
   [
    "2026-03-10T07:38:00.000Z",
    56500
   ]
  ],
  "marks": [
   {
    "at": "2026-03-10T07:05:00.000Z",
    "tokens": 167000,
    "label": "Compacted",
    "kind": "compaction"
   },
   {
    "at": "2026-03-10T07:06:00.000Z",
    "tokens": 50000,
    "label": "Not in the transcript",
    "kind": "step"
   },
   {
    "at": "2026-03-10T07:08:00.000Z",
    "tokens": 51900,
    "label": "append_log_line",
    "kind": "step"
   },
   {
    "at": "2026-03-10T07:14:00.000Z",
    "tokens": 52500,
    "label": "Beds.md",
    "kind": "step"
   }
  ]
 },
 "link": "https://app.t3.codes/threads/env-page/thread-garden",
 "compact": true
}
```

## The thread document: `POST /api/thread`

New keys beside 0.17's: `thread_state`, `waiting_known`, `link`, `near`, `frees`, `turns_left` as in a row; `context.groups` as a row's `groups`; and `waiting`: `null` unless `thread_state` is `waiting`, then `{"question": text or null}`. The text is given only when T3 Code's open question's request id names the `AskUserQuestion` call that the transcript holds without an answer (01 §2); an approval, another id, or an answered call give `null`, and the card reads "<title> is waiting on your answer".

New in 0.19 (v19/04): `story.commands`, the newest 200 shell commands, newest first, each `{"kind": "command", "at", "said"}` and `"failed"` once its result is known, and `story.commands_more`, how many older ones there are. `said` is the first line for the personal account and known words only for any other (`erudition/commands.py`). `story.events` holds none of them.

<!-- example: the thread document's new keys -->
```json
{
 "thread_state": "idle",
 "waiting_known": true,
 "link": "https://app.t3.codes/threads/env-page/thread-garden",
 "waiting": null,
 "near": false,
 "frees": {
  "tokens": 32386,
  "mark": "≈"
 },
 "turns_left": {
  "turns": 221,
  "mark": "≈"
 },
 "context": {
  "groups": {
   "conversation": 1919,
   "tools": 42467,
   "servers": 3300,
   "memory": 6114,
   "system": 2700
  }
 }
}
```

## What fills it: `POST /api/split` and `context.split`

Every part has `fill_group`; every item under it has its part's. A parent's `tokens` is the sum of its children's: when the program lists items past their part (a deferred server's whole schema, v16 A1), each item is sized as its share of the part, largest remainders rounding up, and keeps the listed number as `listed`. A server's tools are fitted to the server the same way. Message items (`context.messages.items`) carry `fill_group` `conversation` (prompts, replies, the compaction summary) or `tools` (everything else); note items (`context.notes.items`) carry `memory`. A server tool's result, message or note item, also carries `tool`, the tool's whole name (`mcp__<server>__<tool>`, its `key` in the split), so the page counts each server's calls exactly (the coordinator's follow-up, 2026-12-20). Server switches stay where 0.17 has them: a server is an item of `MCP tools`, the second level under Connected servers.

<!-- example: a part of the split -->
```json
{
 "name": "MCP tools",
 "group": "setup",
 "tokens": 3300,
 "items": [
  {
   "name": "my-notes",
   "tokens": 1610,
   "source": "reported",
   "key": "my-notes",
   "items": [
    {
     "name": "read_note",
     "tokens": 906,
     "source": "reported",
     "key": "mcp__my-notes__read_note",
     "fill_group": "servers",
     "listed": 900
    },
    {
     "name": "write_note",
     "tokens": 704,
     "source": "reported",
     "key": "mcp__my-notes__write_note",
     "fill_group": "servers",
     "listed": 700
    }
   ],
   "more": 0,
   "fill_group": "servers",
   "listed": 1600
  },
  {
   "name": "weather",
   "tokens": 483,
   "source": "reported",
   "key": "weather",
   "items": [
    {
     "name": "forecast",
     "tokens": 483,
     "source": "reported",
     "key": "mcp__weather__forecast",
     "fill_group": "servers",
     "listed": 480
    }
   ],
   "more": 0,
   "fill_group": "servers",
   "listed": 480
  },
  {
   "name": "my__tracker",
   "tokens": 1207,
   "source": "reported",
   "key": "my__tracker",
   "items": [
    {
     "name": "list_tasks",
     "tokens": 1207,
     "source": "reported",
     "key": "mcp__my__tracker__list_tasks",
     "fill_group": "servers",
     "listed": 1200
    }
   ],
   "more": 0,
   "fill_group": "servers",
   "switchable": false,
   "listed": 1200
  }
 ],
 "fill_group": "servers",
 "more": 0
}
```

## The rail: `GET /api/home` → `rail`

A panel (`state`, `message`, `fix`, then its keys), so a failure is the rail's own.

- `counts`: `memories` (the viewer's memories), `log_today` (today's Log lines the viewer may read, folded commit lines included; `null` when the vault has no note interface), `health_to_fix` (failed and warned checks over the listed machines), `new` (what is new since the mark), `waiting` (Waiting on you's whole total), `near` (listed threads at or past `near_limit`).
- `projects`: the viewer's readable projects by name, each `letter`, `name`, `path`, `threads` ("1 thread working", "2 threads waiting": the most urgent state among its listed threads; `null` for none), `done` and `total` objectives.
- `machines`: the machines `health` gives the viewer (a work account: this one and those that reported on it), each `name`, `this_machine`, `state`, `threads` (this machine's listed threads; `null` for another, 01 §8), `last_seen` (its newest doctor result, `null` for never).
- `account`: `vault` (the vault folder's name), `name` (the viewer), `reads` (how many zones it reads; `null` for the personal account, which reads everything).
- `problems`: what couldn't be found for the listed threads, as `/api/active` gives it (`{"part": "project", "message"}`, a fixed sentence for an account).

`GET /api/home?poll=1` is the rail's poll: the same document, but it records no visit (`ui-seen*.json` is left as it was), so the Log's new lines move only when the page is loaded.

<!-- example: rail -->
```json
{
 "state": "ok",
 "message": null,
 "fix": null,
 "counts": {
  "memories": 3,
  "log_today": 4,
  "health_to_fix": 9,
  "new": 1,
  "waiting": 11,
  "near": 0
 },
 "projects": [
  {
   "letter": "B",
   "name": "Bakery",
   "path": "01-Projects/Bakery/Bakery.md",
   "threads": "1 thread idle",
   "done": 1,
   "total": 4
  },
  {
   "letter": "G",
   "name": "Garden",
   "path": "01-Projects/Garden/Garden.md",
   "threads": null,
   "done": 0,
   "total": 4
  }
 ],
 "machines": [
  {
   "name": "my-laptop",
   "this_machine": true,
   "state": "failed",
   "threads": 2,
   "last_seen": "2026-03-10T06:00:00Z"
  },
  {
   "name": "attic",
   "this_machine": false,
   "state": "never",
   "threads": null,
   "last_seen": null,
   "has_page": false,
   "paired": false
  },
  {
   "name": "desk-pc",
   "this_machine": false,
   "state": "failed",
   "threads": null,
   "last_seen": "2026-03-09T20:00:00Z",
   "has_page": false,
   "paired": false
  },
  {
   "name": "old-pc",
   "this_machine": false,
   "state": "silent",
   "threads": null,
   "last_seen": "2026-03-01T07:00:00Z",
   "has_page": false,
   "paired": false
  }
 ],
 "opens_pages": true,
 "account": {
  "vault": "my-vault",
  "name": "personal",
  "reads": null
 },
 "capture": true,
 "problems": []
}
```

## Waiting on you: `GET /api/home` → `waiting`

A panel. `items` in this order (R7): `question` (a listed thread waiting on an answer: `title`, `question` as in the thread document, `thread`, `link`, `project`), `error` (a source that couldn't be read), `check` (doctor's failed checks), `access` (the access change; personal account only), `update` (v21/10: a version that is ready or that wasn't installed, with `state` and `button` as in `/api/home`'s own `update`), `blocked`, `machine` (quiet machines), `draft`. `blocked`, `machine` and `draft` show their first 5; the others are never cut. `totals` counts every kind whole, `total` all of them. Every item keeps 0.17's `needs_you` fields; `blocked` and `draft` carry `project`. 0.17's `needs_you` stays as it was until 06 lands.

<!-- example: waiting on you -->
```json
{
 "state": "ok",
 "message": null,
 "fix": null,
 "items": [
  {
   "kind": "check",
   "title": "Settings failed on this machine",
   "detail": "Run `erudition doctor --scope acme` from the personal account.",
   "note": null,
   "command": null,
   "fix": null,
   "host": "my-laptop",
   "account": "acme",
   "checked_at": "2026-03-10T05:00:00Z"
  },
  {
   "kind": "check",
   "title": "Skills failed on desk-pc",
   "detail": "Run `erudition doctor --scope acme` from the personal account.",
   "note": null,
   "command": null,
   "fix": null,
   "host": "desk-pc",
   "account": "acme",
   "checked_at": "2026-03-09T20:00:00Z"
  },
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
   "note": null,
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
  "check": 2,
  "access": 0,
  "update": 0,
  "blocked": 1,
  "machine": 0,
  "draft": 1
 },
 "total": 4
}
```

## About: `GET /api/home` → `about`

The running version, and the vault's pinned version when it differs (`null` when it doesn't, or there is no pin). No network (01 §9).

<!-- example: about -->
```json
{
 "version": "<version>",
 "vault_pin": "0.13.0"
}
```

## New since you last looked (D17)

The mark is `.erudition/ui-marked.json` (personal) or `ui-marked-<account>.json`, `{"marked_at": iso}`, written in one rename by `POST /api/seen` only. The mark never moves back: a request for an earlier moment keeps the later mark. With no mark, the last 7 days count. New: the viewer's memories whose frontmatter `created` (else the file's time; a `created` with a day alone is the file's time when it was saved that day, else that day's end in the server's own zone) is after the mark; dated lines (`- 2026-03-09: …`) in the `## Decisions` of the viewer's readable project notes, and in their spill notes (notes beside the project note whose name holds "Decisions"), dated on or after the mark's day. `/api/memories` gains `new`, a panel (`state`, `message`, `fix`; on an error no items and a total of 0, while the memories still list): the newest 50, the total, and `marked_at`, the mark they are new since (`null` with no mark: the last 7 days); `rail.counts.new` is that total.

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
   "id": null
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

`POST /api/seen` with `at`, the time (with its zone) of the newest item the page showed: the mark becomes `at`, or now when `at` is later. Refused (400) without a zoned time.

<!-- example: seen -->
```json
{
 "request": {
  "at": "2026-03-10T09:00:00+01:00"
 },
 "answer": {
  "marked_at": "2026-03-10T09:00:00+01:00"
 }
}
```

## Settings: `POST /api/settings`

New keys, each refused with its rule's text when wrong (`"idle_hours is a whole number from 0 to 24."`): `idle_hours` 0–24 (2), `today_lines` 5–50 (12), `near_limit` 50–95 (80), `motion` `system`/`on`/`reduced` (`system`), `breakdown_open` `largest`/`all`/`none` (`largest`). A request naming any key that isn't a setting is refused whole: `"There's no setting <key>."`. Settings kept before these keys existed load with the defaults.

## Measured on this machine

All numbers come from the page's own code (`sessions`, `threadpage.groups`, `threadpage.frees_about`) run over this machine's work-account transcripts, with a scratch cache, never a vault. Splits were asked the way the page asks them (`claude -p --resume <session> --fork-session` with `/context`).

### The five groups add up to the split's total

| Session | Tokens | Share of its limit | Compactions | Conversation | Tool results | Servers | Memory | System | Sum = tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `175fc286` | 355,940 | 36.8 % | 0 | 95,997 | 229,794 | 649 | 11,400 | 18,100 | yes |
| `889383cc` | 360,411 | **98.5 %** | 2 | 93,610 | 207,031 | 2,800 | 38,858 | 18,112 | yes |
| `d7c2fbce` | 324,560 | **88.7 %** | 0 | 70,869 | 218,930 | 649 | 16,000 | 18,112 | yes |
| `9550bf36` | 246,501 | 67.4 % | 0 | | | | | | yes |
| `6a8754ff` | 221,303 | 60.5 % | 2 | | | | | | yes |
| `a4fd7db4` | 165,523 | 45.2 % | 1 | | | | | | yes |

Six threads, two over 80 %; the sum check ran on each, the per-group numbers were kept for three.

### `frees` against real compactions

Two throwaway T3 Code threads made for this in this project, filled only with read-only file reads (Claude Sonnet 5.5, work account), compacted by hand with `/compact`, then sent one word so the next answer's usage shows the window after:

- **A**, never compacted before: `mcp:bde2dc2f-2178-47e0-a4be-a6f3b741baaf`, transcript `91673f27`.
- **B**, compacted once before (142,323 → 12,419), refilled, then compacted again: `mcp:56d912ca-2243-4bbd-a1b3-5b9ce8724fb2`, transcript `d7488b86`.

"Freed" is the window's drop: the last answer's context before the compaction less the first answer's after it. That is what the bar shows falling, so it is what "frees about N" promises. Claude Code's own `cumulativeDroppedTokens` (`preTokens − postTokens`) counts messages only and leaves out what it sends again after a compaction (the skill and tool listings, about 7k here), so it overstates the room by 30–40k.

| | Before | After (first answer) | Freed | Conversation + Tool results | Left by the last compaction | `frees` (T6 as built) | Off by | `frees` (T6 as planned, less the summary) | Off by |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 142,302 | 49,883 | 92,419 | 112,053 | none: 8 % = 8,964 | 103,089 | **+11.5 %** | 103,089 | +11.5 % |
| B | 118,045 | 50,518 | 67,527 | 87,796 | 12,419 (`postTokens`) | 75,377 | **+11.6 %** | 86,229 (summary 1,567) | +27.7 % |

B is why T6 changed: a compaction keeps more than its summary (the last few messages and pointers to the files read), and Claude Code records that size as `postTokens`, which the reader already keeps as `step_start`. Both estimates run high by about 11 % for the same reason: after a compaction the window holds about 7.4k more than the setup groups (Servers + Memory + System, 30,249 on both) plus `postTokens` (A: 49,883 against 30,249 + 12,376; B: 50,518 against 30,249 + 12,850). Those are the listings Claude Code sends again, and `frees` doesn't count them back. B's "before" is the page's reading of its transcript cut just before the second compaction (`sessions.PROVIDERS["claude"].open(cut).read()`: tokens 118,045, one compaction, `step_start` 12,419); its groups were read live just before `/compact`.
