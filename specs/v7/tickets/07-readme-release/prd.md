# 07 readme-release

**Goal:** 0.8.0 is ready for the user to publish: docs describe v7, the version is bumped, and the `v7/build` PR is open with green CI.

## Behaviour

- **README:** the access section covers grant suggestions (when they're offered, the two kinds, the widening flag, `--yes` never accepts, `access suggest`, the `Linked, not granted` section, comments lost in a rewritten table), the CLAUDE.md refresh, and the export rule. The doctor section covers `--json`, the schema-1 fields, the ID list (or a pointer to `doctor.CHECK_IDS`), the stability promise, and the cache path. Examples use generic vault names (`my-vault`), never the real vault's.
- **WHY.md:** a short section on why suggestions write ordinary grants instead of following live links (an account with write could link itself into any note) and why the lock format stayed fixed (mixed-version machines).
- **Version:** `erudition/__init__.py` and `pyproject.toml` at `0.8.0`; a changelog entry if the repo keeps one.
- `tests/test_readme_examples.py` passes with any new console examples.
- **PR:** open `v7/build` → `main` titled `v7: grant suggestions, doctor --json (0.8.0)`, with a body listing tickets 01–06, the board evidence, and what 08 still needs from the personal account. Wait for CI. Do not merge, tag or publish: the user does.

## Files

**May touch:** `README.md`, `WHY.md`, `erudition/__init__.py`, `pyproject.toml` (version only), `CHANGELOG.md` if present, `tests/test_readme_examples.py`, `specs/board.md`.
**Must not touch:** code under `erudition/` other than `__init__.py`.

**Depends on:** 01–06.
