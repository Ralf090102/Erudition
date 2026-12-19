# 02 design-system

Ridge as binding tokens, and the palette every theme gets (D1, D2, D15, D16, T1, T2). Run through the `design-system` skill's codify phase: rebuild `DESIGN.md`, rewrite `DIRECTION.md`, lint, export.

## Behaviour

1. **`DESIGN.md`** holds Ridge's tokens: the three faces and the type scale as drawn (section label 20 Anton caps; view title 22/600; card title 15/600; body 13; small 12; mono label 10.5 with 0.12em spacing; the large numerals 76–84, 34–44 and 30), spacing steps, corner sizes (8 panel and card, 4 control), the grid (40 px, its line role), the ruler (edge, 10 px minor and 50 px major ticks, 14 px deep), the hatch (135°, 1 px on 4–6 px), the context bar (10 px, 2 px gaps, five parts and the reserve), the timeline, the button kinds (plain outlined; one filled accent button a view at most), focus ring, motion. Values come from `specs/v17/design/*.html`.
2. **`DIRECTION.md`**: the thesis rewritten for Ridge ("a drafting sheet: black and paper, one red, big numbers, measured edges"), the signature (the ridge and the ruler), what the accent may mark (D2), and the ask-first list (a new role, a second accent, a new face, a new divider kind, a sentence headline).
3. **`themes.py`**: roles per T2; built-ins per T1 with `ridge` as `DEFAULT`; `DEFAULT_ACCENT` `#d42a20`; swatches Red, Amber, Green, Blue, Violet, Rose and any hex. `CANVAS_BAND` changed only if 01 §7 says so, with the contrast table as proof. A removed built-in id resolves to `ridge`; a removed role in a vault theme is ignored with a note.
4. **Derivation.** `panel` is the far end from the canvas (paper on a dark canvas, near-black on a light one), `panelText` and `panelMuted` on it; the accent has a canvas form and a panel form, each AA on its ground; each bar role has both forms.
5. **Fonts** under `erudition/ui_static/fonts/` as WOFF2 with their licence files, declared in a `fonts.css` with `font-display: swap`, packaged in the wheel.
6. **Tokens to CSS:** the roles reach the page as custom properties through the existing look route; `ui_static/tokens.css` holds the non-colour tokens. No view is restyled here.

## Files

**May touch:** `DESIGN.md`, `DIRECTION.md`, `erudition/themes.py`, `erudition/ui_static/fonts/`, `erudition/ui_static/fonts.css`, `erudition/ui_static/tokens.css`, `pyproject.toml` (package data only), `tests/test_themes*.py`, `scripts/palette_check.py` (new).
**Must not touch:** `erudition/ui_static/style.css` and every `.js` there, `erudition/ui.py`, `erudition/threadpage.py`, `scripts/ui_check.py`.
