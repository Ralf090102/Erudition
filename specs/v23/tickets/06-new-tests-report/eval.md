# 06 new-tests-report: eval

## Checks

1. **Claude-runs. What is new:** in a small repo built by a test: a new function, a changed assertion, a new row in a decorator, a new row in a table that a decorator names, a moved function, a deleted one, an async one, one in a class, a file that doesn't parse. Each is judged as the prd says; the last is named in the report.
2. **Claude-runs. It finds a flaky test:** a draft pull request with a test that fails when another copy of it runs at the same moment (it leaves a file at a fixed place while it runs), one that always fails, and one that is sound. The third is in neither list, the second is under "Failed". The first is under "Failed under load", the pull request shows the warning, and the report's own check is green (Tests is red, for the second). Closed unmerged.
3. **Claude-runs.** Run on the new tests of two merged pull requests of v21 or v22: the time it takes, and what it names. Each test named is judged by hand: flaky or not.
4. **Claude-runs.** No new tests, one new test that was skipped, one that hangs, a script that raises, an install that fails, a base that isn't there, `main` with new tests the branch doesn't have: the text for each, and green.
5. **Claude-runs.** A test whose name and message hold `::error::`, a backtick, `|` and a link: nothing but plain text in the summary, and no workflow command runs.
6. **Claude-runs.** The five copies share no temp folder and no port: the new tests of a pull request that touches `test_ui_server.py` run in five copies without a clash of their own.
7. **Claude-runs.** `tests/test_release_workflow.py` passes with the new workflow in its list, and fails when the workflow asks for a right to write.

## Done when

1 to 7.
