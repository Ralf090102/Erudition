# 14 release-26: eval

## Checks

1. **Claude-runs.** Each new sentence of the README is tried on a version built from the branch.
2. **Claude-runs.** The sweep's findings, each fixed with a test that failed before, or declined with the reason.
3. **Claude-runs.** The Mac's three runs of rule 4, green, with their last lines; and the last full `Daily Mac` and `Stalls` on `main`, by their links, with each red judged as rule 4 says.
4. **Claude-runs.** `pytest -m wheels tests/test_versions.py`: 0.25.0 upgrades to it, and `--back` returns.
5. **Claude-runs.** The Release run for the merge says "releasing 0.26.0" and is green; PyPI has it; the pin says 0.26.0.

## Done when

1 to 5.
