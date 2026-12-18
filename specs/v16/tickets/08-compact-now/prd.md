# 08 compact-now

Conditional on 01 item 4 (D14). If the T3 route didn't compact the real thread without harm, this ticket is closed as "not built", its evidence goes to `backlog.md`, and nothing below is built.

## Behaviour

1. A "Compact now" button under the bar, with an optional instructions box (one line, at most 500 characters). Shown only for a thread in T3 Code that the page's account owns.
2. Clicking sends `/compact <instructions>` into the thread through T3 Code the way 01 proved (queued between turns). Never `claude -p --resume` against the thread.
3. The page says "Compaction asked" and updates when the transcript gets its `compact_boundary`; if none comes within 5 minutes, "No compaction seen" and the button returns.
4. Access as in 07: a new route, `AccountView`, canary sweep, a filter entry.

## Files

**May touch:** `erudition/ui.py`, `erudition/threadpage.py`, `erudition/ui_static/context.js`, `erudition/ui_static/thread.js`, `erudition/ui_static/style.css`, `scripts/ui_check.py`, their tests, `tests/test_canary_v6.py`, `specs/backlog.md`.
**Must not touch:** `erudition/sessions.py`, `erudition/contextsettings.py`.
