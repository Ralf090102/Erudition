# 07 groups

The threads that are grouped in T3 Code show as one row for each group, on Home and on a project's page (D1 to D5).

## Where the facts come from

- `t3 thread show <id> --json`, which the page asks for the threads it lists already (a quiet one once an hour), holds `group` {id, name} (no key when ungrouped), `projectId`, `settled`, `snoozed`, `archived`. So a new group of a busy thread is known at once.
- The group's other open threads come from `t3 thread list --json --project <a folder in the project>`, 0.6 s for a project of 55 threads. It lists neither subagents nor archived threads. `--project` takes the project's id, which `thread show` gives, or a folder in it; a worktree's folder names its project, but is often gone once its work is merged. So: by the id where it is known, else by a folder that is still there.

## Behaviour

1. **A group shows** when at least one of its threads is on Home by today's rule (working, waiting, or written within the setting's hours). Its row stands among the cards where its fullest thread would stand.
2. **The row:** the group's name; "4 threads", and "2 working" or "1 waiting on you" where there are any; the state of its most urgent thread (waiting, then working, then idle since the latest); its fullest thread with title, percent and bar as a card has them. The projects' letters, one each, when there is more than one.
3. **Opened** it lists its threads on Home, as cards, fullest first; then a button "3 more open", which lists the others that count (rule 4) in one line each: title, project, "Idle since", and a link to the thread's page. The number of rule 2 is both together.
4. **What counts:** a thread that is bound on this machine (`.erudition/threads/`), that the viewer's account may see, and that is on Home, or is neither settled, snoozed nor archived in T3 Code. A thread that is in T3 Code only, or whose transcript is gone, isn't counted: Erudition has no page for it.
5. **The big panel** stays the fullest thread, also one of a group. In its group's opened row it stands as one line, "Shown above", not as a second card. "Waiting on you" is as today, one line for each waiting thread; an open group that has the thread says "Waiting on you" there too.
6. **Folded or open** is remembered for the account on this machine, over reloads and restarts (`ui-settings.json`, a list of the open groups' ids, at most 50, the oldest out first). What "3 more open" shows is folded again at the next visit.
7. **A lone one:** a group of which one thread is on Home and no other is open is that thread's card with the group's name in its line above the title.
   - Until the list has answered for the first time, such a group is a lone card too, so that rows don't flip at each start.
8. **A project's page** shows the same rows for its own threads and counts only them; when the group has open threads elsewhere that the viewer may see, the opened row ends with "2 more in other projects".
9. **Names:** a group is known by its id; when its threads carry different names, the one of the thread written last is shown. Two groups of one name stay two. A name is shown as text, cut with "…" in the row and whole in its tooltip and for a screen reader.
10. **Current:** a thread that works or waits and joins, leaves or renames a group in T3 Code shows so within 20 s in an open tab (`thread show` says it), a quiet one within 70 s, and so do the "more open" of a group that is shown. A quiet thread of a project that has nothing on Home and nothing in a group shown there may take ten minutes. The list is asked only while a page is open that asks for more than `/api/ping`, in the background, one project at a time, for the projects of the threads bound here that were written in the last 14 days: every 60 s for those with a thread on Home or in a group that is shown there, every 10 minutes for the rest. No answer to the page waits for it. Of `show` and the list the newer word on a thread counts.
11. **When T3 Code is silent,** slow, or too old to say `group`: the groups known last stand for ten minutes, then the threads are single cards as today. The page says nothing about it, as today. "3 more open" isn't shown while it isn't known.
12. **An account** learns of a group only by a thread it may see: neither its name, its number nor its projects show a hidden thread in it.
13. Focus and open text stay with their thread when rows change place, fold, or when a group forms round it; the panel's rules (`onPanel`) don't change.

## States

No group (Home as today, byte for byte in what is drawn); only groups; a group of 1, 2 and 30; every thread of a group waiting; a name of 200 signs, of emoji only, or empty ("Unnamed group"); a group whose last thread leaves while it is open; 400 px; keyboard alone: the row is a button with `aria-expanded`, its cards follow it.

## Non-goals

Making, naming or leaving a group from Erudition; settle, snooze and archive; groups of the other machine; T3 Code's icon and colour of a group (its command line doesn't tell them); the sidebar.

## Files

**May touch:** `erudition/threadgroups.py` (new: which group, what counts, the row), `erudition/threadpage.py`, `erudition/ui.py`, `erudition/project.py`, `erudition/ui_static/home.js`, `erudition/ui_static/groups.js` (new), `erudition/ui_static/project.js`, `erudition/ui_static/ridge.js`, `erudition/ui_static/home.css`, `erudition/ui_static/project.css`, `erudition/ui_static/style.css`, `tests/test_threadgroups.py` (new), `tests/test_threadpage.py`, `tests/test_page_data.py`, `tests/test_project.py`, `tests/test_changes.py`, `tests/test_canary_v6.py`, `tests/page_world.py`, `tests/test_context_routes.py` and other tests' stand-ins for `t3` (their answer to `thread list` only), `scripts/ui_checks/home.py`, `scripts/ui_checks/project.py`, `scripts/page_speed.py`, `scripts/walks/maps/groups.json` (new), and for its own controls, routes, events and claims `scripts/walks/maps/`, `scripts/walks/oracle.py`, `scripts/walks/server.py`, `scripts/walks/around.py`, `scripts/walks/world.py`, `scripts/walks/paths/`, `specs/v22/map.md` (rendered), `specs/v22/evidence/groups.md` (new).
**Must not touch:** `erudition/home.py`, `erudition/door.py`, `erudition/ui_static/rail.js`, `erudition/ui_static/settings.js`, `erudition/ui_static/server.js`, what `scripts/walks/` has but for the files above.

## Depends on

01 (it changes `ui.py`), 03 (the map).
