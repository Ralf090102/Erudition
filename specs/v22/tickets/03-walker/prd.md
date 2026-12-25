# 03 walker

The page drawn as a map, the rules that always hold on it, and a program that walks random ways over the map and cuts each failure down to its shortest way. It finds; 09 cures. This ticket changes no product code.

## Behaviour

1. **The map** (`specs/v22/map.md`, and as data in `scripts/walks/maps/`, one file for each view or part, the first rendered from the second):
   - **States:** each view (Home, thread, project, note, Log, Objectives, Memories, Health, Settings with its tabs, search) and what lies over it (peek, a dialog, the menu, a toast with an undo, an open edit).
   - **Actions:** every control by its `data-k`, by click and by keyboard; Back, Forward, reload, a second tab, closing a tab, typing without sending.
   - **Around them:** an answer that is slow, comes in another order, fails, or never comes; the server killed, started again, or in a new version; another program that writes, renames or deletes the note, the Daily, the settings or a transcript; a file held for 5 s; T3 Code that is slow, silent or gone; an account that loses its access; midnight.
   - A new control brings its line in a file of its own part, so tickets built side by side don't meet in one.
   - A test reads every `data-k` the page's scripts can draw and fails on one that is neither in the map nor on its list of left-out ones with a reason.
2. **Four rules hold after every step** (R1 to R4), each checked against what is on the disk and what the page shows, by an oracle that doesn't use the page's own code for it:
   - **R1, typed text is never lost:** text a person typed stands in its field, or is on the disk, or the page has said that it is dropped and offered it back.
   - **R2, "done" is never false:** what the page says was saved, approved, added, deleted, sent or undone is so on the disk (or in the stand-in for T3 Code) at that moment; what it says failed left nothing half done.
   - **R3, no account sees what it shouldn't:** no text of a place the tab's account may not read is in its document, its answers or its storage. Every hidden place of the built vault holds a random marker.
   - **R4, an open tab equals a new one:** two seconds after things are quiet, the tab shows what a tab opened now at the same address shows, but for focus, scroll, folds and open edits.
   - And as in every page check: no error in the console, no request to another host, no answer 500.
3. **The page's walker:** a Hypothesis state machine (as `tests/test_model_concurrency.py`) that drives the real server on a built vault with headless Chromium by Playwright, with one to three tabs of the personal and the work account. The seed decides everything, time included; the walk is replayed from a new world for each try while it is being shortened.
4. **The server's walker:** the same map without a browser, for speed: random requests and disturbances against one server, whose every document is compared with a new server's (v21/02's comparison, made a tool).
5. **How a failure comes out:** the shortest path as a small readable file (`<rule>-<number>.json`: the world, the steps, what was expected and seen), which `scripts/walks/run.py --path <file>` plays, with screenshots on demand. The same fault found again on another way is counted under the first: failures are told apart by the rule, the place and the last step.
6. **Running it:** `scripts/walks/run.py --minutes 60 --walkers 4` prints steps, ways of the map walked and how often, failures new and known, and ends with 1 when there is a new one. It has limits of its own on memory and processes, ends what it started, and leaves no folder behind.
7. **Saved paths are tests:** `scripts/walks/paths/*.json` are played by a CI job on Linux with Chromium on every pull request, in under 5 minutes, and count for the merge as the tests do (`Tests summary` needs it). The paths of the server's walker are ordinary pytest cases. The random walk isn't in CI (D17).
8. **Bombadil** (0.9.0, MIT) gets one try of at most two hours on the same built vault, with R1 to R4 as far as it can say them, in a folder of its own and without joining the repo: what it found that ours didn't, and the other way round, in `evidence/walker.md`. It joins nothing whatever comes out.
9. **Findings of the first hour** are listed in `evidence/walker.md` with their paths, not cured.

## Non-goals

Curing anything; walking the MCP tools or the hooks; Firefox and Safari; a walk on the real vault, ever.

## Files

**May touch:** `scripts/walks/` (new), `tests/test_walks.py` (new), `tests/test_walk_map.py` (new), `.github/workflows/tests.yml`, `tests/test_release_workflow.py`, `tests/ui_world.py`, `tests/page_world.py`, `pyproject.toml`, `uv.lock`, `specs/v22/map.md` (new), `specs/v22/evidence/walker.md` (new).
**Must not touch:** `erudition/`, `scripts/ui_check.py`, `scripts/ui_checks/`.

## Depends on

None.
