# 06 release

## Behaviour

1. `README.md`: declared inputs (the format, `always:` only for what nothing loads already, single trigger words, `vN`), L16, the prompt hook and what it says when, "How it got here", the project page's Inputs and how it counts; `erudition bootstrap` once more per account after the upgrade. `DESIGN.md`: the swapped view and the Inputs rows, existing roles only. `CLAUDE.md`: the new modules. The hook list in `hooks.py`'s docstring.
2. The upgrade's own steps are said where `erudition upgrade` and the README's upgrade section say them: a new hook reaches the settings only through `bootstrap`.
3. `bug-sweep` over the version's diff; confirmed findings fixed, each with a test.
4. The page check whole, with screenshots, once on the merged tree.
5. With every ticket on `main` and its Tests run green, `release/0.20.0` sets `__version__ = "0.20.0"` and nothing else. The agent opens the PR and merges it once CI is green; merging is the release. The Release run for that merge SHA says "releasing 0.20.0" and is green, and PyPI has it.

## Files

**May touch:** `README.md`, `DESIGN.md`, `CLAUDE.md`, `erudition/hooks.py` (docstring), `erudition/upgrade.py` (rule 2), `erudition/__init__.py` (release branch only), any file a confirmed finding needs.

## Depends on

03, 04, 05.
