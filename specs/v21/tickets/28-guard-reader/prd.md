# 28 guard-reader

git-guard reads a command as the shell does, and refuses a work account's command where it can't.

Split from 05 on the user's word (2026-12-23), after two reviews: 05's guard part had grown to 830 new lines that imitate bash, and each review found another form. What was built is on `v21/28-guard-built` (head 62a0675): take from it what fits, its tests above all.

## Behaviour

1. **Never looser than the released guard.** Its checks (0.20.0) stay as they are, on the command as it came. Everything below only adds refusals, so what is refused today is refused tomorrow, by construction and not by care. (27 loosens what the user approved.)
2. **One reader.** `shellread.read` gives the commands a shell would see: words with their quotes composed (`user.name="T"`, `'a'\''b'`), a backslash and its line break joined where bash joins them (`\n` and `\r\n`: where the two readings of `\r\n` differ, both are judged), heredocs, comments and substitutions. What a command hands to a shell as code is read again by the same reader, as deep as three levels: `bash`, `sh`, `zsh` or `dash` with `-c` (also `-lc`), `eval`, a heredoc, here-string or pipe of a literal into a shell, `env -S`, `xargs`, `tmux`, `screen`. No second imitation of bash is written beside it.
3. **Every rule judges every command the reader gives**, beside today's check of the raw text: the destructive ones, commits and pushes, where a repo pushes, access commands (as `uvx erudition-mcp… access …` and `python …/erudition/__main__.py access …` too), the access files, the review policy (`review.py`), and the page (6). A `cd` counts as today, but one after `||` or `|` leaves the repo unknown.
4. **What can't be read is refused, for a work account.** Code for a shell that isn't literal (a variable, a substitution), is deeper than three levels, or doesn't close, is refused when its text, with quotes, backslashes and line breaks taken out, names what a rule is about: `git` with one of the guarded subcommands, `gh`, `erudition` with `access`, `zone`, `scope` or `ui`, an access file or a page file. The refusal says why and what to do: "write it without nesting, or as separate commands". The personal account's runs as today. Code for Python or Node isn't covered by this rule, but by today's.
5. **A second at most.** The whole judgement, `review.py` and the questions to git included, ends within a second on this Mac, or the command is refused for a work account ("too much to judge at once") and runs with a line on stderr for the personal account. A git or a disk that doesn't answer is said as that ("run it again"), after about 3.2 seconds, as waiting for them doesn't count towards the second, and a rule that ends the program refuses as one that fails does. One limit holds it, for all rules: neither a rule's own cap nor the hook's time limit is what saves us.
6. **The page of another account** (05's old item 12). A work account is refused `erudition ui` (also as `python -m erudition ui`, `uv run`, `uvx`) with `CLAUDE_CONFIG_DIR` unset or changed, and a command that opens the vault's `ui.json` or `ui-logins.json`: by name, by a name that is partly a variable or a glob, glued to an option (`-f<path>`, `-T<path>`), by `find -name 'ui*'`, or through the `.erudition` folder as a whole. The folder's other files, named one by one, stay readable. (Added 2026-12-24.) A `find` is one of them when it would hand that folder, `ui.json` or `ui-logins.json` to a program (`-exec`, `-ok`, `-delete`, a pipe into one that opens what it is given, a substitution); its expression is worked out as `find` does it, and a test the guard doesn't know may hold or not. One that only lists passes, as does one that leaves the three out in whatever way. From a folder nobody knows it is refused only when a pattern spells `.erudition` out. (Reworked in the fourth round.) A mention in a search pattern (`pytest -k` too), a commit message or a repo's file passes; `erudition ui` as itself works as before.
7. **The vault as a whole.** A work account reads the vault through its tools. A command that names the vault's own folder as an argument or a glob over it (`grep -r x <vault>`, `cp -r`, `tar`, `rsync`), or that reads recursively without a path while it stands in it (`rg`, `grep -r`, `find`, `ls -R`, `tree`), is refused. `cd`, `git -C` and erudition's own commands may name it.
8. `review.py`: `GH_REPO` and a GraphQL merge are read from the same commands, over several lines too, and a checkout outside `projects_root` is judged by `denyrules.origin_of`.

**Small on purpose.** `guard.py`, `shellread.py` and `review.py` together grow by at most 500 lines against `main`; more needs the coordinator's word, with the reason. (574 with the third round, on that word: 34 of them read what a `find` pattern means. 726 with the fourth, not agreed yet: 46 of those lines went, and `find`'s whole expression is worked out in their place.)

## Non-goals

Stopping a script that hides what it does: a file it writes and runs, a copied program, a path or a command put together from pieces (`$cmd`, `$P/ui.json`), `xargs erudition` with its words from a pipe, `exec -c`, another language's own environment, dotglob and extglob. The README says that such a one gets through. Loosening anything (27). Secrets in a commit (27).

## Files

**May touch:** `erudition/guard.py`, `shellread.py`, `hook_guard.py`, `review.py`, `tests/test_guard*.py`, `test_shellread.py`, `test_review_policy.py`, `test_hooks*.py`.
**Must not touch:** `denyrules.py`, `access*.py`, `redact.py`, `commands.py`, `sessions.py`, `ui.py`, `ui_static/`.

## Depends on

05 (`denyrules.origin_of`). It shares no file with 02, 25, 03 or 04, and runs beside them. It ships in 0.21.0 when it has passed before 06 starts, else in 0.22.0; 06 doesn't wait. 27 comes after it.
