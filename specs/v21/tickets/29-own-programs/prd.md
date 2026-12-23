# 29 own-programs

On Windows, Erudition runs `git`, `uv`, `claude` and the others from the PATH alone, never one that lies in the folder it happens to be in. Added on 2026-12-24: 08's run on the Windows machine showed that `erudition upgrade` runs a `uv.cmd` of the current folder.

`# platform:` Windows looks for a program in the current folder before the PATH: `shutil.which` does so in Python 3.11 always, in 3.12 and later unless `NoDefaultCurrentDirectoryInExePath` is set, and starting a program by its bare name does so in the system itself (for `.exe`). A hook's current folder is the repo a session was opened in, and the MCP server's too. So a repo that holds a `git.exe` or a `uv.cmd` could have it run.

## Behaviour

1. **First the facts,** on the Windows machine with Python 3.11 and 3.15, by harmless stand-ins that write a file: for `shutil.which`, `subprocess.run(["git", …])`, `Popen` with and without `cwd=`, each with the stand-in as `.exe` and `.cmd` in the current folder, with and without that variable, and with `.` or an empty entry in the PATH. They go into `evidence.md` beside this file.
2. New module `programs.py`: `find(name, path=None) -> str | None`, the full path of a program on the PATH. The current folder doesn't count, nor does an entry of the PATH that isn't a full path, on any system. `.cmd` and the other endings of `PATHEXT` count as before. A `name` with a folder in it counts when it is a full path.
3. Everything Erudition starts goes through it: each `shutil.which`, and each start by a bare name (`git` above all). A program that isn't found is "not installed" as today: the same words, the same exit code, and a hook that fails open or closed as it does now.
4. The cost: a hook that asks git ten times looks for it once.
5. A code rule in `tests/test_code_rules.py`: no `shutil.which` outside `programs.py`, and no start of a program by a bare name.

## Non-goals

What `git` itself runs (its own config and hooks); the programs of the user's shell; the names a manifest's `check_commands` gives, except that they are looked for the same way; Claude Code's own search.

## Files

**May touch:** `erudition/programs.py` (new), `hook_digest.py` (where the digest's settings come from, added by its review), `git_utils.py`, `summarise.py`, `installed.py`, `doctor.py`, `bootstrap.py`, `sessions.py`, `threads.py`, `threadpage.py`, `launch.py`, and any other module where a start by a bare name is found, each by the lines that start something and no others; `upgrade.py` by the one line that looks for `uv`; `tests/test_programs.py` (new), `tests/test_code_rules.py`, and tests whose stand-ins relied on the old search.
**Must not touch:** `pins.py`, `access.py`, `guard.py`, `ui_static/`.

## Depends on

Nothing. Merged before 06 when it is ready by then.
