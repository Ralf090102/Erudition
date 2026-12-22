# 06 release

## Behaviour

1. `DESIGN.md`: the peek panel's entry (an overlay, existing roles), the capture field, the roadmap timeline (as Activity's; left out when 03 moved, D14). `DIRECTION.md` if any of it departs from the thesis.
2. `README.md`: the page's writes (capture, objectives on the project page), the roadmap and what it reads from `specs/`, Commands and what a work account sees of them.
3. `bug-sweep` over the version's diff; confirmed findings fixed.
4. With every ticket on `main` and its Tests run green, `release/0.19.0` sets `__version__ = "0.19.0"` and nothing else. The agent opens the PR and merges it once CI is green; merging is the release (CLAUDE.md, Releasing).
5. If 03 moved (D14): the board's row says where to, and the README doesn't name the roadmap.

## Files

**May touch:** `DESIGN.md`, `DIRECTION.md`, `README.md`, `erudition/__init__.py` (release branch only), any file a confirmed sweep finding needs.

## Depends on

01, 02, 04 and 05; 03 unless it moved (D14).
