# 04 shell

The frame every view sits in, built in Ridge, and the split that lets the views be built side by side (D1, D3, D4, T9, T10). Reference: the rail, header band and rulers in every frame of `specs/v17/design/`.

## Behaviour

1. **Rail** (228 px): the mark and name with the version; the search field (focus on `/`); Home, Memories, Log, Health, Settings with their counts, the current one marked by the accent edge; Projects with a letter tile, the thread state line, objectives done over total and a small progress bar, each opening the project view (the note reader until 11 lands); Machines with a state dot and thread count; the vault and account with the day or night switch. Counts come from 05's rail data; until it answers, the rail shows names without counts, and a count that failed shows nothing.
2. **Header band:** the way back and the view's name on the left, up to four counts on the right, each a mono label over an Anton number. Views pass their own counts.
3. **Rulers:** a vertical and a horizontal divider as one CSS component (`.vr`, `.rt`), and the section label with its accent square. Settings uses neither.
4. **Routes:** one router; an unknown address shows a "No such page" view with a link Home under its own URL (F9); every view sets its own tab title ("<name> · Erudition"); one way back in the header band, from the folder path (Home / Project / Note) (R2).
5. **Links and buttons** (R11): links carry no underline in lists and headings until hover or focus; actions are buttons; hit areas are at least 24 px.
6. **Narrow** (T10): under 900 px the rail is a menu button in the header band that opens it as a sheet; counts wrap two by two; nothing scrolls sideways at 400 px.
7. **The split:** `style.css` keeps the shell and shared parts; `home.css`, `thread.css`, `project.css`, `settings.css`, `views.css` are created and loaded, each holding its view's existing rules moved unchanged, for 06–11 to rewrite. `scripts/ui_check.py` keeps its runner, fixtures and shared helpers, and its checks move unchanged into `scripts/ui_checks/{shell,home,thread,project,settings,views}.py`. The old views keep working inside the new frame until their tickets land.
8. Keyboard: every rail item and header control reachable in order, a visible focus ring, a skip link to the view.

## Files

**May touch:** `erudition/ui_static/index.html`, `app.js`, `dom.js`, `style.css`, the five new CSS files, `erudition/ui_static/rail.js` (new), `scripts/ui_check.py`, `scripts/ui_checks/` (new), `tests/page_world.py` (rail fixtures only).
**Must not touch:** every `.py` under `erudition/`; `home.js`, `thread.js`, `context.js`, `note.js`, `search.js`, `memories.js`, `objectives.js`, `drafts.js`, `server.js` beyond the one line that mounts each in the new frame.
