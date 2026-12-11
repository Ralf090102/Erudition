# 01 baseline

The "before" every later ticket is compared with, recorded at `5a35ca2`. Built inline by the coordinator.

## Behaviour

- `specs/v11/measure.py`: files, raw lines, code lines (after `ruff format` at 120 columns on a temp copy) and tokens for `erudition/`, `tests/`, `scripts/`.
- `specs/v11/oracle.py write|check` and `specs/v11/oracle/`: the MCP tools (name, description, schema) and each command's and subcommand's `--help` output and exit code.
- `specs/v11/evidence/baseline.md`: the test run, the measure table, and the full-package mutation score (mutmut 3.10.0 with `only_mutate` removed, run in a separate checkout of `5a35ca2`).
- `docs/fallback-audit.md`: the decision record from the audit of the hook entry point.

## May touch

`specs/v11/`, `docs/fallback-audit.md`, `specs/board.md`.

## Non-goals

Any change to `erudition/` or `tests/`.
