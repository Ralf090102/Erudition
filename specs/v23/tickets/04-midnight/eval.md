# 04 midnight: eval

## Checks

1. **Claude-runs. Before:** `test_hooks_scope.py` and `test_server_scope.py` with a `TZ` in which midnight comes a few seconds after the start fail. **After:** the same command passes, three times.
2. **Claude-runs.** The whole suite passes on the Mac, and in CI on Linux and Windows. A test in `tests/test_ci_flakes.py` reads the local time and the offset in the worker, in a started Python and in a commit that git makes: the same offset in all, on Linux, Windows (with workers and without) and the Mac.
3. **Claude-runs.** Two workers of one run report the same zone, also when the run starts a second before 20:00 UTC, where the zone changes.
4. **Claude-runs.** Started with `TZ=UTC`, `Asia/Manila`, `America/Los_Angeles` and `Pacific/Kiritimati`: the same tests pass.
5. **Claude-runs.** A search for tests that read a calendar day in UTC when they are loaded; each one found is listed with why it can't cross, or cured.
6. **Claude-runs.** The list of rule 6 with, for each, the line that makes it fail when it is taken out of Erudition.

## Done when

1 to 6.
