# v21/07: how two versions of Erudition can be installed at once

Two halves, run on 2026-12-23 with 0.19.0 and 0.20.0 from PyPI: [install-mac.md](install-mac.md) and [install-windows.md](install-windows.md). Linux was not run; 09's CI job has to show it.

| Question | macOS (and Linux) | Windows |
|---|---|---|
| 1. Launcher | a shell script that becomes the program (`exec`) | one `erudition.exe`: pip's launcher stub with a script that uses only the standard library |
| 2. Its cost for a hook | 4 to 10 ms (limit 40) | 39 to 41 ms (limit 80) |
| 3. A version's folder | `uv venv --relocatable` and `uv pip install`, in a hidden folder, renamed when checked | the same |
| 4. Running sessions | go on answering; a deleted folder breaks them later, so `ps` is asked first | go on answering; `Scripts\python.exe` that can't be opened for writing says "in use" |
| 5. The switch | a pointer replaced by rename: no failure in 1,846 starts | the same with a second try on both sides: none in 1,398; without it 12 of 416 |
| 6. The first move | the launcher takes the place of uv's link with sessions open | the `.exe` is held open by running sessions; a bridge in the old install sends new starts to `current` until the launcher can take its place |
| 7. Back by hand | `uv tool install --force erudition-mcp==0.20.0` | the same after renaming the launcher away |

## What it settled for 09 and 26

- **The folders are relocatable venvs.** `uv tool install` in a folder of its own lost: it doesn't start after the rename that makes a finished folder recognisable. Of 131 killed installs, 13 left a folder that answers `--version` and is broken, so a name without a dot has to mean "checked".
- **Two forms of launcher, one behaviour.** A single form for all systems (a small tool installed by uv) lost: it starts Python twice (9 to 26 ms on the Mac, 53 on Windows), is broken by a bad `PYTHONPATH` and is a second thing to install and upgrade.
- **The stub for Windows is shipped in the package** (108 KB, from `distlib`, with its licence text). Its bytes are held by a test to those of the published `distlib`. U1 is the way out if it can't be shipped.
- **A launcher that finds no version** exits 2 for a work account's git-guard, so that the guard isn't skipped: Claude Code lets a command through on any other exit code. That is stricter than today, where a missing `erudition` skips it.
- **The first move needs nothing closed on either system**, so the script that waited for all sessions to end (0.20.0 on Windows) isn't needed again.
- **`uv tool uninstall erudition-mcp` is never said to anyone**: it would delete the launcher.
