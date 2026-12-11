# 14 floor-report: checks

| # | Check | Who | Pass when |
|---|---|---|---|
| 1 | `uv run python specs/v11/delete_probe.py --summary` | Claude-runs | every passing deletion is applied or has a reason in `specs/v11/evidence/deletions.md` |
| 2 | Bite: add an unused helper function to a module, run the probe on that module | Claude-runs | the probe reports it as a passing deletion; remove it |
| 3 | Every number in `docs/v11-floor.md` | Claude-runs | reproduces from a command quoted beside it |
| 4 | The comparison table's "before" column | Claude-runs | equals `specs/v11/evidence/baseline.md` |
| 5 | Read the report | User-checks | the floor argument convinces; open items are clear |

## Done

Checks 1–4 pass; the report is linked from the PR.
