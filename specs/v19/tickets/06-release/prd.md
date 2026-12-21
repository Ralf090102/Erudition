# 06 release

## Behaviour

1. `DESIGN.md`: the peek panel's entry (an overlay, existing roles), the capture field, the roadmap timeline (as Activity's). `DIRECTION.md` if any of it departs from the thesis.
2. `README.md`: the page's writes (capture, objectives on the project page), the roadmap and what it reads from `specs/`, Commands and what a work account sees of them.
3. `bug-sweep` over the version's diff; confirmed findings fixed.
4. `release/0.19.0` sets `__version__ = "0.19.0"` after 0.18.3 is merged and released; its PR body says to merge the version's PR first. Pushing and opening PRs is asked first.

## Files

**May touch:** `DESIGN.md`, `DIRECTION.md`, `README.md`, `erudition/__init__.py` (release branch only), any file a confirmed sweep finding needs.

## Depends on

01 to 05; v18 released.
