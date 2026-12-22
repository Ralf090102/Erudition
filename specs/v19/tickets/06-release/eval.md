# 06 release: eval

## Checks

1. **Claude-runs.** `ui_check.py` in full, `pytest -q -n auto`, ruff, mypy, all green on `main` with every ticket merged.
2. **Claude-runs.** `release-check`: 0.19.0 > 0.18.3.
3. **Claude-runs.** The sweep's findings each fixed or declined with a reason, recorded in Eru by the skill.
4. **Claude-runs.** After the merge: the Release run for the merge SHA says "releasing 0.19.0" and is green; PyPI shows 0.19.0.
5. **Claude-runs.** Each sentence rules 1 and 2 ask for is quoted from `DESIGN.md` and `README.md`; `designmd lint` reports no error; with 03 moved, neither file names the roadmap.

## Done when

Checks 1 to 5 pass.
