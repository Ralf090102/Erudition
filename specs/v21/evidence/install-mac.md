# Two versions side by side: macOS

Run 2026-12-23 on an Apple silicon Mac (10 cores, macOS 27.3) with uv 0.13.13, Python 3.15.2 and 0.19.0 and 0.20.0 from PyPI. Everything ran in a scratch home of its own (`HOME`, `UV_TOOL_DIR`, `UV_TOOL_BIN_DIR`, `UV_CACHE_DIR`, `UV_PYTHON_INSTALL_DIR`) with a made-up vault. Other work ran on the Mac at the time, so each table gives the load. Linux was not run: what is said for it follows from POSIX and from the launcher having run under `dash`, and 09's CI job has to show it.

`$E` is `~/.local/share/erudition`, `$V` is `$E/versions`.

## In short

| Question | Answer for macOS |
|---|---|
| 1 launcher | a shell script that becomes the program (`exec`) |
| 2 cost | 3.5 ms more for a hook, 7 ms for `--version`; the limit is 40 |
| 3 folder | `uv venv --relocatable` and `uv pip install`, in a hidden folder that is renamed. A plain venv doesn't start after a rename |
| 4 sessions | the old version answers on, the next session gets the new one. A deleted folder breaks the old one later, so look with `ps` first |
| 5 switch | a pointer replaced by rename: no failure in 1,846 starts |
| 6 first move | nothing has to be closed. The launcher must also be valid Python, or starts in flight fail; `uv tool uninstall` afterwards deletes the launcher |
| 7 back by hand | `uv tool install --force erudition-mcp==0.20.0` |

## 1. The launcher

The form that held, `@HOME@` being the folder of the versions, quoted for the shell when the file is written:

```sh
#!/bin/sh
''':'
# erudition's launcher, form 1: runs the version that `current` names.
home=${ERUDITION_HOME:-@HOME@}
whole() { [ -x "$home/versions/$1/bin/python" ] && [ -f "$home/versions/$1/bin/erudition" ]; }
v=
read -r v 2>/dev/null <"$home/current"
case $v in
'' | *[!0-9.]*) ;;
*) whole "$v" && exec "$home/versions/$v/bin/python" -P "$home/versions/$v/bin/erudition" "$@" ;;
esac
for v in $(PATH=/usr/bin:/bin; ls "$home/versions" 2>/dev/null | grep -E '^[0-9]+[.][0-9]+[.][0-9]+$' | sort -t. -k1,1nr -k2,2nr -k3,3nr); do
  if whole "$v"; then
    echo "erudition: $home/current names no installed version; running $v" >&2
    exec "$home/versions/$v/bin/python" -P "$home/versions/$v/bin/erudition" "$@"
  fi
done
echo "erudition: no version under $home/versions can run" >&2
exit 127
'''
# A start that began with uv's own program while this file took its place: Python reads this part.
import sys
from erudition.cli import main
sys.exit(main())
```

Started as Claude Code starts it, but by a script: no real Claude Code session was used. The same in every case as the program started directly:

| Start | Result |
|---|---|
| by name through `sh -c`, `zsh -c`, `bash -c`, `dash -c`, and with no shell | `erudition 0.20.0`, exit 0 |
| `hook git-guard` with a destructive command as its input | exit 2 and the same message |
| an unknown command | exit 2 |
| the arguments `a b`, `$(x)`, `*`, an empty one, one with both quotes and a line break | arrive unchanged |
| no arguments, then `initialize` | answers; the process id the client started is the program itself |
| SIGTERM to that id; its input closed | ends at once; exit 0 within 0.4 s |

Three details, each from a failure:

- **The program is named by its path, not `-m erudition`.** With a python.org Python, `ps` shows `…/Python.app/Contents/MacOS/Python -P -m erudition`, and nothing says which version runs. With the path it ends in `versions/0.20.0/bin/erudition`. Rule 6 depends on it.
- **`-P` stays.** Without it Python run in a checkout that has an `erudition` folder imports that one. It happened to one of these scripts.
- **The folder is written into the file, not read from `$HOME`.** uv's link works whatever `HOME` is, and a hook or a test may run with another one. With `env -i` and no `PATH` the launcher still runs, the fallback too.

Beat: a small tool installed by uv (starts Python twice: 9 ms, and it is a second thing to install and to upgrade); a link that is replaced (no fallback when it is wrong, and its version folder must never move); a compiled program (1 ms, but it has to be built and signed for each system).

### Trying to break it

| What | Result |
|---|---|
| a path with a space; with `'`, `"` and `$`; with `ü`; 180 characters longer | runs, hook too |
| `current` missing, empty, a line break only, `0.1`, CRLF, `../../x`, zero bytes, unreadable, a folder, a version that isn't there | the newest version that has a program, one line on stderr, exit 0 |
| `current` without a line break, or with spaces round it | read as meant |
| the newest folder has no program | the next one. The first form gave up here |
| the Python of the current version is gone | the next version whose Python is there |
| no version, or only an unfinished `.0.30.0-part` | exit 127, one line on stderr |
| a read-only home | runs; an install and a switch fail with "Permission denied", and it runs on as before |

Exit 127 is what a missing `erudition` gives today. Claude Code blocks a command only on exit 2, so a machine with no version left has no guard, as now.

## 2. Its cost

`bench.py`: start to exit, 30 rounds, every candidate once a round in random order. "Direct" is uv's link to the program, as installed today. Milliseconds, medians; in brackets what it adds.

Load 3:

| | `--version` | `hook git-guard` |
|---|---|---|
| direct | 12.4 | 40.5 |
| shell script, then Python (an earlier form, `-m erudition`) | 15.8 (+3.4) | 44.1 (+3.5) |
| shell script, then uv's relocatable program | 21.8 (+9.4) | 50.4 (+9.9) |
| a link to uv's relocatable program | 19.0 (+6.6) | 47.8 (+7.3) |
| a small tool installed by uv | 21.0 (+8.6) | 49.6 (+9.0) |
| a compiled program | 13.4 (+1.1) | 41.5 (+1.0) |

A link to a plain venv's program is "direct": it adds nothing.

The final launcher, as above, with other work on the Mac:

| | `--version` | `hook git-guard` |
|---|---|---|
| load 10: direct | 17.3 | 40.7 |
| the launcher | 24.0 (+6.7) | 44.2 (+3.5) |
| the small tool | 31.9 (+14.7) | 49.6 (+8.9) |
| load 20: direct | 36.9 | 138.1 |
| the launcher | 47.7 (+10.8) | 147.9 (+9.8) |
| the small tool | 63.2 (+26.3) | 158.3 (+20.2) |

The limit of 40 ms holds with room at any load seen. uv's relocatable program is slower because it starts `dirname` and `realpath` first; the launcher names the interpreter itself and never runs that line.

## 3. A version's folder

```
uv venv --relocatable --no-project "$V/.0.20.0-<random>"
uv pip install --compile-bytecode --python "$V/.0.20.0-<random>/bin/python" erudition-mcp==0.20.0
mv "$V/.0.20.0-<random>" "$V/0.20.0"
```

**After the rename**, which 09's rule 3 needs:

| Installed with | `bin/erudition --version` |
|---|---|
| `uv venv`, `uv pip install` | "No such file or directory": the first line of the program holds the old path |
| `uv tool install` with its own folders | the same, and its link in `bin` points to the old path |
| `uv venv --relocatable`, `uv pip install` | runs |

| | `uv tool install`, own folders | `uv venv` and `uv pip install` |
|---|---|---|
| time, files in uv's cache | 0.05 s | 0.1 s |
| time, empty cache | 2.7 to 6.2 s, once 17.5 s (both ways together, the network decides) | |
| size | 32 MB | 32 MB; 39 MB after use, 47 MB compiled |

- **Real size.** uv clones files from its cache on APFS: ten installs (322 MB by `du`) took 5 MB of the disk. Copied, one takes 33 MB.
- **Compiled at install** it takes 0.9 s in place of 0.2 s, and the first import of the server 0.8 s in place of 3.3 s (on a busy Mac). None of the 830 compiled files was written again after the rename.
- **Offline.** With the files in uv's cache, `--offline` installs in the same time. Without them: exit 1 at once with `--offline`; with a network that refuses, exit 2 after 6 s (`uv tool install` 10 s). Both leave a folder behind, the venv's with a `python` and no `erudition`.
- **Which Python.** Run in a repo with a `.python-version` of 3.12, `uv venv` takes 3.12. With `--no-project` it takes the newest, as `uv tool install` does.
- **Killed installs**, into the final folder, at a random moment: of 94 killed `uv venv` + `uv pip install` runs, 8 left a folder whose `erudition --version` works and whose server doesn't import; of 39 killed `uv tool install` runs, 6 (those had no `uv-receipt.toml` yet). `--version` alone doesn't tell a whole install.
- **Killed deletes** (`rmtree`), 40 each: in place, 24 left a folder with a program that doesn't run any more. Renamed to a hidden name first, none did.

So a version's folder is made under a hidden name and renamed when whole, and deleted by renaming it to a hidden name first. The launcher never looks at a hidden name.

Beat: `uv tool install` in folders of its own. It can't be renamed, keeps a receipt and a link nobody reads, and finished looks like unfinished until its receipt is there.

## 4. Running sessions

`q4.py`: an MCP server of 0.19.0 through the launcher and the page's server it starts, both asked without a pause; 0.20.0 installed beside it (0.13 s), the pointer switched, a new session started.

- **During the install and the switch:** 934 answers from both servers, no failure. The old session's process still names `versions/0.19.0`, the new one's `versions/0.20.0`.
- **Then 0.19.0's folder deleted under them:** macOS lets it. Every tool and page asked afterwards still answered, also those not used before: nearly all modules are loaded at the start. What broke: the page's doctor run (`FileNotFoundError`: it starts the deleted interpreter), and any module first needed later (`ModuleNotFoundError`). A session doesn't end; it fails at some later moment.
- **Finding who runs a version:** `ps -axww -o pid=,command=`, looking for `versions/<x>/`, found both processes in 33 to 38 ms. `lsof` found one of the two in 105 to 360 ms: the page's server holds no file of its version open.
- **For 09's check:** `initialize` answers with `serverInfo.version` 1.30.0, the version of the `mcp` library. Only `--version` says which Erudition it is.

## 5. The switch

`q5.py`: the pointer switched between the two versions all the time while the program is started.

| Pointer | Starts | Switches | Failed |
|---|---|---|---|
| a file replaced by rename; the real program, 49 starts a second, half of them `hook git-guard` | 750 | 1,002 | 0 |
| the same; a stub in the program's place, as fast as it goes | 1,096 | 3,360 | 0 |
| the file written in place | 1,110 | 5,909 | 184 found it empty and fell back |
| a link replaced by rename | 2,196 | 2,670 | 0 |
| a link replaced with `ln -sfn` | 2,685 | 2,478 | 1,282 didn't start |

Beat: writing in place, and `ln -sfn`, which deletes first. A renamed link is as safe as the file, but gives no fallback.

## 6. The first move

The launcher is written beside uv's link in `uv tool dir --bin` and renamed over it. macOS lets that happen under a running program, and nothing has to be closed: the open session answered before and after, and a new one ran from `versions/0.20.0`.

**A start in flight.** The system reads a script's first line, then starts the interpreter, which opens the file again by its name. Swapped in between, Python gets the shell script. `firstmove.py`, 120 replacements with 4 starts under way at each:

| Launcher | Of 480 starts under way |
|---|---|
| a plain shell script | 286 ended with exit 1, `SyntaxError` |
| the form above, which is Python too | 0 failed; they ran the version they began with |

The other way round (uv's link put back over the launcher, by hand only) a start can still fail, with exit 2, which blocks that one command.

**What uv does afterwards**, still believing the program is its own:

| Command | The launcher |
|---|---|
| `uv tool uninstall erudition-mcp` | **deleted**: no `erudition` on the PATH |
| `uv tool upgrade --all`, installed without a version as the README says | replaced by uv's link |
| the same, installed with `==0.20.0` | stays |
| `uv tool install erudition-mcp==<another>` | replaced by uv's link, without `--force` |
| `rm -r "$(uv tool dir)/erudition-mcp"` | stays; `uv tool list` is clean, and a later `uv tool install` refuses without `--force` |

So the line that says how to remove what uv still holds names the `rm`, never `uv tool uninstall`.

**Killed.** `killsteps.py` runs a model of the upgrade and of the first move (lock, install, check, rename, pointer, launcher), kills it with SIGKILL after each step, and runs it again:

- After each of the 8 steps of the move and the 6 of the upgrade, `--version` and the guard hook ran: the old version up to the last step (the launcher in its place; the pointer replaced), the new one after it.
- The second run always ended with the new version and no hidden folder left. The same with the check before the rename and after it.
- 62 more runs, 39 of them killed at a random moment and the rest done before the kill: the same.
- Two at once: the second waited for the lock (`flock`, which a killed process gives up), and both ended with exit 0.

## 7. Going back by hand

Each run with a launcher that only exits 1 in the program's place:

```
uv tool install --force erudition-mcp==0.20.0
```

0.1 s with the files in uv's cache, also with `--offline`; works whether or not uv still has its folder. If it does, this is enough and needs no uv cache:

```
ln -sfn "$(uv tool dir)/erudition-mcp/bin/erudition" "$(uv tool dir --bin)/erudition"
```

Without `--force`, uv says "already installed" and the broken launcher stays.

## What the rules should say, for macOS and Linux

**09, rule 2.** The launcher is the `erudition` on the PATH: a POSIX shell script, the one in question 1, with the folder of rule 1 written into it (`ERUDITION_HOME` wins; `$HOME` isn't read). It reads the first line of `current` and becomes (`exec`) `versions/<x>/bin/python -P versions/<x>/bin/erudition` with the same arguments, so the process id, input, output, signals and exit code are the program's. The program is named by its path, never `-m erudition`: rule 6 finds a running version by it. A `current` that is missing, empty, unreadable, no version, or names a folder without `bin/python` and `bin/erudition`: the newest version that has both, with a line on stderr. None: a line on stderr, exit 127. The file is also valid Python that runs `erudition.cli.main`, for a start that began with uv's program while it was replaced. It is written beside its place and renamed over it, and only when its text differs. It adds at most 40 ms (measured: 4 to 11).

**09, rule 3.** `erudition upgrade`: the target as in 08 → who published it → an exclusive lock → hidden folders a killed run left are deleted → `uv venv --relocatable --no-project versions/.<x>-<random>` and `uv pip install --compile-bytecode --python <that>/bin/python erudition-mcp==<x>` → **checked there** (rule 4) → renamed to `versions/<x>` → `current` written beside itself, flushed, and renamed → the page's server stopped and started (01) with `versions/<x>/bin/python -P versions/<x>/bin/erudition`. A folder in `versions/` without a leading dot is whole and checked, always. A `versions/<x>` that is already there is checked again and not installed again.

**09, rule 4.** The check, with `<folder>/bin/python -P <folder>/bin/erudition`, not through the launcher, in the hidden folder before it is renamed: `--version` says it (the MCP server's `serverInfo` can't: it gives the library's version); its MCP server answers `initialize` and lists its tools; `doctor --json` for each account here fails nothing that the old version's didn't, the version line aside. At most 120 s. A check that fails leaves `current` as it was, deletes the hidden folder and says which check it was, exit 1.

**09, rule 5.** Nothing has to be closed. A switch changes `current` and nothing else. A running session or page server was started by the path of its version and keeps it until it ends; the next start gets the new one. On macOS and Linux nothing is locked, so it is rule 6 alone that keeps a used version's folder.

**26, rule 1.** The first move. Any run of `erudition upgrade` by a version that has this moves a uv tool install, also when the version asked for is the one installed: that version is installed again under `versions/` and checked, `current` is written, and **last** the launcher is written beside uv's link in `uv tool dir --bin` and renamed over it. Nothing has to be closed on macOS and Linux. Then a line: "uv still holds the old install. When every session from before now is closed: `rm -r "<uv tool dir>/erudition-mcp"`. Not `uv tool uninstall`: it would delete the launcher." While uv holds it, `uv tool upgrade --all` or `uv tool install` can put uv's link back; `erudition upgrade` then puts the launcher back, and doctor says so when `versions/` is there and the `erudition` on the PATH isn't the launcher. A failure at any step leaves the uv tool install working and says so.

Also for 09, from the same runs:

- **Rule 6.** A running version is one whose `versions/<x>/` is in a line of `ps -axww -o pid=,command=` (macOS and Linux). Not `lsof`: it missed the page's server. When `ps` fails, everything stays. A version is renamed to `versions/.old-<x>` before it is deleted.
- **Rule 8.** The lock is `flock` on a file in the folder of rule 1.

## Not settled

- **Linux:** nothing was run there.
- **Power loss** between the writes: only kills were tried. The pointer is flushed before its rename; the new folder's files aren't. The launcher's fallback covers an empty pointer, not a version folder with empty files.
- **A real Claude Code session:** the starts were made by a script in the same ways.
- **uv's Python removed** (`uv python uninstall`): every version made with it stops, as today's install does. The launcher takes another version if one has its Python, else exits 127.
