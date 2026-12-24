# 30 powershell-guard

git-guard judges what Claude Code runs in PowerShell, as it does for Bash.

Added on the user's word (2026-12-24), after 28's run on Windows: Claude Code has a tool of its own named `PowerShell`. On Windows it is on by default for claude.ai accounts and its first choice, on macOS and Linux it is opt-in. A hook registered for `Bash` alone never sees it, so no version of Erudition judges a command there.

## Behaviour

1. **Registered for every account, on each system.** A work account's scoped hooks and the personal account's settings run git-guard on `PowerShell` too. The personal one is added by `erudition bootstrap` beside the guard on the merge tools, so no note of the vault has to change. `doctor` says when it is missing. A second `bootstrap` changes nothing.
2. **One reader.** `psread.read(command)` gives the commands PowerShell would run, in the shape `shellread` gives Bash's, so that every rule reads both. It knows: `'…'` with `''`; `"…"` with `` ` `` and `""`, a variable or `$(…)` in it as "not known"; here-strings of both kinds; `` ` `` and its line break; `;`, `|`, `&&`, `||` and new lines; `#` and `<# #>`; `&` and `.` before a command; `{…}` and `(…)`, whose commands are read too; `--%`; names, aliases and parameters in any letters, parameters shortened (`-Rec`) or with a colon (`-Path:x`). The Story's own small reader in `shellfiles.py` goes and uses this one.
3. **The same rules on those commands:** the destructive ones, commits and pushes and the repo they are in, merges, the access commands and files, the page's logins, the vault as a whole. PowerShell's own ways count: `Set-Location`, `Push-Location` and their aliases as `cd`; `$env:NAME = …` and `Remove-Item Env:NAME` as setting and unsetting a variable; `Get-Content`, `Select-String`, `Copy-Item`, `Import-*`, `Get-ChildItem -Recurse` and `[IO.File]::Read…('…')` as opening.
   - What is handed on is read again, three levels deep: `powershell` and `pwsh` with `-Command`, `cmd /c` for its words, `bash -c` by Bash's reader, `Invoke-Expression` of a literal, `Start-Process <program> -ArgumentList …`.
4. **What can't be read is refused for a work account** when its text names what a rule is about, as 28's rule 4 says it, with the way out; `-EncodedCommand` always. The personal account's runs, with a line on stderr.
5. **Ordinary commands pass:** `git commit -m @'…'@` whatever the message says, a mention in a search pattern or a comment, `git -C C:\repo status`.
6. **A second at most** for the whole judgement, as 28's rule 5.
7. **Bash is judged as before:** the same answer for each command, by construction.

**Accepted:** after "Go back" to a version before this one the settings still name `PowerShell`, and the older guard reads such a command as if it were Bash's. It then refuses more than it should for a work account until the newer version is back.

**Small on purpose:** at most 500 new lines in `erudition/`; more needs the coordinator's word, with the reason.

## Non-goals

What the README already says of Bash: a script that hides what it does, a name put together from pieces, an alias or function the command defines itself. A guard on `Remove-Item` (D17). `cmd`'s own quoting beyond plain words. Asking PowerShell's own parser at each command: starting it costs more than the whole judgement may take.

## Files

**May touch:** `erudition/psread.py` (new), `shellfiles.py`, `guard.py`, `hook_guard.py`, `review.py`, `bootstrap.py` and `doctor.py` (the registration only), `tests/test_psread.py` (new), `test_guard*.py`, `test_shellfiles.py`, `test_review_policy.py`, `test_hooks*.py`, `test_bootstrap*.py`, `test_doctor*.py`.
**Must not touch:** `denyrules.py`, `access*.py`, `lint.py`, `ui.py`, `ui_static/`.

## Depends on

28 (its reader's shape and its rules) and 04 (`shellfiles.py`). 27 comes after it, since both change `guard.py`.
