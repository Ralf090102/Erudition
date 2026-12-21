# 04 quiet-marks

S5 and S6 of the plan's audit: red off decoration, and no raw folder names.

## Behaviour

1. **Waiting cards** (`waiting.js` `kindLabel`, on Home and Waiting on you): the two-digit index (`span.n`) is in the muted colour in every kind; today it inherits the kind line's colour (accent for a question, `--error` through `.item.failed .kind`). The kind word keeps the colour it has today. The project view's first waiting item (`project.js`, "01 · Question" in one text node) gets the same split: the index muted, the kind word in its colour.
2. **Account tags** (`dom.js` `tag`, `.tag`: "acme" beside a log line, a memory group, a draft): on the neutral `--code-bg` surface in the text colour, not on `--accent-surface`. Shape and size unchanged.
3. **Search results' kind** ("Note", "Memory", "Log"): a muted mono word after the title, not an account tag. `tag()` is for accounts only.
4. **Ticked checkboxes** (`input[type=checkbox]`, `input[type=radio]` in `style.css`): `accent-color` is the text colour, as the project view's objectives already are. A ticked box in a note's text (`views.css`, `.text input:disabled:checked`, drawn with `background: var(--accent)`) is drawn in the text colour too. Settings' toggles and other controls are not checkboxes and are unchanged.
5. **A memory's place in search**: the memories view's name for it (`placeName` from `memories.js`: "In your notes", or the folder name without its leading dash: `code-shop`), not `folderName`'s raw `-code-shop`. Notes and log hits unchanged.

## States

- Night and day; the panel ground (a waiting card on the panel keeps `panelMuted` for its index).
- A search with no memory hits: unchanged.
- Forced colours: the tag keeps a visible boundary (it has a border role today; keep it).

## Non-goals

- What counts as a kind, the cards' order or text.
- The filled button, links' hover colour, the focus ring and the selection colour (interaction states, allowed by DIRECTION.md; 05 records them).

## Files

**May touch:** `erudition/ui_static/waiting.js`, `erudition/ui_static/project.js` (the first waiting item's label), `erudition/ui_static/home.css` (`.item .kind .n`), `erudition/ui_static/views.css` (the note's ticked box), `erudition/ui_static/style.css` (`.tag`, the checkbox rule), `erudition/ui_static/search.js`, `erudition/ui_static/memories.js` (only to share `placeName`, already exported), `scripts/ui_checks/home.py`, `scripts/ui_checks/views.py`.
**Must not touch:** `dom.js`'s `tag` signature (callers stay), Python modules.

## Depends on

01 (both touch `style.css`).
