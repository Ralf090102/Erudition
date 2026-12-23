# 09 versions: eval

## Checks

1. **Claude-runs, on all three systems in CI.** Two built wheels of different versions, a scratch home: install, upgrade, back, forward; at each step a hook, the MCP handshake and `--version` through the launcher.
2. **Claude-runs, Windows and macOS in CI.** A running MCP server of the old version answers before, during and after the switch; its folder isn't deleted while it runs and is gone after the next upgrade.
3. **Claude-runs.** Killed after each step (every step has a point where the test stops it), then run again: a whole version and a working `erudition` each time.
4. **Claude-runs.** Each check of rule 4 made to fail in turn: `current` unchanged byte for byte, the new folder gone, exit 1, the check named.
5. **Claude-runs.** 500 launches while `current` is switched 100 times: no failure, each output one of the two versions.
6. **Claude-runs.** Held back: the session start's line, a newer pin that lifts it, `upgrade` that lifts it.
7. **Claude-runs.** The launcher's cost on this Mac and on the Windows machine, median of 30, within rule 2.
8. **Claude-runs, live on the Mac.** The first move on a copy of the real uv tool folder, then on the real one at 12; `git-guard`, a session and the page work after it.

## Done when

1 to 8 pass, 1 to 6 shown failing first.
