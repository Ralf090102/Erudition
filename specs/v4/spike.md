# v4 race spike (ticket 01), 2026-12-06

Throwaway harness `tests/spike/spike.py` (deleted after this write-up), Windows 11, Python 3.13, git for Windows. Each run builds a fresh temp vault (note interface, git sync, a bare remote). 20 runs per cell.

- **lost-update:** worker A calls `server.str_replace_in_note` 20 times on today's Daily (each inserts a line `a<i>`), worker B calls `server.append_log_line` 20 times on the same Daily (`b<i>`). A run fails when any `a<i>` or `b<i>` line is missing at the end.
- **index-lock:** for 3 s, an obsidian-git stand-in loops `git add -A` + `git commit` while `git_utils.sync_at_stop` loops over a fresh change each time. A run fails when `sync_at_stop` returns any warning other than a push failure.

| Race | Mode | Reproduced | Failed / runs | Runtime per run |
|---|---|---|---|---|
| lost-update | threads (one process) | y | 5 / 20 | 1.06 s |
| lost-update | processes | y | 2 / 20 | 1.79 s |
| index-lock | threads (Stop in-process, git loop in a thread) | y | 20 / 20 | 3.88 s |
| index-lock | processes | y | 20 / 20 | 4.03 s |

## Output

`python tests/spike/spike.py lost-update threads 20`
```
run 3: FAIL lost a=[] b=[0]
run 7: FAIL lost a=[] b=[0]
run 11: FAIL lost a=[] b=[0]
run 13: FAIL lost a=[] b=[0]
run 16: FAIL lost a=[] b=[0]
lost-update x threads: 5/20 failed, mean 1.06s/run
```

`python tests/spike/spike.py lost-update processes 20`
```
run 6: FAIL lost a=[12] b=[] replace: No match found for the given string in Daily/2026-12/2026-12-05.md.
run 18: FAIL lost a=[] b=[0]
lost-update x processes: 2/20 failed, mean 1.79s/run
```

The process run 6 line shows a second failure class: `str_replace_in_note` read the Daily while `append_log_line` was rewriting it in place (truncate, then write) and found no marker in a torn read. 02's lock serialises the two writers; an unlocked reader (`read_note`) can still see a torn file, which is 03's reader invariant and 08's trigger.

`python tests/spike/spike.py index-lock threads 20` / `processes 20` (tallies over the 20 runs' output)
```
threads:   nothing-to-commit runs 20, ref-lock runs 3, index.lock runs 1, add-failed runs 0
index-lock x threads: 20/20 failed, mean 3.88s/run
processes: nothing-to-commit runs 20, ref-lock runs 4, index.lock runs 1, add-failed runs 0
index-lock x processes: 20/20 failed, mean 4.03s/run
run 0: FAIL ⚠️ git commit failed: On branch main; ⚠️ git commit failed: fatal: cannot lock ref 'HEAD': is at db7f16be… but expected 98041b9a…
run 2: FAIL ⚠️ git commit failed: On branch main
```

The Stop race is three races, not one:
1. **nothing to commit (every run):** obsidian-git commits what Stop just staged between Stop's `diff --cached` check and its `commit`. `git commit` exits 1 with "nothing to commit" on stdout, and `sync_at_stop` reports `⚠️ git commit failed: On branch main`. The changes are committed (by the other process), so the warning is false.
2. **HEAD ref lock (3–4 runs in 20):** two commits race on `HEAD`; `fatal: cannot lock ref 'HEAD'` is not an `index.lock` message, so `_git_retrying_lock` doesn't retry it.
3. **index.lock past the retries (1 run in 20):** a git process that commits back to back can hold `index.lock` through all 3 retries at 0.5 s.

The stand-in commits continuously, far harder than obsidian-git's once a minute, so all three are rare in real use; 1 and 2 are certain under 04's competing git process.

## Recommendation for 03 and 04

- **03 (model test): threads in one process**, with the interleaving forced by a monkeypatched pause inside each writer's read-modify-write. Natural interleaving reproduces the lost update in only 10–25% of runs, too weak for Hypothesis to shrink against; the forced pause makes it deterministic. Threads reproduce the same lost update as processes, so the model loses nothing.
- **04 (stress test): real processes and real git, unchanged.** Its competing git process will hit races 1 and 2 on every run, so its "no git add or commit failure warning" assertion fails on today's `sync_at_stop`. That needs a decision before 04 is built (see `plan.md` Amendments).
