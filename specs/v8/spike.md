# v8/03 Windows upgrade spike: findings

Run 2026-12-10 on the Windows machine (Windows 11 Pro 10.0.26300, uv 0.12.8, CPython 3.13.5 managed by uv) by a Claude session on the work account. Each experiment was one Python script run on the base uv interpreter (outside the tool venv). Each script backed up the tool folder and the shim, then restored them in `finally`. The Claude session's own `eru` MCP server stayed up the whole time as the lock holder; most experiments also started a second server (`holder`) through the bin shim. E5 (Mac) is the coordinator's.

**Deviation from the PRD setup:** the commands ran from scripts launched by a Claude session, not from a plain terminal. They ran through the base interpreter, never through the shim, so the session's hooks were never in a broken state. E3b and E4 ran in an isolated `UV_TOOL_DIR`/`UV_TOOL_BIN_DIR` under a scratch folder: with the session's server holding the real shim, no uv install can finish in the real dirs (E2).

## Setup

| | |
|---|---|
| `uv --version` | `uv 0.12.8 (68209e5c6 2026-08-31 x86_64-pc-windows-msvc)` |
| `uv tool dir` | `C:\Users\ralfh\AppData\Roaming\uv\tools` |
| `uv tool dir --bin` | `C:\Users\ralfh\.local\bin` |
| `erudition --version` | **prints nothing, exit 0**: see finding 1 |
| installed | `erudition_mcp-0.8.0.dist-info`, `direct_url.json` = `{"url":"file:///C:/Users/ralfh/.t3/worktrees/Erudition/v7-build-e12634e98ec578b8","dir_info":{}}` |
| `uv tool list --show-version-specifiers` | `erudition-mcp v0.8.0 [required: ==0.7.3]` |

Starting `uv-receipt.toml`:

```toml
[tool]
requirements = [{ name = "erudition-mcp", specifier = "==0.7.3" }]
entrypoints = [
    { name = "erudition", install-path = "C:/Users/ralfh/.local/bin/erudition.exe", from = "erudition-mcp" },
]
```

The receipt names PyPI `==0.7.3`, yet the venv holds 0.8.0 built from a v7 checkout. The hand repair after the original failure ran `uv pip install` into the tool venv, which leaves the receipt alone (reproduced in E3b). The receipt can therefore be stale.

## Findings 04 must act on

1. **`erudition --version` does not exist.** `cli.main` has no `--version` branch, so the argument falls through to `server.mcp.run()`. With stdin at EOF the server exits 0 and prints nothing; with stdin open it hangs. 04's "the new binary's `--version` prints `<x>`" check needs a real `--version` added to `cli.main`, which 04 may touch. Until then, read the version from `Lib/site-packages/erudition_mcp-<x>.dist-info` in the tool dir. In this spike the version was always read from dist-info.
2. **The bin shim is locked for the whole life of every erudition process.** uv's trampoline `erudition.exe` starts the venv's `python.exe "<bin>\erudition.exe"`, which runs the shim as a zipapp. The interpreter keeps the file open without delete or write sharing. Renaming or overwriting the shim fails with WinError 32. Reading it works (copy OK). Proven on a copy (E3).
3. **uv writes `uv-receipt.toml` only after it copies the entrypoint into the bin dir.** When the shim is locked, uv builds the whole new venv, fails at the copy, and leaves a working venv with **no receipt**. So **no uv install can finish while any erudition process runs, `erudition upgrade` itself included.**
4. **The tool folder can be renamed while in use** (loaded `.pyd`/DLLs, the running `Scripts\python.exe`), within the tools dir and to a sibling of it on the same volume. Running servers keep working. A folder still in use can't be deleted: `Scripts\python.exe` gives WinError 5. Deleting works once its processes exit.
5. **The shim is byte-identical across versions** (it embeds the tool venv's `Scripts\python.exe` path and `erudition.cli:main`), and it is identical to `<tool>\Scripts\erudition.exe`. Once a new venv is at `<tool dir>/erudition-mcp`, new processes use it even though the shim was never rewritten.
6. **`uv tool list` treats every folder in the tools dir as a tool.** `erudition-mcp.prev`, `.old-*` and `.trash-*` there each print `warning: Tool 'erudition-mcp-prev' environment not found …`. A `.prev` belongs beside the tools dir: `<uv tool dir>\..\erudition-mcp.prev` (same volume, so the rename works). A plain file in the tools dir (`erudition-mcp-upgrade.log`) is ignored.
7. **The receipt can be stale.** After `uv pip install` into the tool venv, the receipt still names the old requirement. 04 should cross-check `erudition_mcp-*.dist-info/direct_url.json`: absent for an index install, `{"url":"file:///…","dir_info":{}}` for a source install, `"dir_info":{"editable":true}` for an editable install.
8. **Old servers keep a `sys.prefix` that now points at the new venv.** After a rename-aside install, a server still running from `.old` resolves later lazy imports against the *new* venv's `Lib`, so one process can mix versions. `tools/list` and `scope_info` kept working in every run, but this is a risk whenever modules are imported lazily.

## E1: `uv tool install --force` with servers running

Holders: the session's `eru` server and a second `holder` server, both 0.8.0.

```
$ uv tool install --force erudition-mcp==0.7.4
exit=2
Resolved 31 packages in 1.76s
error: failed to remove directory `C:\Users\ralfh\AppData\Roaming\uv\tools\erudition-mcp\Scripts`: Access is denied. (os error 5)
```

- **Locked file:** `Scripts\python.exe`, the venv launcher. It stays alive as the parent of each server's base interpreter (tree in E3). It is not the shim and not a `.pyd`.
- uv deleted files in order before it hit the lock: **2021 of 2030 files were gone**, including all of `Lib` and the loaded `pydantic_core`, `rpds` and `win32*` `.pyd`s (deleting a loaded DLL worked). What remained: `pyvenv.cfg`, `uv-receipt.toml` (still `==0.7.3`), `Scripts\python.exe`, `pythonw.exe`, `pywin32_postinstall.{exe,py}`, `pywin32_testall.{exe,py}`, `uvicorn.exe`. No erudition dist-info was left.
- **State afterwards:** broken. `erudition doctor` → `ModuleNotFoundError: No module named 'erudition'` (from `…\erudition.exe\__main__.py`, line 4). A new MCP server dies on start. The running servers kept answering `tools/list`/`scope_info` from the modules already in memory.
- **Repair A**, the same command again with servers running: exit 2, the same error. It does not repair.
- **Repair B**, which worked: rename the broken folder aside (`os.rename` succeeds although `Scripts\python.exe` is running), then copy the backup back. The new server started, and `erudition doctor` gave the work-account refusal (proof the CLI imports). The shim was never touched. The renamed broken folder can't be deleted while the session's server runs, because its launcher image is inside.

## E2: rename aside, then a fresh install

Holders as in E1.

1. Rename `erudition-mcp` → `erudition-mcp.old-20261210114456`: **OK**. The holder kept working.
2. Rename `erudition.exe` → `erudition.exe.old`: **refused**, `[WinError 32] The process cannot access the file because it is being used by another process`. Copying it works (46080 bytes read).
3. Install:
   - `uv tool install erudition-mcp==0.7.4` → exit 2. It installed all 31 packages into a new `erudition-mcp`, then: `error: Executable already exists: erudition.exe (use --force to overwrite)`.
   - `uv tool install --force erudition-mcp==0.7.4` → exit 2. It reinstalled the 31 packages, then: `error: Failed to install entrypoint` / `Caused by: failed to copy file from …\tools\erudition-mcp\Scripts\erudition.exe to C:\Users\ralfh\.local\bin\erudition.exe: The process cannot access the file because it is being used by another process. (os error 32)`.
   - State: `erudition_mcp-0.7.4.dist-info`, **no `uv-receipt.toml`**, the shim unchanged and byte-identical.
4. New processes get the new version: yes. A fresh server through the shim started on the 0.7.4 venv. The old holder still answered.
5. Deleting `.old` while old processes run: `os.remove(.old\Scripts\python.exe)` → `[WinError 5] Access is denied`. A control copy with no process in it deleted fine. To show deletion after exit: renamed the new 0.7.4 venv aside while `holder2` ran on it (delete refused, WinError 5), closed `holder2`, then `rmtree` → **OK**.
6. Rollback: with the tool dir absent, rename `.old` → `erudition-mcp`: **OK**. The 0.8.0 dist-info and receipt came back. The old holder still answered, and a fresh server started.

**Result:** the rename works but the install does not finish. While any erudition process runs, the best uv can do is a working venv without a receipt.

## E3: finding the processes, and the tree of one call

Tree of one `erudition` call (the holder server), from `CreateToolhelp32Snapshot` plus `QueryFullProcessImageNameW`:

```
19220 erudition.exe  [C:\Users\ralfh\.local\bin\erudition.exe]                                  ← uv trampoline (bin shim)
  10500 python.exe   [C:\Users\ralfh\AppData\Roaming\uv\tools\erudition-mcp\Scripts\python.exe]  ← venv launcher
    17820 python.exe [C:\Users\ralfh\AppData\Roaming\uv\python\cpython-3.13.5-windows-x86_64-none\python.exe]  ← base interpreter, runs the code
```

The session's server has the same shape: `claude.exe 4092 → erudition.exe 14092 → venv python 2560 → base python 22780`. The base interpreter's command line still names the venv launcher, but its image is the shared uv CPython.

**Method that works** (stdlib and ctypes, no psutil):

- `CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS)` with `Process32FirstW`/`Process32NextW` gives pid, ppid and exe name.
- `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION)` with `QueryFullProcessImageNameW` gives the full image path.
- Count a process when its image path (normcase) equals `<uv tool dir --bin>\erudition.exe`, or is `python.exe`/`pythonw.exe` directly under `<tool dir>\erudition-mcp\Scripts\`. That catches MCP servers, hooks, and `python -m erudition` children (`launch.py` starts `sys.executable`, which in a venv is `Scripts\python.exe`).
- Don't match on the base interpreter's image: the same uv CPython also ran four unrelated processes at the time (pytest workers in another worktree).
- Exclude yourself: walk the ppid chain from `os.getpid()` and drop every pid on it. Run from inside the tool venv (`Scripts\python.exe -I proclist.py`), the chain `3556 base python → 23480 venv launcher → …` dropped `23480`, and the four others (2560, 10500, 14092, 19220) were reported. A real `erudition upgrade` also has the trampoline on its chain, and the walk drops it the same way.

A full run sees one trampoline plus one launcher per process. Count invocations as the number of matching **launchers**, or report both.

`tasklist /fi "imagename eq erudition.exe"` finds the trampolines (14092, 19220) only. `tasklist /fi "imagename eq python.exe"` lists 7 `python.exe` processes with no path, so it can't tell the tool venv's from others. **Use the ctypes method.**

## E3b: receipts

Run in the isolated dirs. `install-path` is the only line that differs from a real install.

PyPI (`uv tool install erudition-mcp==0.8.0`), no `direct_url.json`:

```toml
[tool]
requirements = [{ name = "erudition-mcp", specifier = "==0.8.0" }]
entrypoints = [
    { name = "erudition", install-path = "C:/Users/ralfh/AppData/Local/Temp/claude/455937949e3a8769/958a163c-29dc-4e60-994d-f6355f6f4989/scratchpad/spike/iso/bin/erudition.exe", from = "erudition-mcp" },
]
```

Source (`uv tool install --force D:/GitHub/Erudition`), `direct_url.json` = `{"url":"file:///D:/GitHub/Erudition","dir_info":{}}`:

```toml
[tool]
requirements = [{ name = "erudition-mcp", directory = "D:/GitHub/Erudition" }]
entrypoints = [
    { name = "erudition", install-path = "C:/Users/ralfh/AppData/Local/Temp/claude/455937949e3a8769/958a163c-29dc-4e60-994d-f6355f6f4989/scratchpad/spike/iso/bin/erudition.exe", from = "erudition-mcp" },
]
```

Editable source (`--editable`): `requirements = [{ name = "erudition-mcp", editable = "D:/GitHub/Erudition" }]`, `direct_url.json` `"dir_info":{"editable":true}`.

So the requirement entry has `specifier` for PyPI (presumably no key at all for a bare name; not tested), `directory` for a source install, and `editable` for an editable one. A git source wasn't tested; uv writes it as a `git = "…"` key.

There was **no pip install** (no receipt) on this machine. Its nearest case, `uv pip install --python <tool>\Scripts\python.exe erudition-mcp==0.7.4` over a 0.8.0 tool install, leaves the receipt at `==0.8.0`, and `uv tool list` shows `erudition-mcp v0.7.4 [required: ==0.8.0]` (finding 7). The real machine's starting state is exactly this case.

## E4: self-replacement

Run in the isolated dirs, so only the processes under test held anything.

- **E4a, in-process, `<tool>\Scripts\python.exe -I -c …`** (imports `erudition`, `pydantic_core` and `win32api` to load the `.pyd`s; the shim is not held). It renamed its own tool dir aside (**OK**), then `uv tool install --force erudition-mcp==0.7.4` → **exit 0, receipt `==0.7.4`**. Its `.old` deleted fine after it exited.
- **E4a′, in-process with the shim held**, as a real `erudition upgrade` launched through the shim holds it (finding 2). The rename was OK. `uv tool install --force erudition-mcp==0.8.0` → exit 2, `failed to copy file from …\Scripts\erudition.exe to …\bin\erudition.exe: … (os error 32)`. The script deleted the receiptless new folder and renamed `.old` back, which restored 0.7.4 with its receipt. **A process launched through the shim can't replace its own install.**
- **E4b, detached child.** The parent (`Scripts\python.exe -c`, holding the shim through a child server) started the base interpreter (`sys.executable` of the uv CPython, `-I`, outside the tool dir) on a waiter script, using `launch.py`'s flags `CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW | CREATE_BREAKAWAY_FROM_JOB` (breakaway was allowed). The parent then exited. The waiter waited on the parent's pids (`OpenProcess(SYNCHRONIZE)` + `WaitForSingleObject`), renamed aside, ran `uv tool install --force erudition-mcp==0.7.4` (exit 0), checked the dist-info and receipt, and deleted `.old`. Its log, `<tools>\erudition-mcp-upgrade.log`: `RESULT ok: installed 0.7.4, receipt present, .old deleted`. The new shim ran. This works **only because no other erudition process held the shim**. In the real dirs the session's server holds it, so the child fails exactly like E2.3, as did the final install below.

## Final install attempt (end state)

`e6_final`: 2 other erudition processes running (the session's server: 14092 trampoline, 2560 launcher). It renamed the tool dir to `C:\Users\ralfh\AppData\Roaming\uv\erudition-mcp.prev-20261210114821` and ran `uv tool install --force erudition-mcp==0.8.0` → exit 2, `error: Failed to install entrypoint` (shim, os error 32), no receipt. The script rolled back by renaming the old folder back.

**The machine is still in its starting state:** 0.8.0 from the v7 source checkout, with the stale `==0.7.3` PyPI receipt. It works: a fresh MCP server starts and hooks run. `erudition doctor` → `Refused: only the personal account can run erudition doctor (this is tuncarp).` (exit 1). Reaching the PyPI end state needs every Claude session closed, then `uv tool install --force erudition-mcp==0.8.0` from a plain terminal and `erudition doctor` from the personal account. The full backup and the E1 leftover `erudition-mcp.trash-20261210114219` (it holds the session server's launcher, so it can't be deleted while that runs) are kept until then.

## Verdict: Check and print

No sequence installs while another erudition process runs: the shim lock (findings 2 and 3) blocks the receipt in every variant, in-process or detached. Rename-aside does keep the venv from breaking (E1 vs E2), so 04 should still use it, plus its rollback.

- **Process listing:** the E3 ctypes method. Count launchers whose image is under `<tool dir>\erudition-mcp\Scripts\` and trampolines whose image is `<bin>\erudition.exe`, excluding the ppid chain from `os.getpid()`.
- **When others run:** refuse and print the command. It has to be the raw uv line, because `erudition upgrade` from a plain terminal holds the shim itself (E4a′):

  ```
  ❌ upgrade: <n> erudition processes are running (<pids>); close every Claude session, then run in a plain terminal: uv tool install --force erudition-mcp==<x>
  ```

  The PRD's current text, `… then run in a plain terminal: erudition upgrade`, only works if 04 also implements the detached child below. Pick one.
- **When none run** (plain terminal, no sessions), 04 still can't install in-process (E4a′). The install has to run in a detached child that waits for `upgrade`'s whole chain to exit, as E4b proved:
  - start the base interpreter (`sys._base_executable`, `-I`) with `launch.py`'s flags;
  - after the chain exits, re-check with E3 that no erudition process runs;
  - rename `<tool dir>\erudition-mcp` → `<uv tool dir>\..\erudition-mcp.prev`;
  - run `uv tool install --force erudition-mcp==<x>`;
  - succeed only if uv exits 0 **and** `uv-receipt.toml` exists **and** the dist-info is `<x>`; otherwise delete the new folder and rename `.prev` back (no network needed);
  - append the result to `<uv tool dir>\erudition-mcp-upgrade.log` (ignored by uv), and delete `.prev` on success.
  - The alternative is to always print the uv line on Windows. That's simpler, at the cost of 04's "doctors from the new binary" step on Windows.
- **Do not use** a bare `uv tool install --force` while anything runs: that is E1, and it destroys the venv.

## E5: the Mac re-check (coordinator)

On 2026-12-10, on the Mac (macOS, uv tool install), `uv tool install --force erudition-mcp==0.8.0` replaced a PyPI 0.7.3 install. At the time, open Claude sessions were each running an `eru` MCP server from that venv. It printed `Installed 1 executable: erudition`, after which `uv tool list` showed `erudition-mcp v0.8.0`, and the running sessions' servers kept working. macOS unlinks the replaced files while the running processes keep their open inodes, so nothing is locked and no detached child is needed: `upgrade` installs in-process there.
