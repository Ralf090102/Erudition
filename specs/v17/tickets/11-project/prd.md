# 11 project

The project view (D9). Reference: `specs/v17/design/ridge-night-project.*`, `ridge-day-project.*`. Data shape: `specs/v17/evidence/project-data.md`. Links are a plain list here; 12 turns them into the graph.

## Behaviour

1. **Reached from** the rail's project rows, a thread's project tile and Home's project names. The address holds the project; reload and Back work.
2. **Header band:** the way back, the tile and name, and four counts: objectives done of total, waiting on you (accent when over zero), threads, last touched.
3. **Facts column:** Why with "Open the note" (the note reader); State with its last change; Decisions (the newest 3 as decision over reason and the option it beat, "All N" opens them all in place with a way to close).
4. **Work column** behind a vertical ruler: the first waiting item as a card with the accent edge and its action, "and N more" when there are more (opening the full Waiting list filtered to the project); Objectives with a progress bar, open ones first with their state under the title ("in a thread now", "next" for the first open one, the date done), ticking one through the existing objectives route with undo; Threads as cards drawn as on Home, with the working and finished counts.
5. **Activity column** behind a vertical ruler at full height: the timeline, 20 lines, then "N earlier" opening the rest.
6. **Links** behind a horizontal ruler across the first two columns: the list, grouped by kind, each a link; web links open in a new tab.
7. **States:** nothing waiting (no card; Objectives starts the column); no objectives ("No objectives yet", with how to add one in the note); no threads ("No thread is working on this."); a missing Why, State or Decisions section (that block absent, the rest moves up); no links (the band absent); a project the account may not read (the unknown-page view); loading.
8. **Narrow** (T10): work, facts, Activity, Links, each behind a horizontal ruler.

## Files

**May touch:** `erudition/ui_static/project.js` (new), `project.css`, `app.js` (the route only), `rail.js` and `home.js` and `thread.js` (only the link targets), `scripts/ui_checks/project.py`, `tests/page_world.py` and `tests/fixtures/page/` (worlds for item 7).
**Must not touch:** every `.py` under `erudition/`, `style.css`, `ridge.js`, `objectives.js` beyond calling it.
