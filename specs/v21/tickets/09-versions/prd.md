# 09 versions

Each version in a folder of its own and one small launcher (the user's decision of 2026-12-21). Rules 2 to 5 are amended from 07 before the build. Until 26 a uv tool install upgrades as today; this is used where the folders are.

## Behaviour

1. **Where.** `~/.local/share/erudition/` on macOS and Linux, `%LOCALAPPDATA%\erudition\` on Windows: `versions/<x.y.z>/`, `current` (one line, the version), `state.json`. `ERUDITION_HOME` moves it, for tests.
   - `state.json`: `{"result": "installed" | "failed" | "back" | "installing", "from", "to", "check": <the one that failed> | null, "at", "previous": <the version in use before> | null, "held": <version> | null}`, replaced by rename. 26 and 10 read and write these fields and no others.
2. **The launcher** is the `erudition` on the PATH. It reads `current` and runs that version's `erudition` with the same arguments, input, output and exit code. It is installed once and changes only when its own form does. A `current` that is missing, empty or names no whole version: the newest whole one, with a line on stderr. It adds at most 40 ms on the Mac and 80 ms on Windows.
3. **`erudition upgrade`**: the target as in 08 → who published it → installed into `versions/.<x>-<random>` and renamed when whole → **checked** → `current` replaced by rename → the page's server stopped and started (01), with the new version's own program: `launch.launch_server` uses the interpreter it runs in, which here is the old version's.
4. **The check**, with the new version's own program: `--version` says it; its MCP server answers `initialize` and lists its tools; `doctor --json` for each account here fails nothing that the old version's didn't, the version line aside. At most 120 s. A check that fails leaves `current` as it was, deletes the new folder and says which check it was, exit 1.
5. **Nothing has to be closed.** Running sessions keep their version until they end; the next one gets the new. This holds on Windows too, where `upgrade` no longer refuses because of running copies.
6. **Kept:** the current version and the two before it. Older ones are deleted at the end of an upgrade, but for one that a process still runs from: looked for before deleting, since macOS and Linux would delete it under a live session. It goes the next time. When it can't be told, it stays.
7. A source install, an editable one or `uvx` stays outside all this and is told so, as today.
8. Killed at any step and run again, it ends in a whole old or a whole new version; two runs at once: the second waits 10 s, then says one is running.

## Non-goals

Going back and the move from a uv tool install (26); installing from a hook or without a person; other packages; a GUI installer; Linux beyond CI.

## Files

**May touch:** `erudition/upgrade.py`, `erudition/versions.py` (new), `erudition/launcher/` (new, if 07 says so), `erudition/doctor.py` (install lines), `erudition/bootstrap.py` (only if the program's path is written anywhere), `erudition/launch.py`, `pyproject.toml`, `tests/test_upgrade.py`, `tests/test_versions.py` (new), `tests/test_doctor*.py`, `scripts/release_check.py` (the wheel's smoke), `.github/workflows/tests.yml` (one job that upgrades between two built wheels on each system).
**Must not touch:** `ui.py`, `sessions.py`, `pins.py`.

## Depends on

07, 08.
