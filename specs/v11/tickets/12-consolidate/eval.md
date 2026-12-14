# 12 consolidate: checks

All Claude-runs.

| # | Check | Pass when |
|---|---|---|
| 1 | `env -u CLAUDE_CONFIG_DIR uv run pytest -q` | no failure; the count matches the merged wave-2 tree's count (retargets only) |
| 2 | `uv run ruff check erudition tests scripts specs/v11`, `uv run mypy erudition` | clean |
| 3 | `env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check` | `oracle: identical` |
| 4 | `uv run python specs/v11/measure.py` | lines and tokens of `erudition/` and `scripts/` both lower than the merged wave-2 tree |
| 5 | `env -u CLAUDE_CONFIG_DIR uv run pytest -q -m smoke` | passes |
| 6 | Hook start-up: `time` of `erudition hook stop </dev/null` and `erudition hook git-guard </dev/null`, 5 runs each, before and after | the median is not more than 50 ms slower |
| 7 | `uv build` then `python scripts/release_check.py wheel` (or its moved path) | the wheel builds and the check passes |

## Critic's bite check

Three one-line breaks in merged helpers (a path comparison, a CRLF normalisation, an atomic write): each must fail a test.

## Done

Checks 1–7 pass and the critic returns pass.
