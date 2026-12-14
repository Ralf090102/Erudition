# 01 baseline: checks

| # | Check | Who | Pass when |
|---|---|---|---|
| 1 | `uv run python specs/v11/measure.py` at `5a35ca2` | Claude-runs | prints the table recorded in `plan.md` |
| 2 | `env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check` right after `write` | Claude-runs | `oracle: identical` (the recording is repeatable) |
| 3 | Bite: change one MCP tool docstring word, run `oracle.py check` | Claude-runs | exit 1 with the diff; revert |
| 4 | `mutmut results --all true` in the baseline checkout | Claude-runs | a per-module killed/survived table is in `evidence/baseline.md`; if the run is still going when wave 2 ends, the table is added when it finishes and the board says so |

## Done

Checks 1–3 pass and check 4's table is recorded or its run is in progress with the log path on the board.
