# 10 jobs-page

The jobs start by themselves once a day, and their results are on the page, where the owner picks what goes.

## Behaviour: each day

1. **The first session of the day, of any account, or the first open page** starts `erudition jobs look --due` behind it, as the pull behind a start is (`launch.py`). One hidden program, whatever the number of sessions. When nothing is due, nothing is started.
2. **A work session is told nothing,** not that it ran and not that it failed. Neither is a personal one: the results are on the page.

## Behaviour: the page, the personal account's alone

3. **Home, under "Needs you":** one line when something can be cleaned: "17 worktrees and 212 branches nobody needs, about 3.1 GB", which leads to the list. A job that failed three days in a row is a line too. Nothing to clean: no line.
4. **Settings, a tab "Jobs":** for each job its name, a switch, when it last looked and what it found or why it failed, and "Look now". While it looks: "Looking…".
5. **The cleaner's list** in the same tab, by repo: what is offered, each with a box, its size and when it was last used; "Remove 5 worktrees" says how many are picked, and asks once more: how many, that they can be brought back for 30 days, and that the single commits of a squashed pull request are gone after that. What is kept is one line for each repo, "14 are kept", that opens to the reasons.
6. **While it removes** each row says what becomes of it: removed, skipped with its reason, or failed with its reason. The page may be closed meanwhile.
7. **"Removed in the last 30 days"** opens to a list with "Bring back" for each.
8. **The repos it looks at** stand below, with the added ones removable and a field for one more.
9. **The look of today's page,** with the parts it has: rows, switches, buttons, folds. No new design.

## Non-goals

Results on another machine's page beyond what Home says of machines today; a schedule to choose; notifications; the same for a work account's page, which has neither tab nor line, and whose server refuses the routes.

## Edge cases

No look yet; a job that is off (its last list stays, with "off"); 200 items and more; a very long branch name or path; narrow windows; the list changed since it was drawn (the row says so, and the list is drawn anew); two pages open; the server replaced by a newer version during a removal; a removal of 40 worktrees that takes minutes; the page reached from another machine (it may look and not remove: those are this machine's folders); no git on the machine.

## Files

**May touch:** `erudition/hook_start.py`, `erudition/launch.py`, `erudition/ui.py`, `erudition/home.py`, `erudition/jobs/`, `erudition/ui_static/`, `scripts/ui_checks/`, `scripts/walks/maps/`, `tests/test_jobs.py`, `tests/test_home.py`, `tests/test_ui_routes.py`, `tests/test_ui_static.py`, `tests/test_changes.py`, `tests/test_catchup.py`, `tests/operations/jobs.py`, `tests/operations/jobs.seen`, `specs/v27/`.
**Must not touch:** `erudition/hooks.py`, `erudition/bootstrap.py`, `erudition/hook_read.py`, `erudition/threadpage.py`, `erudition/updates.py`, `tests/test_canary_v6.py` (the coordinator adds the routes), `README.md`, `specs/board.md`.

## Depends on

03; v26's 09 on `main`, which changes the page and its server.
