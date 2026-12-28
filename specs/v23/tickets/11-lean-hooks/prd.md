# 11 lean-hooks

The guard before each shell command and the hook at each message load only what they use (D13).

## Why

`git-guard` takes 104 ms, of which its check is 1.6 ms. The rest is Python's start (22 to 27 ms) and loading: the standard library about 27 ms, 40 dataclasses about 20, 93 regular expressions about 8 to 13, our own code. A first try on a busy Mac, by crude means, took 38% off the guard's own time, which would be about 70 ms on a quiet one. What is still missing to 65 has to come from modules that an ordinary command doesn't need at all.

`prompt` takes 0.27 s, of which two thirds go into loading the page (`threadpage`, `home`, `sessions`, `shellfiles`, `bootstrap`), because the one function that says which project a folder belongs to (`threadpage.project_of`) lives there.

## Behaviour

1. **`git-guard` on an ordinary command:** 65 ms at the median through the launcher, on the Mac with nothing else going on.
2. **`prompt` on a message that no hint matches:** 0.15 s at the median. It loads no module of the page.
3. **The same verdicts in the same words.** No rule, no limit and no message changes. What a command needs that is judged more closely (a commit, git in another repo, PowerShell, an MCP merge) is loaded when it comes to that.
4. **Whatever doesn't load refuses a work account's command,** also when it is only loaded in the middle of the judgement: an `ImportError`, a `SyntaxError` of a cut-off file and a missing file end as they do since v22/02 when the guard's own code doesn't load, with the same sentence. For the personal account they allow with the one line, as today. **`git_guard` has two catches, and each does the wrong thing to one of the accounts** once a module is loaded inside it:
   - **one allows** (a failure of `guard.check` sets `ALLOW` and drops the second check). It is meant for a fault in judging a command; the imports at the start stand outside it. A module that is now loaded inside it must not end there for a work account: a forced push would pass.
   - **one blocks** (a failure round `_account_guard`), whichever account it is. A module such as `review` that is now loaded inside it must not end there for the personal account: the user's own commands would stop.
   - **The search of a commit for tokens is the one exception,** as today and as the README says: a commit that couldn't be searched, `redact` not loading among the reasons, goes ahead with its line, for both accounts.
5. **What each of the two loads is written down** in a test, as a list of modules for `git-guard` on `Bash` and for `prompt`. A module that joins fails the test, which says that each command and each message pays for it.
6. It holds for Python 3.11 to 3.15. What only a new Python can do (loading a module when it is first used) may be used where it is there; the older ones aren't slower than before.
7. What moves to another module keeps one home: no second copy, no name kept for old callers inside Erudition.
8. `session-start`, `stop` and `thread-filter` gain what they gain; they have no target here.

**If 65 ms isn't reached** with the verdicts and rule 4 whole: up to 75 ms the ticket goes on, and the number and what is missing to 65 are written down and told to the user (their word of 2026-12-29). On the PC that is 72% of its own number, the same share. Above that the ticket stops and goes to the user with the numbers. A resident guard isn't built.

## Non-goals

A resident process; a compiled guard; a change to the launchers beyond the options they give Python; fewer checks.

## Files

**May touch:** in `erudition/`: `access.py`, `cli.py`, `config.py`, `dailynote.py`, `git_utils.py`, `guard.py`, `hook_account.py`, `hook_guard.py`, `hook_inputs.py`, `hooks.py`, `inputs.py`, `interface.py`, `lint.py`, `logline.py`, `manifest.py`, `pins.py`, `projectnote.py`, `psread.py`, `review.py`, `sessionrepo.py`, `shellread.py`, `syncing.py`, `threadpage.py`, `vault.py`, `launcher/posix.sh`, `launcher/windows.py`; `tests/test_hooks.py`, `tests/test_hook_inputs.py`, `tests/test_hook_net.py`, `tests/test_launcher.py`, `tests/test_guard_powershell.py`, `tests/test_code_rules.py`, and any test that names a function which moved; `CLAUDE.md`.
`erudition/ui.py` only where it calls a function that moved (`threadpage.project_of`).
**Must not touch:** `erudition/bootstrap.py`, `erudition/denyrules.py`, `erudition/redact.py`, `erudition/ui_static/`.

## Depends on

08, 10 (`ui.py`).
