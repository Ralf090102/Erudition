# 10 quiet-tabs: eval

## Checks

In a real browser with a clock that the check moves (`page.clock`), counting the requests:

1. **Claude-runs.** Untouched, the page asks `/api/changes` about once a second for the first 5 minutes, then 4 times a minute, two tabs within half a second of each other. Moving, pressing, scrolling and a key each bring it back; the focus makes it ask once (2026-12-30); an event that a script made doesn't.
2. **Claude-runs.** A note changes while the tab is quiet: the page shows it within 16 s untouched, and within 2 s of a touch.
3. **Claude-runs.** Each case of rule 4: after 6 minutes the tab still asks once a second, and it gets quiet 5 minutes after the action ended.
4. **Claude-runs. The one that matters most:** a quiet page of the personal account beside a thread; a session of the work account starts in that thread. Within 2 s the page shows nothing of the owner's, and no later answer brings anything back. The same for a login that was ended, an account that left the lock and a pairing that was removed, for a tab with and without a thread, and in every view. With rule 5 taken out the check fails.
5. **Claude-runs.** `/api/ping` walks no vault and builds no document: counted.
6. **Claude-runs.** Quiet for 30 minutes: the server still counts the tab as open, and it hasn't ended; a server that was stopped and started again is found as it is today.
7. **Claude-runs.** A caret in a field, a selected text and an open list are still there after a touch ends the quiet and news comes in.
8. **Claude-runs.** `scripts/tabs_replay.py` with 18 tabs, side by side, three times each: with 17 of them quiet at most 40% of what 18 used ones take, with all 18 quiet at most 25% (a first try gave 35 and 22).
9. **Claude-runs.** All of `scripts/ui_check.py`, light and dark.

## Edge cases

A machine that slept; a tab the browser itself slows down; a page loaded in the background and never touched; two tabs of one thread; a tab without a thread; midnight while quiet; another version installed while quiet; a clock that is set back or ahead.

## Done when

1 to 9.
