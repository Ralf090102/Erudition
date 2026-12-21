# 06 release

## Behaviour

1. `DESIGN.md`: `spacing.grid` removed, and `tokens.css` re-exported from it so `--spacing-grid` goes too; the prose that describes the grid behind the page says the ruler is the one divider. The design.md linter, as v17/02 ran it, gives 0 errors.
2. `DIRECTION.md`: References no longer offer the hairline grid as taken (a dated line: dropped in 0.18.2 on the unslop audit, user 2026-12-21); "What the accent may mark" gains 05's additions; a line credits the audit to unslop by Damir Sokolovsky (CC BY 4.0, link), as its license asks of adaptations.
3. `README.md`: any sentence that describes the grid, the rail's red counts or the ridge's step labels is corrected; nothing else.
4. A bug sweep (`bug-sweep`) over the version's diff; confirmed findings fixed with a test.
5. `release/0.18.2` sets `__version__ = "0.18.2"`; its PR body says to merge the version's PR first.

## Files

**May touch:** `DESIGN.md`, `DIRECTION.md`, `erudition/ui_static/tokens.css` (re-exported, never hand-edited), `README.md`, `erudition/__init__.py` (release branch only).

## Depends on

05.
