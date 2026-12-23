# 29 own-programs: evidence

Measured 2026-12-24 on Windows 11 with Python 3.11.16 and 3.15.0rc1, inside pytest, with a temp home. The stand-ins are an `.exe` built by the C# compiler that Windows has, and a `.cmd`; each only writes a marker file beside itself and prints its path.

## 1. What Windows starts

"Folder" is the stand-in in the current folder, "PATH" the program that a full entry of the PATH names. The variable is `NoDefaultCurrentDirectoryInExePath`.

| Stand-in | Variable | PATH | `shutil.which`, 3.11 | `shutil.which`, 3.15 | `subprocess.run(["git"])` and `Popen`, both |
|---|---|---|---|---|---|
| `.exe` | not set | full entries only | folder | folder | **folder** |
| `.exe` | not set | `.` or an empty entry first | folder | folder | **folder** |
| `.exe` | not set | `.` last | PATH | folder | **folder** |
| `.exe` | set | full entries only | folder | PATH | PATH |
| `.exe` | set | `.` or an empty entry first | folder | folder | **folder** |
| `.exe` | set | `.` last | PATH | PATH | PATH |
| `.cmd` | not set | full entries only | folder | folder | PATH |
| `.cmd` | not set | `.` or an empty entry first | folder | folder | PATH |
| `.cmd` | not set | `.` last | PATH | folder | PATH |
| `.cmd` | set | full entries only | folder | PATH | PATH |
| `.cmd` | set | `.` or an empty entry first | folder | folder | PATH |
| `.cmd` | set | `.` last | PATH | PATH | PATH |
| either | either | stand-in only in the folder given as `cwd=` | PATH | PATH | PATH |

- **Safe, left alone:** `cwd=`. It never decides which program is started: with the stand-in in the current folder that one runs whatever `cwd=` says, and with the stand-in only in `cwd=` it never does. A start by a bare name never takes a `.cmd`.
- `shutil.which(name, path=…)` answers as without `path=`. What it finds in the current folder is a relative path (`.\git.EXE`, or `git.EXE` for an empty entry in 3.15), so with another `cwd=` the start fails instead: a stand-in then stops the summarizer and `/context` without running.
- `taskkill` and `cmd` lie in a folder that Windows searches without the PATH, but after the current one: a `taskkill.exe` in the current folder ran.
- A quoted entry of the PATH (`"C:\bin"`) is read by neither.
- A `.cmd` started by its full path runs in Windows' own `cmd.exe`, also with a `cmd.exe` in the current folder and without `ComSpec`.
- That `cmd.exe` looks for what the script names in the current folder first: a `t3.cmd` that says `node` ran the `node.exe` there. With the variable set for it, it didn't. See "Open".

## 2. Before and after

`tests/test_programs.py`, on both Pythons. Before is the code of `v21/wave-3` at 6268d87: 17 of the 20 tests that existed then failed.

| Started | Ran from the current folder before | After |
|---|---|---|
| git, plain and with `grace` | `git.exe` | none |
| the summarizer | `claude.EXE`; with a `claude.cmd` it failed to start | none |
| a command's version (`Installed.md`) | `tool.EXE`, `tool.cmd` | none |
| `/context` of a session | `claude.EXE`; with a `claude.cmd` it failed to start | none |
| T3 Code, for the page and for a hook | `t3.EXE`, `t3.cmd` | none |
| the end of a slow program | `taskkill.exe` | none |
| `ssh -G` (`access.py`) | `ssh.exe` | **`ssh.exe`**, see "Open" |

| Real entry point, in a folder of stand-ins | Before | After |
|---|---|---|
| `hook session-start`, personal | `claude.EXE`, `gh.EXE`, `git.exe`, `t3.EXE`, `uv.EXE` | none |
| `hook session-start`, work account | `git.exe` | none |
| `hook stop`, `session-end`, `git-guard`, both accounts | `git.exe` | none |
| `hook repo-start`, `repo-stop` | `git.exe` | none |
| `hook prompt`, `ticket-gate`, `thread-filter` | none | none |
| `bootstrap --yes` | `claude.EXE`, `cmd.exe` | none |
| `doctor` | `claude.EXE`, `git.exe` | none |
| `doctor --scope` | `claude.EXE`, `gh.EXE`, `git.exe` | none |
| `upgrade --check` | `uv.EXE` | none |
| the MCP server's first write | `git.exe` | none |

After, the real ones are found: what waited before `stop` and `repo-stop` reached the remote, the guard placed the work account's repo by its origin, and the stand-ins on the PATH ran. Before, the planted `git.exe` also misled the guard: it said the work account can't commit to its own repo.

There is no command `sync`; `repo-stop` and `stop` are the syncs.

## 3. The code rule

R7 on the old package names 20 places: 16 `shutil.which`, and starts of `git` (2), `cmd` and `taskkill` by a bare name. On the new one it names none but `ssh` in `access.py`, which it is told to leave alone; a test fails when that is no longer needed.

## 4. A missing program

The old and the new package, one after the other, with a PATH that holds none of the programs, and again with one that holds only git. Exit code, stdout and stderr were compared after the temp paths and times were taken out.

- 41 runs for each Python: 16 hooks, `bootstrap`, `doctor`, `doctor --scope` and `upgrade --check` with both PATHs, and the MCP server's first write without git. All the same on both.
- Without git: every hook ends with 0, but the work account's `git-guard`, which refuses the commit with 2, as before. `bootstrap` and `doctor` end with 1 and "claude not found → …", `doctor` also with "git not found → install git"; `upgrade --check` with 1 and "uv not found; install it from …"; the MCP server writes the note and says "auto-commit skipped: git is not installed or not on PATH".
- In one process, the same on both: `run_git` raises "[WinError 2] The system cannot find the file specified", the summarizer falls back with "summarizer not found", a command's version is "missing", `/context` and T3 Code give nothing.

## 5. Times

Each hook 12 times per package, old and new in turns, on an idle machine. Medians in ms, with the least and the most.

| Hook | 3.11 before | 3.11 after | 3.15 before | 3.15 after |
|---|---|---|---|---|
| `git-guard`, personal | 237 (219 to 270) | 237 (228 to 283) | 202 (193 to 253) | 204 (198 to 232) |
| `git-guard`, work account | 273 (258 to 333) | 275 (255 to 318) | 238 (228 to 269) | 235 (225 to 273) |
| `session-start`, personal | 826 (758 to 1009) | 807 (771 to 921) | 777 (722 to 893) | 779 (738 to 910) |
| `session-start`, work account | 739 (685 to 863) | 736 (681 to 928) | 689 (666 to 792) | 681 (661 to 706) |

With 68 entries on the PATH, `find("git")` took 0.6 ms the first time and under 0.1 ms after that; a program that isn't there took 23 to 29 ms, each time it is looked for.

## 6. Broken variants

Each was put into the package and `tests/test_programs.py` run on 3.11; every one is red.

| Broken | Tests that fail |
|---|---|
| `find` looks in the current folder first | 28 |
| `find` takes entries that aren't full paths | 9 |
| `find` takes any entry with a root (`\bin`) | 1 |
| `find` minds the capitals of an ending | 5 |
| `find` takes a folder for a program | 1 |
| `find` keeps what is gone | 1 |
| `find` keeps a program whatever the PATH | 33 |
| `find` looks again each time | 1 |
| `require` takes a `.cmd` for git | 1 |
| `run_git` starts the bare name | 7 |
| `run_git` looks on the process's own PATH | 1 |
| T3 Code for a hook by the old line | 2 |
| `taskkill` by its bare name | 1 |
| `taskkill` from the PATH | 2 |
| `mklink` through a bare `cmd` | 1 |
| `uv` by `shutil.which` | 1 |
| `gh` by `shutil.which` | 1 |

Two of them (any entry with a root, `taskkill` from the PATH) passed at first; the tests were made stricter.

## 7. The whole suite on Windows

In five parts, once on each Python. 3.11: 19 failed, 5330 passed, 103 skipped, 1 xfailed. 3.15: 18 failed, 5331 passed, 103 skipped, 1 xfailed. One failure came from this change: a test of `bootstrap` patched the old search; it now empties the PATH and passes. The other 18 tests fail on the unchanged package too:

| Tests | Why |
|---|---|
| `test_ui_server.py`, six | in a uv environment `Popen` gives the process id of the starter, not of the server |
| `test_ui_server.py`, `…is_stopped_and_waited_for[0.1.0]`, now and then | the same starter ends a moment after the server: seen still running once in eight runs on a busy machine, and gone 4 ms later |
| `test_ui_interrupt.py`, one | `AttachConsole` is refused (error 5) |
| `test_memory_mirror.py`, six | the temp path is too long; with a short one they pass, on both packages |
| `test_guard_files.py`, three, and `test_denyrules.py`, one | no right to make symlinks (WinError 1314) |

## Open

- **`ssh`.** `access.py` starts `ssh -G` by its bare name, and that file is not this ticket's: an `ssh.exe` in the current folder still runs. `test_ssh_is_not_started_from_the_current_folder` is a strict xfail, so it turns red when this is mended and the mark can go, together with the entry in `BARE_STARTS_LEFT`.
- **What a `.cmd` starts in turn.** The `claude.cmd` or `t3.cmd` that npm makes runs in `cmd.exe`, which looks for `node` in the current folder first. `NoDefaultCurrentDirectoryInExePath=1` in the environment of what is started prevented it when measured.
- **The page's `webbrowser.open`** is Python's own and was not measured.
- **Older, seen on the way:** on Windows a write through the MCP server isn't committed ("auto-commit skipped: git command timed out"), before and after: `run_git` without `input` lets git inherit the server's stdin. With `stdin=subprocess.DEVNULL` in a scratch copy the write took 0.3 s in place of 10 and gave no warning.
