# v12/05 smoke: evidence

PR #104 (`v12/close`, head `0fae1ba`), Tests run [49236397970](https://github.com/Ralf090102/Erudition/actions/runs/49236397970), attempts 1–5 read from `GET /repos/{owner}/{repo}/actions/runs/{id}/attempts/{n}` and its `/jobs` (wall clock `run_started_at` → `updated_at`). `main`'s push run for #103's merge (`7dec481`), the first with shards and `Tests summary`: [49236136539](https://github.com/Ralf090102/Erudition/actions/runs/49236136539) success.

## The five attempts

| Attempt | Result | PR wall clock | Slowest job |
|---|---|---|---|
| 1 | success | 3 m 22 s | test (macos-latest, 3.11) 3 m 09 s |
| 2 | success | 3 m 59 s | test (windows-latest, 3.13, 1) 3 m 45 s |
| 3 | success | 4 m 10 s | test (windows-latest, 3.11, 1) 3 m 57 s |
| 4 | success | 4 m 03 s | test (windows-latest, 3.13, 1) 3 m 49 s |
| 5 | success | 4 m 02 s | test (windows-latest, 3.13, 1) 3 m 49 s |
| **Median** | 5 of 5 green | **4 m 02 s** | **3 m 49 s** |

Baseline before v12 (`main` run 49195687682): PR wall clock ~14 m 45 s, slowest job test (windows-latest, 3.11) 14 m 44 s.

## Counts (identical in all five attempts)

| Cell | Collected | Ran (items) | Passed / skipped | Baseline passed / skipped (+7 tests added in v12) |
|---|---|---|---|---|
| windows 3.11, 3.13 | 2049 | shard 1: 1024, shard 2: 1025 | 1011/13 + 1013/12 = 2024/25 | 2017/25 → 2024/25 |
| macos 3.11, 3.13 | 2049 | 2049 | 2041/8 | 2034/8 → 2041/8 |
| ubuntu 3.11, 3.13 | 2049 | 2049 | 2034/15 | 2027/15 → 2034/15 |

The 7 added tests: `test_decide_log_waits_out_a_project_note_mid_replace` (#101) and the 6 in `tests/test_shard_union.py` (#103). `Tests summary`, every attempt: windows 3.11 and 3.13 each `2049 collected, 2049 ran (1024 + 1025 in 2 shards)`.

## Pass conditions (05 step 3)

- Median PR wall clock 4 m 02 s ≤ 5 min: **pass**.
- Median slowest job 3 m 49 s ≤ 5 min: **pass**.
- Every test cell's passed and skipped counts equal its own collection and the baseline plus the 7 named tests: **pass**.
- 0 red of 5: **pass**.

## After the merge (05 step 5)

Recorded on the board once #104 merges: `main`'s push run for the merge is `success`, not cancelled; its Release run's `decide` says `none`; no new tag or PyPI version; `__version__` still 0.12.0.
