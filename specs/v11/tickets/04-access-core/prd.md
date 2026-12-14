# 04 access-core

The access model: tables, the approved lock, the account decision, grant suggestions.

Follow `specs/v11/rules.md`. Reason for a separate builder: independence (its files are disjoint from every other wave-2 ticket) and isolation (reading these modules in full).

## Behaviour

Every behaviour of these modules at the wave's starting commit stays, as `rules.md` ("What must not change") defines it. The modules get as small as that allows.

Fallback fix (row 4 of `docs/fallback-audit.md`): in `current_account`, when the lock is a `LockProblem` and a `transcript_path` is given that is not inside a personal config folder, return `FOREIGN` instead of falling through to the environment check. A transcript inside the personal folder, or no transcript, behaves as today.

## May touch

- `erudition/access.py`, `erudition/refusals.py`, `erudition/suggest.py`, `erudition/terms.py`
- Tests: any file under `tests/`, only as `rules.md` ("Tests") allows. A new test goes in the existing test file for the module it tests.
- `pyproject.toml` and `uv.lock`, only through `uv add` for an approved dependency.

## Must not touch

- Any other file in `erudition/`. If one of your changes needs a change there, stop that change and put it in your report for ticket 12.
- `specs/` (the coordinator records evidence), `README.md`, `WHY.md`, `CLAUDE.md`, `scripts/`, `.github/`, `docs/`.
- `erudition/__init__.py`'s `__version__`.

## Non-goals

- Pruning tests (ticket 13). Cross-module merges (ticket 12).
- Any behaviour change not listed above.

## Depends on

02 legacy-removal.
