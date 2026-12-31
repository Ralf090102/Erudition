# The merge test with 1200 notes, measured on 2026-12-31

`test_a_really_ended_merge_of_many_notes_loses_none` in `tests/test_sync_cut_off.py`.

**Answer: the objective isn't dropped.** The test is over 60 s on Windows and macOS, and on both it
is the slowest of its part. So the ticket's second branch holds: it uses 300 notes now instead of
1200, the smallest number of those tried that keeps its worth on all three systems (check 3).

## Check 2: the times

From CI: each test's `call` time in `shard.jsonl`, in the artifacts of the last ten runs of each
system in which the test ran (`gh run list`, `gh run download`). Seconds, for Python 3.11 / 3.15.
`–`: that part left no time (cancelled, or the run left the cell out). "Slowest of its part": of the
parts that hold a case of the test, in how many that case was the slowest test.

### Windows (`Tests`)

| run | started (UTC) | ref, commit | asked to end | killed | slowest of its part |
|---|---|---|---|---|---|
| 52888792538 | 12-31 02:46 | release/0.26.3, b48547c7 | 121 / 157 | 17 / 14 | 2 of 4 |
| 52887597206 (cancelled) | 12-31 02:36 | release/0.26.3, f9ea96e2 | – / 42 | – / 8 | 1 of 2 |
| 52886121248 | 12-31 02:25 | main, ab1a4a9c | – / 115 | – / 11 | 1 of 2 |
| 52884065711 | 12-31 02:09 | v24/close, 54e26491 | 138 / – | 9 / – | 1 of 2 |
| 52782217317 | 12-30 15:35 | release/0.26.2, aaabb24a | 165 / 159 | 8 / 9 | 2 of 4 |
| 52775518603 | 12-30 14:59 | main, 361d9261 | – / 60 | – / 10 | 1 of 2 |
| 52772853434 | 12-30 14:43 | v24/mac-after, c725a536 | 128 / – | 7 / – | 1 of 2 |
| 52770257270 | 12-30 14:29 | v24/mac-after, 7bf0d99c | 121 / – | 9 / – | 1 of 2 |
| 52767291153 | 12-30 14:12 | main, 04e0d3c7 | – / 110 | – / 12 | 1 of 2 |
| 52764900282 | 12-30 13:58 | v24/once, b35fe800 | 139 / – | 12 / – | 1 of 2 |

"asked to end": 42 to 165 s, median 125, over 60 s in 11 of 12 times, the slowest of its part in all
12. "killed": 7 to 17 s, never the slowest.

### Ubuntu (`Tests`)

| run | started (UTC) | ref, commit | asked to end | killed |
|---|---|---|---|---|
| 52888792538 | 12-31 02:46 | release/0.26.3, b48547c7 | 3 / 3 | 2 / 6 |
| 52887597206 (cancelled) | 12-31 02:36 | release/0.26.3, f9ea96e2 | 3 / – | 6 / – |
| 52884065711 | 12-31 02:09 | v24/close, 54e26491 | 8 / 11 | 11 / 15 |
| 52782217317 | 12-30 15:35 | release/0.26.2, aaabb24a | 8 / 11 | 8 / 16 |
| 52772853434 | 12-30 14:43 | v24/mac-after, c725a536 | 7 / 6 | 5 / 8 |
| 52770257270 | 12-30 14:29 | v24/mac-after, 7bf0d99c | 6 / 6 | 7 / 2 |
| 52764900282 | 12-30 13:58 | v24/once, b35fe800 | 14 / 6 | 9 / 7 |
| 52762685329 | 12-30 13:45 | v24/once, 3537a8cb | 3 / 7 | 5 / 2 |
| 52760562843 (failure) | 12-30 13:32 | v24/once, 3f910d43 | 5 / 7 | 4 / 14 |
| 52747360654 | 12-30 12:11 | main, ddc7afda | 12 / 12 | 10 / 12 |

2 to 16 s, never the slowest of its part.

### macOS (`Daily Mac`)

| run | started (UTC) | ref, commit | asked to end | killed | slowest of its part |
|---|---|---|---|---|---|
| 52891924803 | 12-31 03:11 | v0.26.3, c54ce292 | 93 / 63 | 131 / 103 | 4 of 4 |
| 52875904396 (cancelled) | 12-31 01:06 | main, dfa97533 | 85 / 86 | 118 / 145 | 4 of 4 |
| 52786435142 | 12-30 15:59 | v0.26.2, 5bfb124c | 97 / 149 | 133 / 145 | 4 of 4 |
| 52769381873 (cancelled) | 12-30 14:24 | main, 04e0d3c7 | 140 / 111 | 143 / 157 | 4 of 4 |
| 52717671769 | 12-30 09:05 | try/v23-mac-2, 8e34d3c6 | 201 / 136 | 141 / 121 | 4 of 4 |
| 52704993394 (failure) | 12-30 07:40 | try/v23-mac-2, 390393d4 | 107 / 160 | 137 / 137 | 4 of 4 |
| 52701877941 (cancelled) | 12-30 07:18 | try/v23-mac-2, b5dd2f34 | 71 / 92 | – / – | 2 of 2 |
| 52691977433 (failure) | 12-30 06:06 | main, ca2e3d2e | 109 / 96 | 105 / 93 | 4 of 4 |
| 52673320103 | 12-30 03:44 | main, c281cca0 | 84 / 147 | 100 / 114 | 4 of 4 |
| 52600224541 | 12-29 19:48 | main, c1760f4c | 99 / 86 | 86 / 129 | 4 of 4 |

63 to 201 s, every time over 60 s and the slowest of its part.

### At home, three runs, 1200 notes

`env -u CLAUDE_CONFIG_DIR uv run pytest "tests/test_sync_cut_off.py::test_a_really_ended_merge_of_many_notes_loses_none" -q -n 0 --durations=0 -p no:cacheprovider`,
on an Apple silicon Mac, **beside other work** (load 3 to 4):

| run | asked to end | killed | |
|---|---|---|---|
| 1 | 10.10 | 14.47 | 2 passed |
| 2 | 12.03 | 14.64 | 2 passed |
| 3 | 9.34 | 13.44 | 2 passed |

## Check 3: fewer notes

### Run on this Mac (not CI's Intel Mac)

The test with 75 notes, three times alone (load about 5): 1.3 to 3.0 s a case, each time `2 passed`.
The whole file with `-n 2`: `24 passed in 24.26s`. `ruff check`: `All checks passed!`

20 runs for each number of notes, as it is and with `undo_cut_off_merge` replaced by one that does
nothing, each case counted by a pytest plugin (the same counting as in the job below):

| notes | runs with a cut-off merge | merges cut off in a run | failed as it is | failed without the undoing |
|---|---|---|---|---|
| 50 | 20 of 20 | 2 to 4 | 0 | **14 of 20**, both cases: too few notes |
| 75 | 20 of 20 | 2 to 5 | 0 | 20 of 20, both cases |
| 100 | 20 of 20 | 2 to 5 | 0 | 20 of 20, both cases |
| 150 | 20 of 20 | 2 to 7 | 0 | 20 of 20, both cases |

With 50 a cut-off merge had not always written a file yet (`runs_half_written` 14 of 20), so the
test without the undoing passed. What is red with 75 and no undoing, at the test's
`(_head(a), git status --porcelain) == (base, "")`:

```
E           AssertionError: assert ('b081783bebb.../38/n38.md\n') == ('b081783bebb...e99279fb', '')
E             At index 1 diff: ' M Big/0/n0.md\n M Big/0/n50.md\n M Big/1/n1.md\n M Big/1/n51.md\n M Big/10/n10.md\n ...
```

So 75 looked like enough here. It isn't, as the next table shows.

### Run on CI's three systems

One job on a branch that is never merged ([run 52904086484](https://github.com/Ralf090102/Erudition/actions/runs/52904086484)),
20 runs for each number of notes, with the same counting as above, for each of the test's two cases
("asked to end" / "killed"). "Cut off": runs in which at least one merge was ended. "Without the
undoing": runs that failed with `undo_cut_off_merge` taken out, which is what the test is there for.
No run failed as the test is.

| | notes | cut off | without the undoing, failed | the slowest call |
|---|---|---|---|---|
| Linux | 75 | 20 / 20 | **1 / 1** | 1 s |
| | 100 | 20 / 20 | **0 / 0** | 1 s |
| | 150 | 20 / 20 | **0 / 0** | 1 s |
| | **300** | 20 / 20 | 20 / 20 | 2 s |
| macOS (Intel) | 75 | 20 / 20 | 20 / 20 | 21 s |
| | 100 | 20 / 20 | 20 / 20 | 12 s |
| | 150 | 20 / 20 | 20 / 20 | 19 s |
| | **300** | 20 / 20 | 20 / 20 | 44 s |
| Windows | 75 | **10** / 20 | **12** / 20 | 9 s |
| | 100 | **18** / 20 | **1** / 18 | 13 s |
| | 150 | **15** / 20 | 19 / 20 | 12 s |
| | **300** | 20 / 20 | 20 / 20 | 28 s |
| | 1200, today | 20 / 20 | not tried | 105 s |

- With 150 notes or fewer a merge on Linux is ended before it has written a file, so there is nothing
  to undo, and the test is green with and without it.
- With 300, Windows cuts a merge off in as many runs as with 1200 today.
- "killed" on Windows does cut its merges off: 15 to 18 in each run with 300.

## Check 4: the project's note

Both objectives have their result there since 2026-12-31: the look at the platform with its next day, and this test with its numbers.
