# 07 changing

Turn setup items off and on from the thread page (D10–D13), through 06.

## Behaviour

1. **Routes.** `GET /api/context-settings?thread=…` gives 06's `state` for the thread's account; `POST /api/context-setting` `{thread, item, kind, state}`; `POST /api/context-setting/undo` `{change}`. The thread is resolved the way `/api/thread` does (`lookup`), so an account reaches only its own threads; the account changed is the thread's, and must equal the page's account (the personal page shows no controls on a work thread).
2. **Page.** In the open list: a toggle on each MCP server row (on / when used / off, or on / off if 06 has no "when used") and each skill row (on / name only / off); "Turn off" on each "Loaded, never used" row. Protected items show no control and the line "Erudition needs this". One click changes it; a toast says "Off for this account from its next thread" (or "now", if 01 found it live) with Undo. A "Changed here" list under the setup group names each change with "Turn back on".
3. **Story.** Each change and undo is a story event `{"kind": "setting", "item", "state"}` read from 06's records for that thread; no Daily Log line.
4. **Errors.** Refused or failed: the toggle goes back, the toast says why in one line ("Changed elsewhere, try again", "Erudition needs this", "settings.local.json isn't valid JSON").
5. **Access.** Every route asks `AccountView`; the canary sweep calls each with another account's and a forged thread and gets the same answer as for no thread; a work page can't change a personal repo (test). A new `PAGE_FILTERS` entry per route.

## Files

**May touch:** `erudition/ui.py`, `erudition/threadpage.py`, `erudition/sessions.py` (story event only), `erudition/ui_static/context.js`, `erudition/ui_static/thread.js`, `erudition/ui_static/style.css`, `scripts/ui_check.py`, tests for these, `tests/test_canary_v6.py`, `tests/fixtures/page/`.
**Must not touch:** `erudition/contextsettings.py` beyond a bug fix logged as an Amendment.
