# 10 release-25: eval

## Checks

1. **Claude-runs.** `pytest -q -n auto`, `ruff`, `mypy`, every page check, the saved paths, `scripts/page_speed.py`, `pytest -m wheels` and CI on the three systems for the release PR.
2. **Claude-runs.** An upgrade from 0.24.1 beside a work account and an open page: doctor fails nothing that 0.24.1's doesn't, the page comes back in the new version, `--back` works, and 0.24.1 then runs beside the new files (`ui-machines.json`, a machine file with `page`, the hook with the net).
3. **Claude-runs.** README's commands in the new parts are run as written, on both systems where they differ.
4. **Claude-runs.** The sweep's and the reviews' findings, each with what became of it, in `evidence/release-25.md`.
5. **Claude-runs.** The Release run of the merge commit says "releasing 0.25.0" and is green; the wheel on PyPI holds the source's files.

## Done when

1 to 5.
