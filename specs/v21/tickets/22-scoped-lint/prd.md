# 22 scoped-lint

A work account can lint the notes it may read (D18).

## Behaviour

1. `erudition lint` run by a work account, or with `--scope <account>` by the personal one, lints as that account: the notes its zones let it read, or the given paths among them. A path it may not read, and one that isn't there, get the same line: "not a note this account can lint".
2. **What it may learn.** Every rule sees only the notes and files the account may read:
   - a link to a note it can't see, hidden or missing: "can't be checked from this account" (L7, info, not counted in the exit code);
   - two notes with one name (L6), an unlinked resource (L8), an unused image (L9) count only what it sees, and L8 and L9 are left out, since a note it can't see may use the file;
   - inputs (L16) as the Stop hook's `Reach` has it; L15, L17 and L18 by the words of the note itself, never the terms.
3. Exit code, form and `--json` as for the personal account. A summary line says "as <account>: N notes".
4. The lint at a work session's Stop gives the same findings as the command for the same files (one function).
5. `PERSONAL_ONLY` loses `lint`; an account the lock doesn't hold is refused as everywhere. The guard's lists stay.
6. The closing skill's hand-over line ("lint these from the personal account") goes, for versions that have this; the vault's skill is edited at 23.

## Non-goals

Fixing; the whole vault's rules for an account; the size report of folders it can't read.

## Files

**May touch:** `erudition/lint.py`, `erudition/cli.py`, `erudition/hook_stop.py`, `tests/test_lint.py`, `test_lint_scope.py` (new), `test_hooks_scope.py`.
**Must not touch:** `access*.py`, `guard.py`, `ui.py`, `home.py`.

## Depends on

18, or the last release before it. Beside 19 it shares no product file.
