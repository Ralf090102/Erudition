# 04 docs-release

## Behaviour

- README's digest section: the commits bullet says commits on every local branch and worktree count once, by author date + subject + diff; GitHub squash merges of counted work don't count again; a line is never lowered; the per-day files under `.erudition/git-counted/` and their 45-day retention. A short paragraph on `.erudition/verdicts.jsonl` and `erudition digest --stats`.
- `WHY.md`: one paragraph on why counted keys are kept instead of recounted (a recount drops when a merged branch is deleted).
- Release: after 02 and 03 are merged to `main` and 05 steps 1–2 have passed, a PR from `release/0.10.0` that only sets `__version__` to 0.10.0 (README Releasing); merged when green; the Release run for its merge SHA says "releasing 0.10.0".

## Non-goals

Any public example naming the maintainer's vault or machines.

## May touch

`README.md`, `WHY.md`, `erudition/__init__.py` (release PR only).

## Must not touch

Code under `erudition/` besides `__init__.py`.

## Depends on

02, 03; 05 steps 1–2 before the release PR.
