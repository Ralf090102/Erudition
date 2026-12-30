# 06 release-26-2: eval

## Checks

1. **Claude-runs.** From the last push to the release pull request to PyPI: 25 minutes as the middle value to expect, 30 at most, with no other run of this account going on. The time from its opening and the reviewer's time stand beside it.
2. **Claude-runs.** Every test ran exactly once in each of the four cells (Windows and Linux, both Pythons) for the released tree, told from the runs' own lists.
3. **Claude-runs.** An upgrade from 0.26.1 on PyPI to this one and back, beside an account that 0.26.1 set up (`pytest -m wheels`).
4. **Claude-runs, about an hour later.** The macOS run started by itself on the released commit, and its end was read by the thread's task.
5. **User-checks.** Install on both machines; the page opens, and "Paired machines" says the right day.

## Done when

1 to 4 are written down, and the user has said "installed".
