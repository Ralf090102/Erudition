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
- That `cmd.exe` looks for what the script names in the current folder first: a `t3.cmd` that says `node` ran the `node.exe` there. With the variable set for it, it didn't. See section 8.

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
| `ssh -G` (`access.py`) | `ssh.exe` | none |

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

R7 on the old package names 20 places: 16 `shutil.which`, and starts of `git` (2), `cmd` and `taskkill` by a bare name. `ssh` in `access.py` was the 21st, at first left as an exception. On the new one it names none and has no exception.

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

Again with sections 8 and 9 built, the package of `v21/wave-3` against that one, 12 times each:

| Hook | 3.11 before | 3.11 after | 3.15 before | 3.15 after |
|---|---|---|---|---|
| `git-guard`, personal | 259 (218 to 279) | 265 (225 to 290) | 214 (193 to 248) | 219 (189 to 241) |
| `git-guard`, work account | 287 (249 to 320) | 288 (258 to 325) | 240 (218 to 291) | 238 (218 to 289) |
| `session-start`, personal | 929 (776 to 1022) | 896 (764 to 965) | 807 (736 to 954) | 805 (745 to 950) |
| `session-start`, work account | 783 (681 to 878) | 762 (678 to 870) | 707 (640 to 813) | 709 (629 to 795) |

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

Of what sections 8 and 9 say, each red as well:

| Broken | Tests that fail |
|---|---|
| nothing sets the variable | 8: five scripts, session start, the commands, the MCP server |
| the browser is opened by Erudition's own process | 1 |
| the browser gets Erudition's environment | 1 |
| the browser is opened in the current folder | 1 |
| the variable is taken from a person who set it | 1 |
| git inherits stdin | 2 |
| git never gets a text | 3 |
| `ssh`, `claude` and `gh`, `taskkill` inherit stdin | 1 each |
| `ssh` by its bare name | 2 |
| a missing `ssh` raises | 1 |
| a PATH that begins with an empty entry is left as it is | 1 |

## 7. The whole suite on Windows

In five parts, once on each Python, before sections 8 and 9 were built. 3.11: 19 failed, 5330 passed, 103 skipped, 1 xfailed. 3.15: 18 failed, 5331 passed, 103 skipped, 1 xfailed. One failure came from this change: a test of `bootstrap` patched the old search; it now empties the PATH and passes. The other 18 tests fail on the unchanged package too:

| Tests | Why |
|---|---|
| `test_ui_server.py`, six | in a uv environment `Popen` gives the process id of the starter, not of the server |
| `test_ui_server.py`, `…is_stopped_and_waited_for[0.1.0]`, now and then | the same starter ends a moment after the server: seen still running once in eight runs on a busy machine, and gone 4 ms later |
| `test_ui_interrupt.py`, one | `AttachConsole` is refused (error 5) |
| `test_memory_mirror.py`, six | the temp path is too long; with a short one they pass, on both packages |
| `test_guard_files.py`, three, and `test_denyrules.py`, one | no right to make symlinks (WinError 1314) |

Again on 3.11 with sections 8 and 9 built, in eight parts: 19 failed, 5345 passed, 103 skipped. 18 are the ones above. The other is `test_changes.py::test_home_after_one_notes_change_costs_a_walk_and_little_else[personal]`: its first question to the page, over a thousand new notes, got no answer in the client's 30 seconds. Another session's test runs shared the machine then. That question took 2.9 to 3.5 s on the quiet machine and 3.6 to 14.4 s with every core busy, the same on the unchanged package (3.1 to 3.5 s, 6.8 and 14.4 s) as with the change (2.9 to 3.2 s, 3.6 and 9.0 s); the 30 s themselves were not reached again. One part was cut off by a time limit of the shell that ran it and was run again whole: 309 passed.

After that run came the two lines about a PATH that begins with an empty entry (section 8). The files with the changed tests, and those of the CLI and of `bootstrap --scope`, then ran on both Pythons: 311 passed, 4 skipped on each.

## 8. What a started program starts in turn

An npm-made `claude.cmd` or `t3.cmd` names `node` and leaves the search to `cmd.exe`. Every command, every hook and the MCP server now begin by setting `NoDefaultCurrentDirectoryInExePath=1` for their own process, on Windows alone, so everything below them has it.

| Caller, with a `node.exe` in the folder its script runs in | Before | After |
|---|---|---|
| a command's version, in the current folder | `node.exe` | none |
| `/context`, in the session's folder | `node.exe` | none |
| the summarizer, in its own folder | `node.exe` | none |
| T3 Code's command, for the page and for a hook | `node.exe` | none |
| `hook session-start`, `bootstrap`, `doctor` (in the home folder), `doctor --scope` | `node.exe` | none |

What the variable reaches, and what changes there:

- **It changes one thing:** `cmd.exe`, and a start by a bare name, no longer find `name` in the current folder. `.\name`, a full path and the PATH work as before. PowerShell never looked there.
- **git's hooks and aliases** run in git's own shell, which never looks in the current folder: `helper.cmd` and `plain` weren't found with or without the variable. Only a hook that says `cmd /c helper` for a file in the repo's top folder stops finding it, when Erudition makes the commit; `cmd /c .\helper` works.
- **A session's `claude -p`** gets it. By the first point, an MCP server or a hook that the user set up as `cmd /c name`, for a file in the project's folder, wouldn't start in that run; no real `claude` was started to see it. The shell of the session this was measured in had the variable already, and neither the user's nor the machine's settings had it, so what starts sessions sets it; hooks and the MCP server of such a session have it anyway.
- **The page's server** gets it from the hook or command that starts it, and starts nothing that the rest of Erudition doesn't.
- **A PATH that begins with an empty entry** (as `set PATH=%NOT_SET%;%PATH%` leaves it): with the variable set, `cmd.exe` then finds nothing at all, not even what is on the PATH, so a `claude.cmd` that worked would stop. An empty entry anywhere else, a quoted one or a blank does no harm. What sets the variable therefore takes such a beginning off the process's PATH.
- **The browser** is the one that speaks against it: a program opened with `os.startfile` saw the variable. A browser that `erudition ui` is the first to start would keep it until it is closed and hand it to what is opened from it, an editor and its terminal for one, where `build` for a `build.cmd` would no longer work. So on Windows the browser is opened by a short process of its own that gets the environment Erudition was given, and works in Windows' own folder: Python's fallback, `firefox` by its bare name, ran a `firefox.exe` of the current folder. A person who set the variable keeps it.

## 9. What a started program reads

`run_git` without a text, `ssh -G`, `bootstrap.capture` (`claude`, `gh`, `mklink`), `taskkill` and macOS' `scutil` inherited stdin. Below the MCP server that is the client's next request. Now each finds its end at once; `summarise.run` (the summarizer, `/context`, T3 Code), the version check, `uv` and the detached starts already did.

| | Before | After |
|---|---|---|
| a line on Erudition's stdin, then git, `ssh`, `claude`, `taskkill` | they read "for the server", and nothing was left | they read nothing, and the line is left |
| a write through the MCP server on Windows, with `auto_commit` | "auto-commit skipped: git command timed out (possible lock contention)" | committed |

`scutil` was changed without a test: it needs macOS, and `--get` reads nothing.

## Open

- **A `.` on the PATH.** `find` skips it, but `cmd.exe` doesn't: with `.` before the folder of the real one, a script's `node` is still the one in the current folder. Whoever has it there asked for that.
