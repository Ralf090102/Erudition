# 22 scoped-lint

A work account can lint the notes it may read (D18).

## Behaviour

1. `erudition lint` run by a work account, or with `--scope <account>` by the personal one, lints as that account: the notes its zones let it read, or the given paths among them. A path it may not read, and one that isn't there, get the same line: "not a note this account can lint". Its vault and manifest come from `config.from_machine`, never from an `erudition.toml` in the working folder (05, rule 11).
2. **What it may learn.** Every rule sees only the notes and files the account may read:
   - a link to a note it can't see, hidden or missing: "can't be checked from this account" (L7, at the new level `info`, which `counts` keeps apart: it is neither an error nor a warning and doesn't change the exit code);
   - two notes with one name (L6) counts only what it sees;
   - an unlinked resource (L8) and an unused image (L9) are left out, since a note it can't see may use the file;
   - inputs (L16) as the Stop hook's `Reach` has it; L15 by the words of the note itself.
3. Exit code and form as for the personal account. A summary line says "as <account>: N notes".
4. The lint at a work session's Stop gives the same findings as the command for the same files (one function).
5. `lint` leaves the list in `cli.py` that only the personal account may run; an account the lock doesn't hold is refused as everywhere. The guard's lists stay.
6. The closing skill's hand-over line ("lint these from the personal account") goes, for versions that have this; the vault's skill is edited at 23.
7. (Added 2026-12-24, from the reviews.) One config folder can be the personal account's in one vault and a work account's in another. `lint`, `doctor`, `bootstrap`, `pending`, `upgrade` and `digest --stats` run as the personal account only where every vault concerned says so: this machine's own and the one the command opens. A configured vault that isn't there holds nothing and says nothing, so the config of a moved vault can still be mended; a folder that is left there without a lock says no, so the refusal asks for nothing to be left. Each command asks again about the folder it has settled on, right before it opens it, and there a folder that is gone, or a path that has become a link, is a no. A vault without an approved lock says it of no folder but Claude Code's own default: the first approval of a second vault is made without `CLAUDE_CONFIG_DIR`.
8. (Added 2026-12-24, from the reviews.) A note that can't be read is named, the exit code is 1, and at a Stop what was found in it before still stands, as does what it decides about other files (L8, L9, L16). A Stop with such a note takes about a second more.

## Non-goals

Fixing; the whole vault's rules for an account; `--json`; L17 and L18 (21); the size report of folders it can't read.

## Files

**May touch:** `erudition/lint.py`, `erudition/cli.py`, `erudition/hook_stop.py`, `erudition/doctor.py` (the path it finds is the one that is asked), `tests/test_cli_account.py` (new), `tests/test_lint.py`, `test_lint_scope.py` (new), `test_hooks_scope.py`.
**Must not touch:** `access*.py`, `guard.py`, `ui.py`, `home.py`.

## Depends on

18, or the last release before it. Beside 19 it shares no product file.
