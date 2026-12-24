# 27 guard-checks

git-guard stops a commit that holds a token of a known form, and stops refusing harmless reads (D17).

## Behaviour

1. **Secrets in a commit.** The guard runs before the command, so it judges what the command would commit, in the repo that `cd` or `-C` names: what is staged, plus what the command itself would add (`git add <paths>`, `-A`, `-u`, `.`, `git commit -a`, `git commit <paths>`). What it can't work out (a path from a variable, `git add -p`, an alias) counts as every change in the working tree, new files that aren't ignored included.
   - A line it would add that holds a token of a known form is refused, with the file, the line and the form, never the token. Known forms are `redact`'s with a prefix of their own: cloud keys, GitHub, PyPI, Slack, private-key blocks; none by randomness alone. Both accounts.
   - A line that ends in `erudition: not a secret` passes.
   - The first 2 MB are read, and the answer says so when there was more. After 1 s the commit is allowed, with a line on stderr; so is one in a repo that can't be told (added 2026-12-25).
2. **Needless refusals.** A work account may name an access file in a command that only reads and that opens no such file: a search pattern, an `awk` pattern without `system`, `getline`, a pipe or a redirect, a commit message, a file of a repo. What opens, writes or could run code on one is refused as before, and what can't be read is refused.
3. A refusal says what to do instead: "write such text with a file tool", or the marker for a line that is no secret.
4. **More ways to start Python** (added 2026-12-24, from 19's review). What is refused in `python -c` is refused as well when `py -3`, `pypy3` or `ipython` runs it, and in a script on standard input (`uv run -`, `python -`), also where the word "python" doesn't stand in the command.
5. **A guard that can't load** (added 2026-12-24, from 09's second review; older). A damaged `guard.py` or `review.py` ends in "git-guard failed (allowing)" for a work account too, since `_run_pre_tool_use` lets every failure through. With an account named in the hook's command it refuses; the personal account's command runs as today.
6. **A search from above the vault** (added 2026-12-24, on the user's word). What a work account is refused for the vault as a whole (28: `grep -r x <vault>`, `cp -r`, `rg` while standing in it) is refused for a folder that holds the vault too: `grep -r x ~`, `cd ~ && rg x`, `cp -r ~ /tmp/x`. The same programs and the same reader, only the folder is another. The refusal says to name the folder that is meant. It passes when what it reads leaves the vault out (`rg x ~/projects/app`, a list of other folders), and a listing (`ls ~`, `find ~ -name x`) passes as for the vault. The personal account's runs as today. (2026-12-25, after the review:) only a program known to take in a whole folder is judged by the folder it is given; `curl http://localhost/`, `docker exec app ls /` and `chmod 700 ~` name one and read nothing of the vault.

## Non-goals

A guard for `rm -r`, SQL or cloud commands; an "ask" answer; a commit made outside Claude Code.

## Files

**May touch:** `erudition/hooks.py` (5), `erudition/guard.py`, `erudition/hook_guard.py`, `erudition/redact.py` (naming a form), `tests/test_guard*.py`, `test_redact.py`, `test_hooks*.py`.
**Must not touch:** `lint.py`, `access*.py`, `ui.py`, `ui_static/`.

## Depends on

19, 28 and 30 (`guard.py`). Its rules hold for PowerShell's commands as well, through 30's reader.
