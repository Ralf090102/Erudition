# 25 live-page

Every open tab learns of a change within 2 seconds, and nothing is loaded when nothing changed (D5, D6).

## Behaviour

1. **The question.** New `live.js`: once a second, while the tab is visible and logged in, it asks 02's `/api/changes` for the tags of what the view shows plus `home`, one question at a time, and calls the loader of each topic whose tag differs from its document's. The tag `""` loads nothing.
   - The timers that did this go: `thread.js`'s 5 s, `rail.js`'s 30 s, `home.js`'s follow-ups for `active`. `sync.js`, `settings.js` and doctor's follow-up keep theirs.
   - A hidden tab pings as today and asks at once when it is shown.
   - After three failed questions 01's bar takes over.
2. **How it is drawn.** With `drawSoon`: nothing moves while a person types, has text selected or holds a button. A document that keeps changing is asked for at most once every 1.5 s (2 s until 0.24.1, see the plan's amendments).
3. Loads that follow a tag use `/api/home?poll=1`: they are no visit. A visit is a page opened or gone back to, as today.
4. **What the old timers also did:**
   - the context settings of the open thread follow the topic `settings:<id>`, so a change made in a terminal shows;
   - the split and "How it got here" are asked for after a new document of the thread, with their own limits as today;
   - doctor's result that is over a day old is asked for anew when the personal account's page asks a question, looked at once a minute at most.
5. **Waiting threads.** T3 Code is asked about a thread at once, beside its 15 s round, when the thread's transcript shows a question opened or answered or a turn ended since T3's last word; at most once in 2 s a thread.
6. The Log, Memories, Health, Settings, search and the roadmap are read when they are opened, as today.
7. (Added 2026-12-24, from the second review.) What a redraw keeps:
   - The control with the focus stays only in the same view of the same thread or note. A control that acts on a set (the unused servers, the access files that wait, the drafts that are ticked) is another one when the set is another: its key names the set.
   - An answer counts although a newer question is on its way. A question that nobody answered says nothing once an earlier one was answered, and takes nothing from an earlier one that is answered after it. An answer that is dropped changes nothing else either: what failed is asked for again. Once the server said that a document is gone, no question asked before that brings it back. `live.js` keeps this order once for each document, for every load of it, Home's and the rail's together. A load that took more than its limit's first 5 s gets twice its time from then on.
   - Every active thread's compactions are looked at, so "Compact" on Home notices one in any thread: a row of `/api/active` says how many it had.
   - A "Reword" that was only opened isn't lost text.

## States

A view whose document is loading; two views in quick succession (the first's answer is dropped, as today); a thread that ends; a project note deleted while it is open; the server gone (01).

## Non-goals

Live hidden tabs; sound; pop-ups.

## Files

**May touch:** `erudition/ui_static/live.js` (new), `app.js`, `rail.js`, `home.js`, `thread.js`, `project.js`, `server.js`, `erudition/ui.py` (rules 4 and 5), `tests/test_ui_*.py`, `scripts/ui_check.py`, `scripts/ui_checks/shell.py`, `home.py`, `thread.py`, `project.py`.
**Must not touch:** `erudition/changes.py`, `vaultscan.py`, `home.py`, `threadpage.py` (but for the count of rule 7), `sessions.py`, `ui_static/story.js`, `settings.js`.

## Depends on

02.
