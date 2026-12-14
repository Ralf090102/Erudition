# 02 legacy-removal: checks

All Claude-runs.

| # | Check | Pass when |
|---|---|---|
| 1 | `env -u CLAUDE_CONFIG_DIR uv run pytest -q` | no failure; every removed test is named in the report with the legacy item it tested |
| 2 | New tests, written first: a manifest with `[scopes]`; one with `scope_config_dir`; one with both `[access]` and `[scopes]` | each fails before the change and passes after with the exact message in the PRD |
| 3 | A script file (not an inline command) that greps `erudition/` for `\[scopes\]`, `scope_config_dir`, `migrate`, `0\.6`, `0\.7\.3`, `JSON_DOCTOR_SINCE` | the only hits are the new refusal and its message |
| 4 | `env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check` | the diff is exactly the `migrate` subcommand leaving `access.txt` |
| 5 | `uv run ruff check erudition tests scripts specs/v11`, `uv run mypy erudition` | clean |
| 6 | `uv run python specs/v11/measure.py` | recorded in the report |
| 7 | `env -u CLAUDE_CONFIG_DIR uv run pytest -q -m smoke` | passes (the installed-copy path still starts and lists 15 tools) |

## Critic's bite check

Restore the v5 reader's entry point as a no-op that returns "no access table" for a `[scopes]` manifest: check 2's tests must fail.

## Done

Checks 1–7 pass and the critic returns pass.
