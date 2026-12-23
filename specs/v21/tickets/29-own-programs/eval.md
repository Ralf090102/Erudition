# 29 own-programs: eval

## Checks

1. **Claude-runs, on Windows.** The table of rule 1, before and after: no stand-in in the current folder is run by anything Erudition starts. Each row that ran one before is shown failing first.
2. **Claude-runs, on Windows.** Real entry points, started in a folder with a stand-in `git.exe`, `git.cmd`, `uv.cmd`, `claude.cmd`, `t3.cmd` and `gh.exe`: each hook, `doctor`, `sync`, `upgrade --check`, the MCP server's first answer. None of them runs, and each still finds the real ones on the PATH.
3. **Claude-runs, on each system.** `find`: a name on the PATH, one that isn't, a relative entry and an empty one, a folder of that name, a full path, a path with a folder in it; on Windows `PATHEXT` in capitals and small letters.
4. **Claude-runs.** A program that isn't installed: the words and exit codes of each caller are the ones of before.
5. **Claude-runs.** The code rule fails for a new `shutil.which` and for a new `subprocess.run(["git", …])`.
6. **Claude-runs.** The time of a session start's and a guard's hook is what it was.

## Done when

1 to 6 pass, 1, 2 and 5 shown failing first.
