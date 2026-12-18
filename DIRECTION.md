---
status: committed
committed: 2026-12-18
---

# Direction: Erudition's page

## Thesis

A tool that sits beside a chat and is read in glances. It earns trust by being calm and exact: quiet neutrals, one accent for what can be done, and colour that means something only where it must. It looks finished because every detail agrees (one radius per kind of thing, one easing, one accent), not because anything is loud.

## References

- **T3 Code's themes**, for the format: a canvas and an accent derive a palette, `colors` overrides a role, and `variants` holds one appearance. A T3 Code theme file mostly works here.
- **The wireframe pick of 2026-12-17**, for the layout: the context bar of A with the story of C (the "Erudition wireframes" canvas, private).

## Signature

The context bar: a rounded track whose parts (set-up, conversation, notes) keep the same hues in every theme and fill in once when a view first shows it. It is the thing a glance is for.

## Hard constraints

- Every colour comes from a role (`DESIGN.md`, `erudition/themes.py`); the stylesheet holds no other colour.
- Every derived pair passes WCAG AA in both appearances, whatever accent is picked. Tests check it.
- With reduced motion, nothing moves. A redraw never replays an animation.
- Themes set colours only, never CSS: a theme file can't run or load anything. The page's policy refuses style attributes, so colours go in through the style object.
- An account sees a vault theme only if it may read that file.
- The page works from 400 px (beside a thread) to a full window with no sideways scrolling.

## Latitude

Free to change without asking, as long as the constraints hold:
- Spacing and type sizes within the scale in `DESIGN.md`, and small layout fixes at any width.
- Motion details: which property moves and by how much, within the quick, calm and fill timings.
- The built-in themes' canvases and accents, and adding a built-in theme.
- The look of the Appearance controls.

Ask first: a new role, a second accent, a font that has to be downloaded, or a change to the layout the wireframe pick fixed.

## Open questions

- Should the page follow T3 Code's own theme when there is one? It was offered and not picked (2026-12-18); the vault folder was picked instead.
