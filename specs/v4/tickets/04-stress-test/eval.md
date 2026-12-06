# 04 stress-test: eval

- **Claude-runs:** 5 consecutive local passes on Windows (paste timings).
- **Claude-runs (bites):** on a scratch copy with `_git_retrying_lock` reduced to one attempt, or 02's lock removed, the test fails (paste). Revert.
- **Claude-runs:** CI green on Windows, macOS and Linux (`gh run view`).

**Done when:** the test is green on all three OSes and fails on each scratch break.
