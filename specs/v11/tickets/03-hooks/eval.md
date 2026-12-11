# 03 hooks: checks

All Claude-runs. Run from the ticket's worktree.

| # | Check | Pass when |
|---|---|---|
| 1 | `env -u CLAUDE_CONFIG_DIR uv run pytest -q` | no failure; the pass count is the starting count plus the tests this ticket added, minus the ones `rules.md` let it remove (each named in the report) |
| 2 | `uv run ruff check erudition tests scripts specs/v11` and `uv run mypy erudition` | clean |
| 3 | `env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check` | `oracle: identical` |
| 4 | `uv run python specs/v11/measure.py` | code lines and tokens of `erudition/` are both lower than at the starting commit |
| 5 | `git diff --name-only <start>..HEAD` | only may-touch files |
| 6 | `git diff <start>..HEAD -- tests/` read by the critic | every changed test line is a retarget, a named fix's test, or a removal the report justifies; no assertion was loosened |
| 7 | Each fallback fix in the PRD (1, 2, 3, 5, 7, 9, 10, 11, 12, 13 and the owed keep test) | has a test that failed before the fix and passes after; both runs are in the report |
| 8 | `printf '%s' '{{not json' \| env -u CLAUDE_CONFIG_DIR uv run erudition hook git-guard; echo $?` | prints the "no readable command" line on stderr, exit 0 |

## Critic's bite check

Before reading the source diff, the critic picks three behaviours these modules own, breaks each in the built code (one line), and confirms a test fails. A break no test catches is reported as a coverage gap for ticket 13, not as a failure of this ticket, unless the break is in a line this ticket rewrote and a pre-existing test used to cover that behaviour.

## Edge cases the critic reads for

- A removed `try/except` whose failure the docs or a test name as handled.
- A merged personal/scoped path that now shows a scoped account text it must not see (error details, other accounts' names, note paths).
- A Windows or Linux branch removed or altered.
- A changed message, exit code or written file byte.
- A hook that no longer survives running twice, or a write that is no longer temp-then-rename.

## Done

Checks 1–6 pass, the critic returns pass, and the report lists what was left and why.
