# 07 setup

Machine setup and its checker: two modules that walk the same manifest and often mirror each other.

Follow `specs/v11/rules.md`. Reason for a separate builder: independence (its files are disjoint from every other wave-2 ticket) and isolation (reading these modules in full).

## Behaviour

Every behaviour of these modules at the wave's starting commit stays, as `rules.md` ("What must not change") defines it. The modules get as small as that allows.

## May touch

- `erudition/bootstrap.py`, `erudition/installed.py`, `erudition/doctor.py`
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
