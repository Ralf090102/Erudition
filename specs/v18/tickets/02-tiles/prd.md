# 02 tiles

S3 of the plan's audit: every header tile's label on one line.

## Behaviour

1. A band count (`rail.js` `drawBand`, the `dl.counts` tiles) takes an optional `said`, the count's full name. The tile shows `label`. Assistive tech reads `said` in its place: the `dt` holds the label `aria-hidden` and `said` in an `.unseen` span, and the tile carries `title` = `said` for hover. A count without `said` renders as today.
2. Home's tiles: `Working` (said "Threads working"), `Waiting` ("Waiting on you"), `Open` ("Objectives open"), `Logged` ("Log lines today"). Values and the accent on Waiting unchanged.
3. The project view's tiles: `Done` ("Objectives done"), `Waiting` ("Waiting on you"), `Threads`, `Touched` ("Last touched"). Values unchanged ("1 of 3", "Today", "Never").
4. Settings' band drops its last tile, "Kept for", and `settings.css`'s `#bar .counts > div:last-child dd` rule (which set that tile's sentence in the body face) goes, so Version keeps the numeral face. On the tabs whose settings are kept for the account on this machine (Appearance, Home, Context window: `KEPT` in `settings.js`), a muted line opens the tab's body: "Kept for this account, on this machine." It shows while the tab loads and when its settings failed to load, since it is about where they live, not their values. The other tabs (Account and access, Machines, About) don't show it.
5. Memories' tiles (`Memories`, `New`) already fit; unchanged.

## States

- 1280, 900 and 560 px: every tile label fits one line (the tiles keep their width). Under 900 px the band reflows as today.
- A long value (a vault named `my-very-long-vault-name`) wraps inside its tile as today; only labels are in scope.
- Night and day.

## Non-goals

- The tiles' width, the values' face or size, the number of tiles elsewhere.
- Uppercase or tracking (B).

## Files

**May touch:** `erudition/ui_static/rail.js` (`band`'s count rendering only), `erudition/ui_static/home.js` (the tiles' words), `erudition/ui_static/project.js` (its band), `erudition/ui_static/settings.js` (`band` and the kept tabs' opening line), `erudition/ui_static/settings.css` (the last-tile rule; the line's spacing), `scripts/ui_checks/home.py`, `scripts/ui_checks/project.py`, `scripts/ui_checks/settings.py`.
**Must not touch:** `style.css` (01, 03, 04), the Python modules (the words live in the page).

## Depends on

01 (both touch `rail.js`).
