# 26 move-and-back: eval

## Checks

1. **Claude-runs, on Windows and Linux in CI and on this Mac.** From a uv tool install of a built wheel: the move with the same version and with a newer one; then back, forward; at each step a hook, the MCP handshake and `--version` through the `erudition` on the PATH. Each with an MCP server of the uv tool's version running: on Windows new starts get the new version through the bridge, and the launcher is in place after the next upgrade once that server has ended. The same move through `uvx`. 200 starts during the move: none fails.
2. **Claude-runs.** Killed after each step, then run again: a working `erudition` each time.
3. **Claude-runs.** Held: the session start's and doctor's line; a newer pin lifts it, the same pin doesn't, `erudition upgrade` lifts it.
4. **Claude-runs.** `--back` with no version before, and with its folder deleted. After `uv tool install --force` of another version: doctor warns, `erudition upgrade` puts the launcher back. uv's cache still holds the file it held before the bridge, byte for byte.
5. **Claude-runs, live on the Mac.** The move on a copy of the real uv tool folder. The real one follows at 12.

## Done when

1 to 5 pass, 1 to 4 shown failing first.
