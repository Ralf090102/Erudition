---
status: accepted
drafted: 2026-12-19
---

# Direction: Erudition's page

`provisional` until the user has read the thesis and the ask-first list (v17/02's user check); then `committed`.

## Thesis

A drafting sheet: black and paper, one red, big numbers, measured edges. The page sits beside a chat and is read in glances, so each view leads with one thing on one contrasting panel, says how full or how many in a number you can read across the room, and cuts its areas apart with rulers instead of boxes. It looks finished because everything agrees (one accent, three faces, two corner sizes, one kind of divider), and it looks like Erudition because of the ridge and the ruler, not because anything shouts.

Modes: Home and the thread page are Operate; the note reader and the project view are Read.

## References

- **The Ridge frames** (`specs/v17/design/ridge-*.html` and `.png`, night and day: home, project, thread, settings), accepted 2026-12-19 after sixteen rounds (the Design record in `specs/v17/plan.md`). They are the reference for layout, spacing and wording; `DESIGN.md` is the reference for tokens.
- **The AdVantage Marketing site** (Framer's gallery), for the ground and the type: near-black, one warm paper region, one red, Anton, Montserrat, DM Mono. Taken from it is the contrast of regions and the focal point, not its length, its pictures or its selling voice. Its hairline grid was taken in 0.18.0 and dropped in 0.18.3 on the unslop audit (user, 2026-12-21): the ruler is the one divider.
- **T3 Code's themes**, for the format: a canvas and an accent derive a palette, `colors` overrides a role, `variants` holds one appearance.

## Signature

- **The ridge:** how a thread's context grew, drawn as a hatched mountain with a red line, a drop at each compaction, dots at the costliest moments, each named by its file in the tip and the text alternative, boxed mono labels only for where it compacts, its compactions and now, and a dashed line where it compacts. In a thread's wide form alone, the three largest steps since the last compaction also carry their item's name and size beside the dot ("plan.md +18k"), in the labels' mono, muted and without a box; one without a free place stays in its tip. It is the one picture on the page.
- **The ruler:** every divider between areas is a measuring edge with ticks, the ridge chart's axis reused. Settings is the exception: tabs across the full width, no rulers.

## What the accent may mark

Red marks three things: what waits on you (the Waiting tile's value, a question's or a failure's kind word, a failure's text, Health's dot in the rail, a thread waiting on your answer, the first waiting item's border), where you are (the rail's current edge, Settings' current tab, the links graph's current note) and the one action of a view (at most one filled button a view). It may also be the fullness number of a thread near its limit, the ridge line and its COMPACTS AT and NOW labels, the square before a section label, the newest timeline dot, in a Roadmap the dot of each version being built, in Settings what a plan of access opens and what it found that may be private, the brand mark and Settings' preview of a theme. Hover, the focus ring and selection may use it too. Nothing else is red: not counts, not "new", not chips or tags, not indexes, not ticked boxes, not decoration. Compact is always a plain button. The UI check `red_marks_only_what_direction_lets_it` (`scripts/ui_checks/shell.py`) holds this list and fails any other red.

## Hard constraints

- Every colour comes from a role (`DESIGN.md`, `erudition/themes.py`); a stylesheet holds no other colour.
- Every derived pair passes WCAG AA in both appearances, whatever accent is picked. Tests check it.
- The context bar's five colours stay apart for protanopia, deuteranopia and tritanopia (`scripts/palette_check.py`), and never carry meaning alone.
- The three faces are bundled with the page; it never asks another host for anything.
- Themes set colours only, never CSS, fonts, shapes, rulers or hatching. A theme file can't run or load anything.
- An account sees a vault theme only if it may read that file.
- With reduced motion, nothing moves. A redraw never replays an animation.
- The page works from 400 px (beside a thread) to a full window with no sideways scrolling, by keyboard, with a visible focus ring; the ridge and the links graph each have a text alternative.

## Latitude

Free to change without asking, as long as the constraints hold:
- Spacing and type sizes within the scale in `DESIGN.md`, and small layout fixes at any width.
- Motion details within the quick, calm and fill timings.
- How a derived role is tuned in `themes.py`, while its tests and the palette check pass.
- Wording inside a view, in plain sentences.

Ask first:
- a new colour role;
- a second accent;
- a new face, or a new weight of one;
- a new kind of divider (anything but the ruler, or tabs in Settings);
- a sentence as a headline;
- a second panel in a view, or a change to a layout the frames fix.

## Settled (the user, 2026-12-19)

- **The filled button** is `accentFill` with white text (`accentFillForeground`) in both appearances, as the frames draw it; `accent` stays the canvas form for text and lines.
- **Error and accent are both red.** A failure is something that waits on you, so it keeps a red close to the accent, and it always carries a word ("Failed", "Couldn't read"): colour alone never says an item failed.
- **A focus ring on the panel** is drawn in `panelAccent`.

## Settled (the user, 2026-12-31)

- **A thread's page uses a full window.** From 1100 px of room the panel takes the whole width, the numbers at its left and the ridge at its right; under it the Story stands left, and what fills it, the drafts and the project stand in a column at the right that stays in sight. The frames of v17 don't show this form. With less room the page is as they draw it.
- **Memories is read beside its list.** From 1100 px of room the list stands left, with what is new first, then the ruler upright, then what is chosen in full. The view opens with the newest of what is new, and nothing but the button marks it as seen. With less room each memory opens in its place.
- **A project leads with one panel** over its three columns: what waits on you, or else what is next, beside the last 28 days. Under it everything but State is one line until it is pressed, only what is due or in a thread stands in full, and only the box ticks an objective.

## Open questions

- Should the page follow T3 Code's own theme when there is one? Offered and not picked (2026-12-18); the vault folder was picked instead.

## Credits

The 0.18.3 polish (a plain ground, muted counts and marks, red only where this file lists it) follows an audit with [unslop](https://github.com/heydamir/unslop) by Damir Sokolovsky, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); its order of fixes was adapted to Ridge's tokens.
