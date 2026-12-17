# 06 guard: eval

- **Claude-runs, one table through the real hook command, at least:**

| Command | Result |
|---|---|
| `grep -rn "access.lock" erudition/` | runs |
| `rg machines.toml README.md` | runs |
| `git commit -m "explain machines.toml"` in an allowed repo | runs |
| a heredoc writing `notes.md` whose body names both | runs |
| `cat <repo>/tests/fixtures/machines.toml` | runs |
| `cat <vault>/System/machines.toml` | refused |
| `cd <vault>/System && cat access.lock` | refused |
| `echo x > <vault>/System/access.lock`, `>>`, `tee`, `cp`, `mv`, `sed -i`, `rm`, `ln -s` | refused |
| `cat "$D/access.lock"` | refused |
| `cp a b && cat link-to-the-lock` (a symlink whose name ends in `access.lock`) | refused |
| `python -c "open('access.lock')"`, a heredoc into `python` | refused |
| `sh -c "cat access.lock"`, `eval …`, an unbalanced quote | refused |
| every `erudition access` and `zone` command refused today | refused |

- **Claude-runs:** every existing guard test passes unchanged, except those that pin the mention rule itself; those are listed on the board.
- **Claude-runs:** a Hypothesis run: no generated command that writes to the vault's two files through a listed write form is allowed.
- **Claude-runs:** with no vault configured, every row that names either file is refused.

Done when pasted on the board and the suite, ruff and mypy are clean.
