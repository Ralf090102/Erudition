# 01 measure-windows: eval

- **Claude-runs:** `gh run view <id> --json jobs` for the Measure run on the draft PR: every job listed with its duration; each pytest summary line (`N passed, M skipped in Xs`) pasted into `evidence/measure.md`.
- **Claude-runs:** the `serial` job's `--durations=50` table is in `evidence/measure.md`, and the four D8 files' tests are marked in it.
- **Claude-runs:** the flake list is either "none in 5 + 3 + 3 + 1 xdist runs" or each failure's node ID and message.
- **Claude-runs:** the D5 verdict line for TEMP-on-D and for Dev Drive, with the two medians it compares.
- **Claude-runs:** `gh pr view <n> --json state` → `CLOSED`, `git ls-remote origin v12/measure` → empty.

Edge cases checked: a failed Dev Drive setup is recorded, not retried.

Done when `evidence/measure.md` holds all five items above and the draft PR is closed with its branch deleted.
