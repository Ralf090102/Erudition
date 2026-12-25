# 08 first-fixes

The everyday faults that are known already: the four the user named, then what 05 marked "fix". The coordinator cuts them into parts of disjoint files, one builder each.

## Behaviour

1. **A start on Windows right after the page's server was killed** takes 6 s where 0.5 s is usual. The cause is found by measuring (the backlog's guess: it waits for the dead server's address) and cured there: under 1.5 s on the PC, and never a second server at the same time as a first that still lives.
2. **The sidebar's version** says the whole version ("0.25.0"), as Health and Settings do, and fits at every width.
3. **An objective is sent to the project's page once,** not as its line and as its text: a tick still names the exact line it is for, and a tick on a line that changed meanwhile is refused as today. The largest built project of `tests/test_page_speed.py` keeps its 45 KB with ten more threads.
4. **"This machine" in `project.js`** names the host on a page seen from elsewhere (left by 06).
5. **"The page wasn't ready in 5 s":** from 2027-01-01 the hooks' records of the days on 0.24.1 are counted again. Fewer than one a day: closed, with the numbers. Else the cause is looked for, and cured here if it is one of D16's kinds.
6. **05's "fix" entries,** in the list's order, until the cut (plan). Each is one small change with a test that failed first; an entry that turns out to be no fault, or rarer than thought, goes back to the list with what was found. What changes what an account may see or do waits for the user.

## Non-goals

What 05 marks "keep"; anything a walk finds (09).

## Files

**May touch:** by part, named by the coordinator in `parts.md` beside this file before a builder starts, disjoint within the wave. For 1: `erudition/ui.py`, `tests/test_ui_server.py`. For 2: `erudition/ui_static/rail.js`, `style.css`, `scripts/ui_checks/shell.py`. For 3 and 4: `erudition/project.py`, `erudition/objectives.py`, `erudition/ui_static/project.js`, their tests.
**Must not touch:** `erudition/door.py`, `erudition/access.py`, `erudition/access_plan.py` and `erudition/guard.py`, unless an entry names them and the coordinator lists it.

## Depends on

05, 06, 07.
