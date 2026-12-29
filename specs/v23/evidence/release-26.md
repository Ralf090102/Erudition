# v23/14: 0.26.0 before its release

On the Mac this is built on (macOS, Python 3.15) and on GitHub's machines, 2026-12-29 and 30. The times of runs are UTC.

## The checks

| Check | Result |
|---|---|
| 1: the README's new sentences on starts, Stops and what comes in behind them | tried on an installed build of the release, each as a program of its own: 10 of 10 hold. On 0.25.0 eight of them don't, as they shouldn't. The paragraph on quiet pages is held by the 22 checks of `quiet.py` and was read against the code by a fresh reader |
| 2: the bug sweep over 03 to 13 | six findings, five fixed with a test that failed before, one declined with its reason ([plan](../plan.md), Amendments). It ran before 12's pull request, so its cures are part of that one; two fresh readers of the cures |
| 3: every test on the Mac | 18,814 pass, 194 skipped, none fails (two halves, 17 and 21 minutes, two workers each) |
| 3: every page check on the Mac | 628 run on 376f873a (two halves of 24 and 33 minutes at the same time), one failed: a check that rested on luck, below. With its cure it passes 14 times of 14, 6 of them in the order that it failed in |
| 3: `pytest -m speed -n 0` on the Mac | 383 pass, one misses, on a Mac in use: `test_a_long_run_of_anything_is_judged_within_a_second[git clean -{}1]`, 1.608 s where 1.176 is the limit. Alone it missed twice in three runs. The code isn't slower: with the machine's own pace taken beside each command, 0.26.0's slowest took 1.22 and 1.25 s and 0.25.0's 1.39 and 1.22. The pace itself went from 41 to 83 ms a pass meanwhile, and the limit is taken from one look at the beginning. Repeated on the quiet Mac, 2026-12-30 at 02:11, load 2.0: 384 pass, none misses |
| 3: `Daily Mac` on `main` | the first full run, on 74d368ee, was red in two of 12 parts, both faults of tests; cured in #231 (below). The second, on 376f873a, is green: [52504143755](https://github.com/Ralf090102/Erudition/actions/runs/52504143755). GitHub lost the Macs of two parts (3.11, 1 and 4): ended `cancelled` after 35 minutes, the step without a result, no log. Those two alone were started again and passed in 14 and 15 minutes; a test that hangs would have been ended after five, by name. Played on the Mac here with Python 3.11 meanwhile, both parts pass as well (3,138 and 3,140 tests) |
| 3: `Stalls` on `main` | [52479787114](https://github.com/Ralf090102/Erudition/actions/runs/52479787114) on 74d368ee: green |
| 3: `Speed` on `main` | [52504135193](https://github.com/Ralf090102/Erudition/actions/runs/52504135193) on 376f873a: green, and no test missed its limit even once. Linux 384 pass; Windows 378 pass, 6 skipped. It is the first to measure the two new tests of the guard's time |
| the speed targets on the quiet Mac | `git-guard`, `prompt`, the starts and a work account's Stop hold. Two miss by a few points, on the Mac only: the owner's own Stop (78 and 80% where 75 is the most, with the remote on the same disk; 71% with a slow one) and the page's quiet tabs (40 to 44% where 40, 27 to 28% where 25) ([Stop](stop.md), [tabs](quiet-tabs.md)). Told to the owner before the release: PENDING-OWNER |
| 4: `pytest -m wheels tests/test_versions.py` | 12 pass, one skipped: 0.25.0 as it is on PyPI upgrades to this build beside an account that it set up, and a move goes forward, back and forward again |

## What the runs before the release found

None of it was a fault that 0.26.0 brings, but one: the first row.

| Found by | What | What became of it |
|---|---|---|
| the report on new tests, read late | a program killed before it wrote its name into its lock: the next session's start left its fetch to that program, and nobody fetched | fixed (#230), with 345 repeats under load after it |
| the full macOS run | a test's cleanup that could leave a page server behind when something made the vault's folder again | fixed (#231). Behind it stands what 0.25.0 does too: a vault that is moved while a session is open is made again at its old place, and that session's notes go there with "Written". In the backlog, with both causes |
| the full macOS run | tests of the guard's answer that hung on how fast the machine is: its 0.6 seconds were over on an Intel Mac before the search of a commit for tokens was | fixed for all of them (#231). What they had shown in passing, that everyday commands are judged in time, is held by two new speed tests |
| #231's own checks | a saved walk that hung on how fast the machine is | fixed in the walks' clock (#231) |
| the round of page checks for #229 | one check of 628 measured the time between two questions from outside | fixed (#229): it takes the browser's own times |
| a macOS run by hand | a test of the walks that failed whenever it ran alone | fixed (#229) |
| the round of page checks for the release | "turning off the unused means the servers that are shown" waited for a change of the thread's document after a line in the Log, which isn't in that document. It changed only since the sync that a page begins as it opens mostly ended just then | the check has the page load again what it follows. With the sync ended before, the old form fails 3 times of 3. None of the other 36 places that write such a line waits for something without the Log |
