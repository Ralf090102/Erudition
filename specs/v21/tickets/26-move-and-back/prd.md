# 26 move-and-back

A machine moves from a uv tool install to 09's folders in one upgrade, with sessions open, and can go back to the version before. Settled by 07: [evidence/install.md](../../evidence/install.md).

## Behaviour

1. **The first move.** Any run of `erudition upgrade` by a version that has this moves a uv tool install, also when the version asked for is the one installed: that version is installed under `versions/` and checked, `current` is written, and last the launcher takes the place of uv's program. Nothing has to be closed. A failure at any step leaves the uv tool install working and says so.
   - **Also through `uvx`:** `uvx --from erudition-mcp==<x> erudition upgrade` makes the move for the machine's uv tool install. So a machine with an older version needs no upgrade the old way.
   - **macOS and Linux:** the launcher is renamed over uv's link.
   - **Windows, the order** (changed 2026-12-24, after the first review and a run on Windows). uv's program is never renamed away, so there is an `erudition` at each moment, whatever ends the run. 1. `os.replace` of the launcher onto it, for up to 2 s. 2. Refused, as for a program that runs: that program gets a second name (`os.link`) and the replace is tried for up to 2 s again; the second name is deleted if that fails too, else by the next upgrade after the last session that runs from it. 3. Refused again, as for a program that an MCP session reads, or on a disk without hard links: the bridge. Accepted: a start that is under way at the very moment of the one swap can end with exit 1 (14 of 1,966 starts beside swaps without a pause).
   - **Windows, the bridge:** `erudition/cli.py` in the old tool's folder is replaced, by rename since the file is a hard link into uv's cache, by one that runs the version in `current` and, without one, does what the old file did. New starts get the version in `current` from then on. Each later upgrade tries again to put the launcher in its place.
   - **✅ only while `erudition` runs the new version.** When something else took the program away meanwhile, the run fails and names the way out: `uvx --from erudition-mcp==<x> erudition upgrade`.
   - **What uv still holds:** said in one line, with the command that deletes the old tool's folder. When it is safe: the run has said that the launcher is in place (this line is said only then), and every session that was open at that moment has ended. That the sessions from before the move have ended isn't enough: on Windows the ones started through the bridge run from that folder as well. `uv tool uninstall` is never named: it would delete the launcher.
   - **uv put its own program back** (`uv tool install`, `uv tool upgrade --all`): `erudition upgrade` puts the launcher back, and doctor warns while `versions/` is there and the `erudition` on the PATH is neither the launcher nor the bridge.
2. **`erudition upgrade --back`** switches to `state.json`'s `previous`, without the network, after 09's check. Without one, or when its folder is gone: said, exit 1. It reads `previous` only after 09's tidying: while the result is `installing`, the version named there can be one that is deleted already (09's run on Windows).
3. **Held.** The version gone back from is `held`. The session start and doctor then say "0.23.0 is held back on this machine" in place of asking for it. It ends with a pin newer than the held one, or an `erudition upgrade` run without `--back`.
4. `--back` twice goes forward again: the two versions change places, and the one left is held.
5. Killed at any step and run again, it ends in a working `erudition`: the uv tool's, the bridge's or the launcher's.
6. (Added 2026-12-24, from 09's second round.) **`current` can't be read** (Windows, held by another program for longer than the launcher tries): the launcher falls back to the newest whole version, and not to one that `state.json` calls `held`. An upgrade that can't read `current` writes nothing into it and says so.
7. (Added 2026-12-24, after the first review.) **The launcher and the bridge fail shut for both account checks.** Every end of `hook git-guard --scope …` that isn't an answer of the version's is exit 2. For `hook thread-filter --scope …` it is exit 0 with the note that hides the threads, since Claude Code shows the tool's whole answer on any other code; what a version printed before it failed is dropped.

## States

No version before; the version before deleted by hand; a held version that is pinned again; Claude sessions open on Windows during the first move, during the next upgrade, and none.

## Non-goals

Uninstalling the uv tool; going back more than one version; the page's button (10).

## Files

**May touch:** `erudition/upgrade.py`, `erudition/versions.py`, `erudition/launcher/` (the bridge), `erudition/doctor.py`, `erudition/hook_start.py`, `erudition/hook_account.py`, `tests/test_upgrade.py`, `test_versions.py`, `test_launcher.py`, `test_doctor*.py`, `test_hooks*.py`, `test_portable_hooks.py`, `.github/workflows/tests.yml` (09's job gets these steps).
**Must not touch:** `ui.py`, `pins.py`, `home.py`, `health.py`, `sessions.py`.

## Depends on

09.
