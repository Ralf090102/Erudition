# 13 test-floor: checks

All Claude-runs.

| # | Check | Pass when |
|---|---|---|
| 1 | `env -u CLAUDE_CONFIG_DIR uv run pytest -q` | passes |
| 2 | Full mutation run with the reduced suite, compared with `mutants-full.txt` by `specs/v11/compare_mutants.py` | no mutant killed by the full suite survives the reduced one; the script exits 0 |
| 3 | `uv run --with pytest-cov pytest --cov=erudition --cov-branch -q`, full suite vs reduced | line and branch coverage not lower |
| 4 | A script greps `specs/v[1-9]*/tickets/*/eval.md` and `specs/v10` for `test_\w+` and `tests/\S+\.py`, then checks each still exists | none missing |
| 5 | The protected files of Definition 2 | byte-identical to the ticket's starting commit, except retargets ticket 12 made |
| 6 | Bite: remove one more test that kills a mutant only it kills; run check 2 | the script exits 1 naming the mutant; restore |
| 7 | `uv run python specs/v11/measure.py` and `pytest --collect-only -q \| tail -1` | recorded before and after |

## Done

Checks 1–7 pass. If the full mutation runs cannot finish, the ticket stays open, the code shrink ships without it and the board says exactly which step is left.
