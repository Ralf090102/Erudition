# 12 release-22: eval

## Checks

1. **Claude-runs.** 1 to 3 of 06's, for 0.22.0.
2. **Claude-runs, in the personal-account thread.** On the Mac: the first move, `erudition upgrade --back` and forward again with a session open; doctor green for both accounts; `git-guard` still blocks what it blocked.
3. **Claude-runs, both accounts.** The work account pins a published version and is refused for one that isn't; after a push the other machine's session start says the new pin.
4. **Claude-runs, by an agent on Windows.** Doctor green for both accounts there; `erudition upgrade --check` with sessions open doesn't refuse.

## Done when

1 to 4 pass.
