# 01 prototype

Three clickable layouts with made-up data, so the user picks by looking instead of reading.

## Behaviour

1. One self-contained HTML file, `specs/v13/prototype/layouts.html`, opens from disk with no server. A switch at the top changes between:
   - A: single column;
   - B: two columns (Needs you and Activity left, the rest right);
   - C: a list with a detail pane.
2. Every layout shows the five panels of D2 with the same made-up data: 4 drafts (one over 200 characters), 1 blocked project, 1 failed check, 1 unapproved access change, 1 machine silent for 9 days, 12 activity lines over 4 projects (3 new, 2 from a work account, one project with 22 commits), 2 machines, 2 accounts, 6 projects.
3. A second switch changes the data: normal, nothing needs you, one panel failed, much (40 drafts, 120 activity lines).
4. Draft buttons work in the page (approve, edit, discard, undo) and save nothing.
5. Light and dark follow the system.
6. At 1440×900 with the normal data, all of Needs you is visible without scrolling.
7. The user's pick, and any change they ask for, goes under Amendments in `plan.md`. Ticket 06 builds that.

## Non-goals

No real data, no code under `erudition/`, no brand or logo work.

## Data, state, persistence

None. Invented names only (`Garden`, `Bakery`, account `acme`); no real project, client, account or machine name.

## UI states

Normal, empty, failed panel and overflow, through the switch in 3.

## Edge cases

- 900 px wide: no horizontal scrolling; B falls back to one column.
- Keyboard: every control is reachable with Tab and shows focus.

## Files

**May touch:** `specs/v13/prototype/`, `specs/v13/plan.md` (Amendments), `specs/board.md`.

**Must not touch:** `erudition/`, `tests/`.

## Depends on

Nothing.
