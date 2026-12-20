# 05 page-data

Everything Home, the rail and the thread page need that the server does not give today (D5–D8, D11, T3, T4, T6, T11). No drawing.

## Behaviour

1. **Active threads.** A new route, `/api/active`, answers the account's threads by the state table and the row shape in the plan's Shared contracts (T4 as 01 amended it). The title is whole, without leading `$skill` words; the project is `threadpage.project_of`'s; the ridge's marks are each compaction and the three largest steps, each labelled with its largest item. **Cost:** the route reads kept data only: groups from the kept split (null until one exists; opening the thread page is what asks for a split, as today), waiting state from a cache that a background refresh keeps no older than 30 s while a page is open, with `waiting_known: false` when T3 Code didn't answer. `/api/threads` keeps its 0.17 shape. Threads of other machines per 01 §8: listed with the fields that source gives and null for the rest, or left out.
2. **Groups.** Every part and item of a thread's split carries `group`, one of the five (T3). The five totals add up to v16's total exactly. Legend, bar and tree read the same groups (R4); a parent's total is the sum of its children, deferred tools included (F3); server switches sit under Connected servers at the second level.
3. **Thread document** (`/api/thread`) gains `state`, `near`, `frees` and `turns_left` (T6), each estimate with its mark, and `waiting` with the question's text when 01 §2 allows it (T5).
4. **Rail data** in `/api/home` under the key `rail`, in the shape the plan fixes. A work account gets its own projects and machines only.
5. **Waiting on you**, ordered (R7), every source of `home.need_sources` kept: threads waiting on an answer; a source that couldn't be read; doctor's failed checks; the access change (personal account only); blocked projects; quiet machines; drafts. Each item carries its `kind` and, where it has one, its project. Drafts, blocked projects and quiet machines are capped at five each with their totals (F6); the first four kinds are never capped.
6. **Settings keys** per the plan's table in `threadpage.DEFAULTS` and `SETTING_RULES`, validated; `/api/settings` refuses a request naming any unknown key (today it drops them); the listing honours `idle_hours`, `linked_machines` and `today_lines`; `near_limit` is returned with each thread as `near` (true or false).
7. **Story** (F14): what 01 §5 found is fixed here if it was stale data; if it was by design, the story also lists compactions (context-setting changes are already merged in).
8. **New since you last looked** (D17) per the plan's contract: the mark file, `POST /api/seen` (sets the mark to the time of the newest item the caller was shown, sent in the request, never later than now), `rail.counts.new`, `waiting` and `near`, and `new` in `/api/memories`. A work account counts and lists only what it may read; the mark is per account.
9. Every new key that can hold a vault path, a note name or another account's thread goes through `AccountView` or `Shown`, and joins `PAGE_FILTERS`.
10. **The shapes are written down** in `specs/v17/evidence/page-data.md` (one JSON example each for a thread row, the thread document's new keys, `rail` and Waiting), because 06, 07, 08, 09 and 04's rail read them.

## Files

**May touch:** `erudition/home.py`, `erudition/threadpage.py`, `erudition/sessions.py`, `erudition/ui.py` (`/api/active`, `/api/thread`, `/api/home`, `/api/settings`, `/api/memories`, `/api/seen`), `tests/test_canary_v6.py`, `tests/page_world.py`, `tests/fixtures/page/`, their test files, `specs/v17/evidence/page-data.md`.
**Must not touch:** `erudition/ui_static/`, `erudition/themes.py`, `erudition/access.py`, `scripts/`.
