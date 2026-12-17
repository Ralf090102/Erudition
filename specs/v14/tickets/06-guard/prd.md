# 06 guard

A non-personal account's command may mention `machines.toml` or `access.lock`. It still can't open or change the vault's own.

## Behaviour

1. Today any command whose text holds either name is refused. The new rule: every word of the command that ends in either name is placed as a path (from the working folder the guard already follows, links resolved). The command is refused if one lies in the vault or can't be placed (`$D/access.lock`, a relative path after an unknown `cd`). Otherwise it runs.
2. Quotes don't matter, only whether the word ends in the name: `"access.lock"` as a search pattern is placed in the working folder, which isn't the vault, so it runs. A name inside a longer quoted text (a commit message) isn't a path.
3. A heredoc's body is text, not words, unless the heredoc feeds an interpreter.
4. An interpreter given code inline (`python -c`, `node -e`, `sh -c`, `eval`, a heredoc into one) that names either file is refused, as today. So is a command that can't be split into words and holds either name.
5. When the guard can't tell where the vault is, any mention is refused, as today.
6. The refusal says what to do instead: name the file by its full path outside the vault, or use a file tool.
7. `erudition access …`, `zone …`, `scope add` and the code that writes the lock stay refused, unchanged.

## Non-goals

Loosening anything else in the guard. Commit, push and remote rules stay.

## Edge cases

- Working in the vault folder: a bare `access.lock` pattern is placed in the vault's root, so it is refused there. Fine: work sessions aren't opened there.
- A repo's own test fixture named `machines.toml`: readable and writable.
- A link outside the vault to a file in it: resolved, so refused.
- Windows: both path styles, as the rest of the guard.

## Files

**May touch:** `erudition/guard.py`, `erudition/hooks.py` (the guard's caller passes the vault), `tests/test_guard*.py`, `tests/test_hooks*.py`.

## Depends on

–
