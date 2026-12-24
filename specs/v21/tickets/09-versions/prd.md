# 09 versions

Each version in a folder of its own and one small launcher (the user's decision of 2026-12-21). Settled by 07: [evidence/install.md](../../evidence/install.md), which holds the numbers, the launcher's text for macOS and what each form beat. Until 26 a uv tool install upgrades as today; this is used where the folders are.

## Behaviour

1. **Where.** `~/.local/share/erudition/` on macOS and Linux, `%LOCALAPPDATA%\erudition\` on Windows: `versions/<x.y.z>/`, `current`, `state.json`, `upgrade.lock`. `ERUDITION_HOME` moves it, for tests.
   - `current`: the version and a line break, ASCII. `state.json`: `{"result": "installed" | "failed" | "back" | "installing", "from", "to", "check": <the one that failed> | null, "at", "previous": <the version in use before> | null, "held": <version> | null}`. 26 and 10 read and write these fields and no others.
   - Both are written beside their place, flushed and renamed over it. `# platform:` on Windows a rename or a read is refused while the other side has the file open: the writer tries again every 2 ms, up to 200 times, the reader up to 25 times, 10 ms apart (5 weren't enough for 1 of 1,200 starts beside 24 others; most need none, none needed more than 3 on a quiet machine). One function each, used by everyone who reads or writes them.
   - A folder in `versions/` whose name is a version is whole and checked, always. Unfinished ones are `versions/.new-<x>-<random>`, ones on their way out `versions/.old-<x>-<random>`; the next upgrade deletes what is left of both.
2. **The launcher** is the `erudition` on the PATH. It reads `current` and runs that version with the same arguments, input, output, stderr and exit code. It is written only when its own text differs, beside its place and renamed over it.
   - **macOS and Linux:** the shell script of `install-mac.md`, question 1, with the folder of rule 1 written into it (`$HOME` isn't read). It becomes (`exec`) `<version>/bin/python -P <version>/bin/erudition`: by the path and not `-m erudition`, since rule 6 finds a running version by it. The file is also valid Python that runs `erudition.cli.main`, for a start that had begun with uv's program when it was replaced.
   - **Windows:** one `erudition.exe`: the stub `t64.exe` of `distlib`, a line with the path of uv's Python of that minor version and `-I -S`, and a zipped script that uses only the standard library. It starts `<version>\Scripts\python.exe -P -m erudition` in a job object that ends the child with it and lets the child's own detached processes (the page's server, the digest) live on; it ignores Ctrl-C itself and gives back the child's exit code. The stub is in `erudition/launcher/` with its licence, and a test holds its bytes to the published `distlib`.
   - **`current` can't be used** (missing, empty, no version, a folder without its program): the newest whole version, with a line on stderr. **None at all:** a line on stderr with the install command, exit 127; but exit 2 for `hook git-guard` with `--scope`, so that a work account's command isn't let through unjudged.
   - It adds at most 40 ms on the Mac and 80 ms on Windows (measured: 4 to 10, and 39 to 41; in round 2, with the job object and the stream handling, 65 to 69).
3. **`erudition upgrade`**: the target as in 08 → who published it → the lock (one run at a time) → `uv venv --relocatable --no-project` and `uv pip install --compile-bytecode` of the judged wheel (08, rule 6) into `.new-…` → **checked there** → renamed to `versions/<x>` → `current` → the page's server stopped and started (01) with the new version's own program: `launch.launch_server` uses the interpreter it runs in, which here is the old version's. A `versions/<x>` that is there already is checked again and not installed again.
4. **The check**, with the new version's own Python and not through the launcher: `--version` says it; its MCP server answers `initialize` and lists its tools; `doctor --json` for each account here fails nothing that the old version's didn't, the version line aside. At most 120 s. A check that fails leaves `current` as it was, deletes the new folder and says which check it was, exit 1.
5. **Nothing has to be closed**, on Windows either, where `upgrade` no longer refuses because of running copies. A session or a page's server was started from its version's folder and keeps it until it ends; the next start gets the new one.
6. **Kept:** the current version and the two before it. An older one is deleted at the end of an upgrade when nothing runs from it, else at a later one.
   - In use: on macOS and Linux a process whose command names a path in that folder (`ps -axww -o pid=,command=`; `lsof` misses the page's server); on Windows a `Scripts\python.exe` or `pythonw.exe` that can't be opened for writing. When it can't be told, it stays.
   - It is renamed to `.old-…`, looked at once more (in use now: renamed back), then deleted. A delete in place that is killed leaves a folder that looks whole.
7. A source install and an editable one stay outside all this and are told so, as today.
8. Killed at any step and run again, it ends in a whole old or a whole new version; two runs at once: the second waits 10 s, then says one is running.
9. **What was judged is what is there** (08's review and its run on Windows, 2026-12-24). The judged wheel is given to uv by its path, so that neither an index nor uv's cache can offer another build of the same version. The new folder's files of `erudition` are compared with the wheel both ways: none that differs, and none more than uv's own additions (`INSTALLER`, `REQUESTED`, `RECORD`, `uv_cache.json`, `direct_url.json`, the program). 08's `upgrade.unlike` is that comparison; it doesn't know `direct_url.json` yet, which only an install by path writes. The comparison comes before the rename to `versions/<x>`, so a run killed before it leaves a `.new-…` folder and never a whole version nobody compared.
   - 08 marks a run that was cut short by the wheel it leaves behind, and its second review found three ways to lose that mark (killed after uv with a target above the pin; another version that then fails; an old install that can't be put back), after which `upgrade` said ✅ over an install nobody had compared. Here no ✅ is said of a version whose folder isn't a compared one, whatever ran before; where the folders are, 08's mark isn't used.
   - The comparison takes the wheels this project may make: a `gui_scripts` program, a capital letter in a program's name and a `.data` folder are refused by name before an install, not after it.
10. `# platform:` on Windows a virus scanner or an editor holds a file for a moment: each rename and delete here tries again for up to 2 s before it counts as failed, and what couldn't be deleted is said and left for the next upgrade. Folders and processes are compared by their real paths, since Windows names a process by the real one where the install is reached through a junction. A junction in the place of one of these folders is told as that.

## Non-goals

Going back and the move from a uv tool install (26); installing from a hook or without a person; other packages; a GUI installer; Linux beyond CI; a launcher built for ARM64 Windows.

## Files

**May touch:** `erudition/upgrade.py`, `erudition/versions.py` (new), `erudition/launcher/` (new: the two launchers, the stub and its licence), `erudition/doctor.py` (install lines), `erudition/bootstrap.py` (only if the program's path is written anywhere), `erudition/launch.py`, `pyproject.toml`, `tests/test_upgrade.py`, `tests/test_versions.py` (new), `tests/test_launcher.py` (new), `tests/test_doctor*.py`, `scripts/release_check.py` (the wheel's smoke), `.github/workflows/tests.yml` (one job that upgrades between two built wheels on each system).
**Must not touch:** `ui.py`, `sessions.py`, `pins.py`.

## Depends on

07, 08.
