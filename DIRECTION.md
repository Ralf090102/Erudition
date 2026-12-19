---
status: provisional
drafted: 2026-12-19
---

# Direction: Erudition's page

`provisional` until the user has read the thesis and the ask-first list (v17/02's user check); then `committed`.

## Thesis

A drafting sheet: black and paper, one red, big numbers, measured edges. The page sits beside a chat and is read in glances, so each view leads with one thing on one contrasting panel, says how full or how many in a number you can read across the room, and cuts its areas apart with rulers instead of boxes. It looks finished because everything agrees (one accent, three faces, two corner sizes, one kind of divider), and it looks like Erudition because of the ridge and the ruler, not because anything shouts.

Modes: Home and the thread page are Operate; the note reader and the project view are Read.

## References

- **The Ridge frames** (`specs/v17/design/ridge-*.html` and `.png`, night and day: home, project, thread, settings), accepted 2026-12-19 after sixteen rounds (the Design record in `specs/v17/plan.md`). They are the reference for layout, spacing and wording; `DESIGN.md` is the reference for tokens.
- **The AdVantage Marketing site** (Framer's gallery), for the ground and the type: near-black with a hairline grid, one warm paper region, one red, Anton, Montserrat, DM Mono. Taken from it is the contrast of regions and the focal point, not its length, its pictures or its selling voice.
- **T3 Code's themes**, for the format: a canvas and an accent derive a palette, `colors` overrides a role, `variants` holds one appearance.

## Signature

- **The ridge:** how a thread's context grew, drawn as a hatched mountain with a red line, a drop at each compaction, red dots with mono labels at the costliest moments and a dashed line where it compacts. It is the one picture on the page.
- **The ruler:** every divider between areas is a measuring edge with ticks, the ridge chart's axis reused. Settings is the exception: tabs across the full width, no rulers.

## What the accent may mark

Red marks three things: what waits on you, where you are, and the one action of a view (at most one filled button a view). It may also be the fullness number of a thread near its limit, the ridge line, the square before a section label and the newest timeline dot. Nothing else is red: not counts, not "new", not chips, not decoration. Compact is always a plain button.

## Hard constraints

- Every colour comes from a role (`DESIGN.md`, `erudition/themes.py`); a stylesheet holds no other colour.
- Every derived pair passes WCAG AA in both appearances, whatever accent is picked. Tests check it.
- The context bar's five colours stay apart for protanopia, deuteranopia and tritanopia (`scripts/palette_check.py`), and never carry meaning alone.
- The three faces are bundled with the page; it never asks another host for anything.
- Themes set colours only, never CSS, fonts, shapes, rulers, hatching or the grid. A theme file can't run or load anything.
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

## Open questions

- **The filled button at night.** The frames draw it `#d42a21` with white text in both appearances. `accent` at night is the canvas form (a lighter red, about `#ea4235`, so it reads on black), and white on it is 3.9:1, so `accentForeground` is near-black there (4.8:1). Matching the frames needs a fill role (the raw accent, 3.9:1 on the canvas as a shape, white on it at 5.1:1), which is a new role and so asks first.
- **Error and accent are both red.** `error` keeps its own derivation; in Ridge both read as red. A failure is also something that waits on you, so this may be right; if they need telling apart, error could move toward orange or rely on its label alone.
- Should the page follow T3 Code's own theme when there is one? Offered and not picked (2026-12-18); the vault folder was picked instead.
