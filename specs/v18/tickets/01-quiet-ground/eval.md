# 01 quiet-ground: eval

## Checks

1. **Claude-runs.** A page check opens Home, a thread, a project, Settings, Memories, Search, a note, Log and Health, night and day, and asserts `getComputedStyle(document.body).backgroundImage === "none"`. Fails on today's `style.css`.
2. **Claude-runs.** With `health_to_fix` 2 and 3 new memories: the Memories and Health counts' computed `color` equals the muted role's, and one `.dot.accent` sits in Health's link. With `health_to_fix` 0: no dot. Fails on today's rail (the counts are accent).
3. **Claude-runs.** Log with a new line: `.new`'s computed colour equals the text role's.
4. **Claude-runs.** `ui_check.py` passes in full (axe included), and the 1280/560/400 screenshots of Home and a project are looked at: no grid, rulers intact.
5. **Claude-runs.** `uv run pytest -q -n auto`, ruff and mypy clean.

## Edge cases

- `prefers-contrast: more` and forced colours: the dot is decoration only; the words carry the meaning.
- A vault theme: the dot uses the accent role, so it follows the theme.

## Done when

Checks 1 to 5 pass on the merged tree, each new check shown failing once on the old code.
