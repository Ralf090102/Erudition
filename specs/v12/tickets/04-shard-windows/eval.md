# 04 shard-windows: eval

- **Claude-runs (the condition):** the Windows `test` job medians from 03's runs pasted; the ticket either stops here as `not needed` or continues.
- **Claude-runs (local fit):** both shards under `-n 4 --dist loadgroup` locally, their report logs passing the union check, with the pytest and plugin versions recorded.
- **Claude-runs (union check, test-first):** `tests/test_shard_union.py` runs `scripts/shard_union.py` on fixture ID lists: complete union → exit 0; one ID missing → exit 1 naming it; one ID in two shards → exit 1 naming it; an empty shard → exit 1.
- **Claude-runs (broken variant on the real thing):** a throwaway commit on the PR that drops `shard: 2` for one Windows cell: `Tests summary` fails, naming the missing IDs. Reverted in the next commit.
- **Claude-runs:** the PR's Tests run via the jobs API: every job green, each Windows shard under 5 minutes (median of 3 runs), `Tests summary` printing equal counts per cell, total job count under 20.

Done when the PR merges through the merge gate with every job green, or when the condition is not met and the board says `not needed` with the medians.
