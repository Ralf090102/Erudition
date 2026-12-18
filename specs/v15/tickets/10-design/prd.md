# 10 design

The page's layout stays (A6). This ticket polishes it: themes, an accent picker, light and dark, motion, and every width from the panel beside a thread to a full window.

## What the user gets

- **Appearance on Home:** a theme picker, System / Light / Dark, and an accent picker (a few swatches and any colour). A change shows at once and is kept for the account.
- **Themes:** the built-ins, plus every JSON file in `System/erudition-themes/` that the account may read. A broken file is listed with why, and the page carries on.
- **Motion:** quiet and quick (under 250 ms): hover and press, folds that slide open, a fade between screens, toasts that slide in, the context bar's parts growing in. None of it runs with reduced motion.
- **Widths:** 400, 560, 900 and 1280 px all read well, with no sideways scrolling outside wide tables and code.

## Shape

- `erudition/themes.py`: the theme format, the built-ins, loading the vault's themes through `AccountView`, and `palette(theme, appearance, accent)`, which derives every role and keeps each pair the page uses at WCAG AA or better.
- `ui.py`: `/api/look` answers with the account's palette in both appearances and the themes it may pick; `/api/settings` takes `theme`, `appearance` and `accent` and answers the same way, for a live preview. (A stylesheet route was planned, but the page logs in with a header a stylesheet link can't send. The page stays hidden until its look is there, and a tab keeps its last look for a reload.)
- `ui_static/`: style.css uses only roles, with no colour literals. The motion lives in one block under `prefers-reduced-motion: no-preference`.
- `DESIGN.md` and `DIRECTION.md` at the repo root record the tokens and the reasons (the `design-system` skill, phases 3 to 5).

## Theme file

```json
{"name": "Moss", "canvas": "#f6f7f2", "accent": "#3f7d4e",
 "colors": {"error": "#b3261e"},
 "variants": {"dark": {"canvas": "#141613"}}}
```

`name` is at most 40 characters. Colours are `#rgb` or `#rrggbb`. An unknown key or role is ignored, and the theme says so. A file over 64 KB, or one that isn't JSON, is refused.
