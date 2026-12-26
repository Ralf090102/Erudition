# 09 one-look: eval

## Checks

1. **Claude-runs.** Eighteen askers with eighteen threads, a clock the test holds, a transcript of each growing at every step for 20 seconds: the server's walks are at most 20 divided by `look_lively`, and don't grow with the number of askers (6, 18 and 36 give the same). On today's code this test fails.
2. **Claude-runs.** Between the shared look and the build, a work account's transcript is swapped for a link to one of the personal account; and the same with its folder, with an attachment that a thread names, and with a file of a repo that moved. The work account gets none of the text, in the first answer and in all later ones. The test stops the build at that point, so that it doesn't depend on luck. With rule 2's check taken out, each of the four fails.
3. **Claude-runs.** The same swaps during the reading of the second and third document built on one look.
4. **Claude-runs.** `tests/test_changes.py`, `tests/test_canary_v6.py` and `tests/test_ui_routes.py` pass with no test changed or removed; a test that counts walks may get a lower number, and the pull request names it.
5. **Claude-runs.** `scripts/tabs_replay.py --tabs 18` before and after, in turns, three times each, on the Mac: at most 55% of before (a first try gave 49%, without rule 2's check).
6. **Claude-runs.** `scripts/page_speed.py` meets its four targets on the real server, and `tests/test_page_speed.py` on a built one.
7. **Claude-runs.** A speed test (marker `speed`): the walks and the processor time of 18 askers against 1, so that a later change which brings back a walk for each fails.
8. **Claude-runs.** A fresh reader looks only for a way that an account sees what it doesn't today; what they find is played before it is judged.

## Edge cases

A file that can't be opened for a moment; an account whose rights change between look and build; two loads and a question at once; a build that fails; midnight; a clock that jumps (sleep).

## Done when

1 to 8.
