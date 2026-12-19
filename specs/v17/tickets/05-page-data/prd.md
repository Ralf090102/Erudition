# 05 page-data

Everything Home, the rail and the thread page need that the server does not give today (D5–D8, D11, T3, T4, T6, T11). No drawing.

## Behaviour

1. **Active threads.** `/api/threads` answers the account's threads that are bound to a T3 thread and are working, waiting, or idle within `idle_hours` (T4, as 01 amended it), fullest first. Each: thread id, title (without leading `$skill` words, whole), project (tile letter, name, link) or none, machine, state and since when, tokens, the compaction point, the share full, the five group totals and the reserve (T3), and for the fullest one the growth points for the ridge with up to four marked moments (a compaction; the three largest steps, each with its largest item's label). Threads of linked machines are included when `linked_machines` is on and the account may see them.
2. **Groups.** Every part and item of a thread's split carries `group`, one of the five (T3). The five totals add up to v16's total exactly. Legend, bar and tree read the same groups (R4); a parent's total is the sum of its children, deferred tools included (F3); server switches sit under Connected servers at the second level.
3. **Thread document** gains `frees` and `turns_left` (T6), each with its mark, and `waiting` with the question's text when 01 §2 allows it (T5).
4. **Rail data** in `/api/home` under one key, `rail`: counts for Memories, Log lines today and Health items to fix; each project's objectives done and total and its thread state line; machines with state and thread count. A work account gets its own projects and machines only.
5. **Waiting on you**, ordered (R7): threads waiting on an answer, then failures, then approvals, then blocked items, then drafts; each kind capped at five with its total (F6).
6. **Settings keys** per T11 in `threadpage.DEFAULTS` and `SETTING_RULES`, validated; the listing honours `idle_hours`, `linked_machines` and `today_lines`; `near_limit` is returned with each thread as `near` (true or false).
7. **Story** (F14): what 01 §5 found is fixed here if it was stale data; if it was by design, the story also lists compactions and context-setting changes.
8. Every new key that can hold a vault path, a note name or another account's thread goes through `AccountView` or `Shown`, and joins `PAGE_FILTERS`.
9. **The shapes are written down** in `specs/v17/evidence/page-data.md` (one JSON example each for a thread row, the thread document's new keys, `rail` and Waiting), because 06, 07, 08, 09 and 04's rail read them.

## Files

**May touch:** `erudition/home.py`, `erudition/threadpage.py`, `erudition/sessions.py`, `erudition/ui.py` (the listed routes only), `tests/test_canary_v6.py`, `tests/page_world.py`, `tests/fixtures/page/`, their test files, `specs/v17/evidence/page-data.md`.
**Must not touch:** `erudition/ui_static/`, `erudition/themes.py`, `erudition/access.py`, `scripts/`.
