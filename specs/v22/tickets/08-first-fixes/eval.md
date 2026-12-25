# 08 first-fixes: eval

## Checks

1. **Claude-runs, on the PC:** kill and start 20 times: the slowest under 1.5 s, with the times before the change beside them; 20 starts at once leave one server.
2. **Claude-runs.** The version at 1280, 900, 560 and 400 px, also "0.25.10".
3. **Claude-runs.** A project's document holds each objective's text once; ticks, unticks, edits and a line changed by another program end as they did (the recorded cases of `tests/test_project.py` and the page checks); the size before and after.
4. **Claude-runs.** Rule 5's count, by day, from the hooks' records on both machines.
5. **Claude-runs.** For each entry of rule 6: the test that failed first and its output, and the entry's line in `backlog-list.md` says "fixed".
6. **Claude-runs.** On the merged tree: `pytest -q -n auto`, `scripts/ui_check.py`, the saved paths of 03, and the pytest run on the PC for whatever touches Windows.

## Done when

1 to 6.
