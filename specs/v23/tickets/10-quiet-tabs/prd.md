# 10 quiet-tabs

A page that nobody has touched for five minutes asks four times a minute instead of sixty, at the same moment as all other such pages, and is up to date again as soon as it is touched (D12).

## Why

T3 Code opens a page beside each thread, and about 18 of them ask once a second, day and night. The page asks only while it is visible, but T3 Code says of a tab that isn't on the screen that it is: `visibilityState` was `visible`, it had the focus and it drew.

What a question costs the server is a walk through the vault and the documents that changed since. Questions of one moment share both, so quiet pages that ask together cost little more than one ([replay](../../evidence/speed.md)).

## Before it is built

A tab in T3 Code that isn't on the screen is watched for 10 minutes, and what it gets of rule 1's events is written down. If T3 Code sends such a tab events that count as touched, the ticket stops and rule 1 is settled anew.

## Behaviour

1. **Touched** means: the pointer moves or presses, the wheel or a finger scrolls, a key is pressed, a tab that was hidden is shown. The window's focus makes a quiet page ask once and no more (changed on 2026-12-30: T3 Code lends it to hidden tabs, plan's Amendments). Only what a person did counts (`isTrusted`); what the page does itself doesn't. A page that was just loaded counts as touched.
2. Five minutes after the last touch the tab is **quiet**: it asks every 15 s whether anything changed, at the quarters of the clock's minute, so that all quiet tabs of a machine ask together.
3. A touch ends that: the tab asks at once and goes on every second. What changed meanwhile is there within about two seconds, and nothing moves under the pointer or the caret that wouldn't today.
4. **A tab doesn't get quiet** while something a person began on it isn't finished: a sync, doctor's run, an install, a compaction that was asked for, a line that is being sent, an open edit.
5. **Whether the login still stands is asked as often as today, by every tab.** The same question tells a tab that its thread went to another account's session, whose agent sees that tab; that its account lost its access; that another machine's pairing was ended. A quiet tab therefore asks once a second without naming a document (`/api/ping`), and shows nothing more of its old owner as soon as the answer is no. On the server that costs no look at the vault.
6. Everything else stays: the farewell of a tab that closes, the way back to a server that was gone, the day that ends at midnight, the ages that count on by themselves. The server takes no quiet tab for a closed one (`page_silent` is 150 s) and doesn't end for want of use while one is open.
7. A page of the other machine (v22's door) gets quiet in the same way.
8. `live.js` stays the one place that asks whether anything changed.
9. `erudition ui --stats` counts the pings beside the questions, so that 15 can tell how many tabs are quiet.

## Non-goals

A sign that the page is quiet; a setting; closing tabs; finding out by other means whether T3 Code shows the tab; other times for other views.

## Files

**May touch:** `erudition/ui_static/live.js`, `erudition/ui_static/server.js`, `erudition/ui_static/app.js`, `erudition/ui_static/state.js`, the views that know of an unfinished action (`erudition/ui_static/home.js`, `erudition/ui_static/settings.js`, `erudition/ui_static/sync.js`, `erudition/ui_static/compact.js`, `erudition/ui_static/capture.js`, `erudition/ui_static/drafts.js`), `scripts/ui_check.py`, `scripts/ui_checks/`, `tests/test_ui_static.py`, `tests/test_ui_live.py`, `tests/test_ui_server.py`.
`erudition/ui.py` for rule 9 alone.
**Must not touch:** `erudition/changes.py`, `erudition/vaultscan.py`.

## Depends on

08.
