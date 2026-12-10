# 03 ci-flakes: eval

- **Claude-runs (1):** `tests/test_ci_flakes.py` runs a subprocess `git` in a throwaway repo and asserts that `maintenance.auto` reads `false` and `gc.auto` reads `0`. Show the test failing once with the fixture disabled.
- **Claude-runs (2):** monkeypatch the search to sleep past the old threshold. The fixed test still passes, and the unfixed test fails under the same sleep. Paste both.
- **Claude-runs (3):** either a regression test that fails before the product fix and passes after, with both outputs pasted, or the backlog entry updated with what was tried and found. Then `tests/test_stress.py` five times in a row on this machine; paste the pass count.
- **Claude-runs:** full suite, ruff, mypy.
- **Claude-runs (08 / PR):** the `v7/build` PR's CI is green on all six OS × Python jobs on its first run, or every red job is a known infrastructure failure, named.

**Done when:** 1 and 2 are fixed with tests, 3 is fixed or written up, and the change is merged into `v7/build`.
