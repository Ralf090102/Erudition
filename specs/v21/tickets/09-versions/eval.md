# 09 versions: eval

## Checks

1. **Claude-runs, on Windows and Linux in CI, on this Mac by hand and on macOS in the release PR's run.** Two built wheels of different versions, a scratch home: install, upgrade, upgrade again; at each step a hook, the MCP handshake and `--version` through the launcher, started without a shell and from each shell of the system; on Windows with 200 KB of input, exit codes 0, 1 and 2, and a killed parent that leaves no child.
2. **Claude-runs, on Windows in CI and on this Mac.** A running MCP server of the old version answers before, during and after the switch; its folder isn't deleted while it runs and is gone after the next upgrade.
3. **Claude-runs.** Killed after each step (every step has a point where the test stops it), then run again: a whole version and a working `erudition` each time. Then also run with `--check`, with another version that fails, and with a target above the pin: no ✅ of a version nobody compared.
4. **Claude-runs.** Each check of rule 4 made to fail in turn: `current` unchanged byte for byte, the new folder gone, exit 1, the check named.
5. **Claude-runs.** 500 launches while `current` is switched 100 times: no failure, each output one of the two versions; on Windows shown failing without the second try. `current` missing, empty, cut short, with a byte order mark, a path, a folder: the newest whole version. No version at all: 127, and 2 for a work account's git-guard.
6. **Claude-runs.** A page's server of the old version was running: after the upgrade `/api/hello` gives the new one, at the same address. A broken variant that starts it with the running interpreter fails it.
7. **Claude-runs.** The launcher's cost on this Mac and on the Windows machine, median of 30, within rule 2.
8. **Claude-runs.** With a real uv: an index and a cache that offer another build of the judged version (`-1-`, `-cp3xx-`, the same name with one file more): never installed, never run. A broken variant that compares one way only fails it.
9. **Claude-runs, on Windows.** A file of the old and of the new version held for 0.5 s, with and without sharing, at each rename and delete; the install reached through a junction and by a short name, with a session running from it.

## Done when

1 to 9 pass, 1 to 6, 8 and 9 shown failing first.
