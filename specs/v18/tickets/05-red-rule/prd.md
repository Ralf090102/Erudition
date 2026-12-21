# 05 red-rule

A page check that fails when red is used outside DIRECTION.md's list: the outside check that the polish holds and stays held.

## Behaviour

1. A helper in `scripts/ui_check.py`, `red_uses(page)`, walks every rendered element of the view and returns each one whose **resting** computed `color`, `background-color`, any `border-*-color`, `outline-color`, `accent-color`, or SVG `fill` / `stroke` equals one of the red roles: `--accent`, `--accent-fill`, `--accent-surface`, `--panel-accent`, `--error`. The roles are resolved through a probe element (`getPropertyValue` returns the unresolved `light-dark(...)`), so a theme's reds count too. A border or outline whose style is `none` is skipped (it reports `currentColor`). The focused element is blurred before the walk. Each use is returned with a short selector path and which property is red. Hover, focus, `::selection` and pseudo-elements are not walked.
2. An allowlist in the check file names each permitted use with DIRECTION.md's reason:
   - what waits on you: the Waiting tile's value, a question's kind word, a failure's kind word and its error text (`.bad`, error role), Health's rail dot, Home's "Waiting on your answer" state, the thread page's `.question` border, the project view's `.first-wait` border;
   - where you are: the rail's current-page edge (a box-shadow, not walked), Settings' current tab underline (`settings.css`), the links graph's current note (`.graph .centre`, `.ring`);
   - the one action: `button.main`, `a.main` and `a.button.filled` (together at most one in the view, asserted), the tile `.tile.on`;
   - a preview of the theme: Settings' Appearance swatches and its preview (`settings.js`), which show the accent on purpose;
   - the thread near its limit: the fullness number;
   - the ridge: its line where accented, `line.limit`, `circle.end`, the "COMPACTS AT" and "NOW" labels;
   - the section square (`.section-label::before`, a pseudo-element, not walked);
   - the newest timeline dot;
   - the brand mark (`.brand .mark rect`).
3. A check runs `red_uses` on Home, a thread page, a project, each Settings tab, Memories, Search, a note, Log and Health, night and day, at 1280 px, and fails listing every red use the allowlist doesn't name.
4. DIRECTION.md's "What the accent may mark" gains the brand mark, failure text and Health's dot, and says interaction states (hover, focus ring, selection) are allowed. (06 makes the edit; this ticket's allowlist is the source.)

## Non-goals

- Contrast (axe covers it), non-red colours, motion.
- Walking hover or focus states.

## Files

**May touch:** `scripts/ui_check.py` (the helper; never `ruff --fix` this file), `scripts/ui_checks/shell.py` (the check).
**Must not touch:** `erudition/` (a red this finds is fixed in its own ticket's files, or the allowlist question goes to the user).

## Depends on

01, 02, 03, 04 (it asserts their result).
