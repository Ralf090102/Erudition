# Two versions side by side: Windows

Run 2026-12-23 on Windows 11 with uv 0.12.8, Python 3.13.5 and Defender's real-time protection on, with 0.19.0 and 0.20.0 from PyPI. Everything ran in a scratch folder with a made-up vault, deleted since. The machine's real install was the same before and after: version, 2,318 files, 51,596,939 bytes, one hash over all names, sizes and times.

## 1. The launcher

Each form was started without a shell (`CreateProcess`) and from Git Bash, cmd and PowerShell 5.1; a stub version reported what it received.

| Form | No shell | Git Bash | cmd, PowerShell | Started process killed |
|---|---|---|---|---|
| **D**: pip's stub `t64.exe`, a line that names the base Python with `-I -S`, a zipped script | ok | ok | ok | nothing left |
| **U1**: a small tool of its own, installed by uv | ok | ok | ok | nothing left |
| **N**: a small compiled exe | ok | ok | ok | nothing left |
| **P**: a uv tool that loads the version in its own process | ok | ok | ok | nothing left |
| a `.cmd` | error 2 | exit 127 | ok | 3 processes left |

- "ok" covers 200 KB of JSON on stdin, stderr, exit codes, and arguments with spaces and quotes. Exit codes 0, 1 and 2 were tried without a shell and from cmd; Git Bash and PowerShell got 2 only.
- Ctrl-C: every form exits 130 as a direct start does, the child sees it, nothing is left.
- A killed parent: the child ends only because the launcher puts it in a job object. The same launcher without the job left two Python processes. When Git Bash itself is killed the chain survives, as it does today.
- Real Claude Code, with a scratch config and a local stand-in for the model's API: through D a hook with exit 2 blocked the Bash call and its stderr reached the model; `erudition hook git-guard` let a harmless command through; `claude mcp list` said "Connected".
- The page's server, started with `ui --link`, outlives its launcher.
- Lost: `.cmd` fails in hooks; a copied `venvlauncher.exe` only prints Python's version; P hides which version is in use (4).

## 2. Its cost

Medians of 30, interleaved. The limit is 80 ms more than direct.

| Form | `--version` | `hook git-guard` |
|---|---|---|
| direct | 79 to 83 ms | 160 to 166 ms |
| P, in its own process | −11 | −15 |
| N, compiled | +13 | +15 |
| `.cmd` | +19 | +19 |
| **D** | **+38 to +39** | **+39 to +41** |
| U1, starting the version's `python.exe` | +51 to +54 | +53 |
| U1, starting the version's `erudition.exe` | +63 | +65 |
| today's install made to dispatch (the bridge of 6) | +73 | +75 |

D also adds about 7 MB of memory per open session.

## 3. A version's folder

| | `uv tool install` | `uv venv --relocatable` and `uv pip install` |
|---|---|---|
| Cold cache, one run | 4.8 s | 3.0 s |
| Warm, online | 0.5 to 1.0 s | 1.0 to 1.1 s |
| Warm, `--offline` | 0.6 to 1.1 s | 1.0 to 1.2 s |
| Size | 44.2 MB | 43.8 MB, about 51 once Python has compiled its files |

- Offline with an empty cache both exit 1; the second leaves a venv without `erudition.exe`.
- **A killed install can look finished.** Of 37 killed ones, 5 left an `erudition.exe` that answers `--version`, and 2 of those couldn't import the server.
- **A rename after the install:** a normal `.exe` holds an absolute path and fails ("uv trampoline failed to canonicalize script path"). With `--relocatable` it works.

## 4. Running sessions

- 0.20.0 installed beside it and `current` switched: the MCP server and the page's server of 0.19.0 kept answering, new starts got 0.20.0.
- 0.19.0's folder deleted while it ran: only `Scripts\python.exe` is left (error 5), 7 files when uv copied instead of linking. The old servers went on answering.
- **In use:** `Scripts\python.exe` can't be opened for writing (`PermissionError`) while a process runs from it. It takes 0.13 ms and agrees with the process list. Renaming the folder is no test: it goes through while the version runs.

## 5. The switch

Nobody ever read half a file, but both sides get "access denied" at times and must try again.

| Load | Reads or starts | Failures | Renames denied |
|---|---|---|---|
| 50 reads a second, a switch every 10 ms | 380 | 3 | 41, against 717 done |
| 4 readers without a pause | 151,859 | 2,623 | 2,092, against 427 done (46 tries at worst) |
| real starts, the reader tries again | 1,398 | **0** | 118, against 2,536 done (8 tries at worst) |
| real starts, no second try | 416 | **12** | 44, against 668 done |

## 6. The first move

- **The `erudition.exe` on the PATH of a running MCP server can't be renamed away** (error 32) nor replaced (error 5). Windows does allow renaming a running `.exe`; the block comes from the `mcp` library, which at import asks for its own version, so Python opens our `.exe` as a zip and keeps it open.
- The least to close would be every MCP server started from it, all at the same moment.
- **The bridge closes nothing:** `cli.py` in the old tool folder is replaced by one that looks at `current` first. With two sessions of 0.19.0 open, new starts got 0.20.0 at once. Once those two had ended, the launcher took the `.exe`'s place with a third session still open.
- `cli.py` is a hard link into uv's cache: replaced by rename, never written into.
- `uv tool uninstall erudition-mcp` deletes the `.exe` on the PATH, the launcher included.
- Today's way, `uv tool install --force` with a session open: failed, and left 9 files and no working `erudition`.

## 7. Going back by hand

Run once in PowerShell with a session open through the launcher, which kept answering:

```powershell
Rename-Item "$(uv tool dir --bin)\erudition.exe" erudition.exe.broken
uv tool install --force erudition-mcp==0.20.0
erudition --version
# after the old sessions have ended:
Remove-Item "$(uv tool dir --bin)\erudition.exe.broken"
```

Without the rename uv stops with error 32 and the launcher keeps working.

## Trying to break D

- 41 kills at growing delays and 7 at exact steps: each time the version in `current` started, and a second run finished the upgrade.
- `current` missing, empty, `0.1`, an unknown version, zero bytes, a path, a folder, or saved by PowerShell 5.1 as UTF-16 or with a byte order mark: the newest finished version, one line on stderr. No version at all: exit 1 with the install command.
- A home folder with a space and letters outside ASCII works from every shell and as an MCP server.
- A bad `PYTHONPATH` broke U1, not D. Replacing uv's Python by a newer patch broke nothing, since the paths go through uv's link of the minor version.
- Defender: a fresh launcher's first start takes 172 ms against 133. In a fresh version the first git-guard takes 263 ms against 173 and the first import of the server 1.6 s against 0.9; with `--compile-bytecode` 215 ms and 0.9 s, for an install of 2.0 s in place of 0.8.

## Not settled

- The launcher's two renames leave about 1 ms without an `erudition.exe`, and a kill exactly there leaves none. `os.replace` has no gap but works only when nothing runs from the file.
- `uvx --from erudition-mcp==<x> erudition upgrade` as the way to bring the first move to a machine was not run.
- Not tried: ARM64, Smart App Control on, other antivirus products, PowerShell 7, a power cut, Windows without long paths (the longest path inside a version has 97 characters).
