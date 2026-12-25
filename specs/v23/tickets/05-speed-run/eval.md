# 05 speed-run: eval

## Checks

1. **Claude-runs.** The IDs of an ordinary run and of `-m speed` together are the IDs from before plus the parts that were split off; none is in both. The list of marked tests, each with "target" or "hostile", is in the pull request.
2. **Claude-runs.** Of each split test: with its answer broken on purpose, the part in the ordinary run fails.
3. **Claude-runs. A slower build is caught:** a reader made to go back over its text (quadratic) and a second added to Home make `Speed` red on a draft pull request from a `release/…` branch that is closed unmerged. The same change on an ordinary branch leaves `Speed` green within a minute of its start. With only the Windows job red, `Speed` is red, not skipped.
4. **Claude-runs.** On `main` after the merge: `Speed` runs and takes under 20 minutes on each system.
5. **Claude-runs.** A test of `release_check.py`'s facts: a red `Speed` on the commit doesn't change what Release decides.
6. **Claude-runs.** After the setting is made: `gh api …/branches/main/protection` lists `Speed`, and an ordinary pull request and one of Dependabot's can be merged.
7. **Claude-runs.** The rule fails for a test without the marker that has `pace.passes(…) < 5`, for one that has `time.monotonic() - begun < 2`, and for one whose helper measures; it passes for a timeout that is on the list.
8. **Claude-runs.** The time of Tests' shards before and after, from the shard logs: about 16% less on Linux and 8% on Windows was expected.
9. **Claude-runs.** `pytest -m speed -n 0` on the Mac passes three times in a row.
10. **Claude-runs.** The messages of the two misses of check 3 are quoted: rule 5 holds for each.
11. **Claude-runs.** A test that misses once and then doesn't leaves `Speed` green with all its times in the summary; one that misses three times makes it red.

## Edge cases

A Dependabot pull request; a pull request whose base isn't `main` (no run, as with Tests); a release pull request with a new commit while `Speed` runs (the older run ends).

## Done when

1 to 11.
