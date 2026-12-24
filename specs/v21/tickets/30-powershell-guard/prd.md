# 30 powershell-guard

git-guard judges what Claude Code runs in PowerShell, as it does for Bash.

Added on the user's word (2026-12-24), after 28's run on Windows: Claude Code has a tool of its own named `PowerShell`. On Windows it is on by default for claude.ai accounts (always, without Git Bash) and its first choice; on macOS and Linux it is opt-in. A hook registered for `Bash` alone never sees it, so no version of Erudition judges a command there.

## Behaviour

1. **Registered for every account, on each system.** `PowerShell` is a row of its own in a work account's scoped hooks; the `Bash` row stays as it is, so settings of an older version gain one group and none doubles. The personal account's is added by `erudition bootstrap` beside the guard on the merge tools, and only when no group that runs git-guard covers the tool already, as Claude Code reads a matcher: a name, a list (`Bash|PowerShell`), `*`, an empty one, none, or a regex. `doctor` says when it is missing. A second `bootstrap` changes nothing.
2. **`tool_name == "PowerShell"` alone selects the reader.** Each rule takes the reader it is given (today they call `shellread` by name in seven places). For such a command none of 0.20.0's checks of the raw text runs, since they would refuse a commit message that quotes a force push; what they are for is judged on what the reader gives. A Bash command is judged exactly as before.
3. **`psread.scripts(command)` gives `shellread.Script`s,** with `unread` where it couldn't read. It may add to `shellread.Command` what PowerShell needs (a comma list, the depth of blocks, a hidden or merged error stream). It reads as PowerShell 7 does:
   - `'…'` with `''`; `"…"` with `` ` `` and `""`, a variable in it as "not known", the commands of a `$(…)` in it read too; here-strings of both kinds. **Curly quotes are quotes** and an en dash can start a parameter, as PowerShell has it; `’` ends a `'…'`.
   - `` ` `` and its line break; `;`, `|`, `&&`, `||`, new lines; `#` and `<# #>`; redirects; comma lists; `--%`.
   - `$x = <command>`; the bodies of `if`, `foreach`, `while`, `try`, functions and script blocks; `$(…)`, `@(…)` and `(…)`; `&` and `.` before a command, with a quoted path too. A string that is a whole statement is text.
   - Names, aliases and parameters in any letters, a parameter shortened (`-Rec`) or with a colon (`-Path:x`).
4. **The same rules on those commands:** the destructive ones, commits and pushes, merges, the access commands and files, the page's logins, the vault as a whole. Any word that names a protected file counts, as in 28, whatever the command is called; for `Get-ChildItem -Recurse`, `Select-String` and `Copy-Item -Recurse` the folder counts as it does for `ls -R`, `grep -r` and `cp -r`.
   - **Moves:** `Set-Location`, `Push-Location`, `cd`, `sl`, `chdir` are given to the rules as `cd <path>`, on Windows with `/`. PowerShell 5.1 has no `&&`, so an ordinary commit is `cd C:\repo; git commit …`: after `;`, a new line or `if ($?)` both the folder before and the one after must allow it. A move inside `{…}`, `(…)` or `$(…)` counts for what follows, since PowerShell has no subshell. `git -C C:\repo` is placed as `git -C C:/repo` is.
   - **Variables:** `$env:NAME = …` is given as `export NAME=…`, `Remove-Item Env:NAME` as `unset NAME`.
   - **Code that is handed on** is read again, three levels deep: `powershell` with `-Command` or without it, `pwsh` with `-Command` (its first bare word is a file), `Invoke-Expression` of a literal, `bash -c` by Bash's reader with and without its inner `"` (5.1 drops them), `cmd /c` split at `&`, `&&`, `||` and `|`, its `cd /d` a move, `Start-Process` with `-ArgumentList` and `-WorkingDirectory`.
5. **What can't be read is refused for a work account** when its text, without quotes and backticks but with its backslashes, names what a rule is about (28's rule 4), with the way out; `-EncodedCommand` always, `Invoke-Expression` of anything but a literal by the same measure. The personal account's runs, with a line on stderr.
6. **Ordinary commands pass:** `Set-Location C:\repo; git commit -m x` in a repo the account may write, `git -C C:\repo commit`, `git commit -m @'…'@` whatever the message says, a mention in a search pattern or a comment.
7. **A second at most** for the whole judgement, as 28's rule 5.

**Accepted:** after "Go back" to a version before this one the settings still name `PowerShell`, and the older guard reads such a command as if it were Bash's. Until the newer version is back it refuses more than it should: for a work account what it can't read, and for both accounts a here-string message that quotes a destructive command.

**The other readers stay two:** the Story's in `shellfiles.py` goes and uses this one, since 04's needs the same comma lists and blocks. 15's, which rewrites PowerShell as Bash to ask only "was a folder named", stays.

**Small on purpose:** at most 500 new lines in `erudition/`; more needs the coordinator's word, with the reason. If it doesn't fit, forms go in this order and then count as unreadable, so they are refused when they name what a rule is about: `Start-Process`, then `cmd /c` beyond one command.

## Non-goals

What the README already says of Bash: a script that hides what it does, a name put together from pieces, `& $x`, an alias or function the command defines itself, commands a skill injects (they reach no `PreToolUse` hook, in Bash either). A guard on `Remove-Item` (D17). Asking PowerShell's own parser at each command: starting it costs more than the whole judgement may take.

## Files

**May touch:** `erudition/psread.py` (new), `shellread.py` (fields of `Command` only), `shellfiles.py`, `guard.py`, `hook_guard.py`, `review.py`, `bootstrap.py` and `doctor.py` (the registration only), `tests/test_psread.py` (new), `test_shellread.py`, `test_guard*.py`, `test_shellfiles.py`, `test_review_policy.py`, `test_hooks*.py`, `test_bootstrap*.py`, `test_doctor*.py`.
**Must not touch:** `denyrules.py`, `access*.py`, `lint.py`, `memoryuse.py`, `ui.py`, `ui_static/`.

## Depends on

28 (its reader's shape and its rules) and 04 (`shellfiles.py`). 27 comes after it, since both change `guard.py`.

The spec was read by a critic on 2026-12-24 (14 gaps, all taken in). One of them was a fault of today's version and was fixed at once, for 0.21.0: on Windows a hook read its input in the machine's old code page, so a command with a curly quote ran unjudged for the personal account and was refused for a work account.
