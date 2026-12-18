# 10 design: eval

- **User-checks:** the screenshots of each built-in theme in light and dark, at 400 and 1280 px, and the page beside a thread.
- **Claude-runs:**
  - `palette()` over every built-in theme, both appearances and 200 random accents and canvases: every pair the page uses passes AA (4.5:1 for text, 3:1 for the context bar's parts against the canvas, and for the focus ring and borders of controls).
  - A vault theme the account may not read isn't listed, and `/look.css` never uses it, even when the settings name it. This joins `tests/test_canary_v6.py`.
  - Broken files (not JSON, too big, bad colours, deep nesting, a `css` key) are listed as refused and change nothing else.
  - `/look.css` without a login is refused, like every other route.
  - Settings: unknown theme ids fall back to the default, a bad accent is refused with 400, and saving twice is the same as saving once.
  - `scripts/ui_check.py`: every check of 08 passes in each built-in theme × light/dark × 400/560/1280. axe finds 0 serious or critical. Nothing scrolls sideways. With reduced motion, no element has a transition or animation over 0 s.
  - `DESIGN.md` lints with 0 errors and 0 warnings.
