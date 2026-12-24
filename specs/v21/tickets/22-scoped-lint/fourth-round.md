# 22, a fourth round

Only on the user's word (asked 2026-12-24). The third review and the third run on Windows failed it on the same thing: who is asked and what is opened can still differ.

## What failed

1. **A configured folder that vanishes** (new in the third round): a link in another home's config that is removed and made again in the right moment isn't asked about and is opened (307 of 1,500 tries).
2. **`bootstrap`'s question "Vault path:"** (older, 0.11.0 has it): the answer is never asked who is personal.
3. **`--home "<home> "`** on Windows, also with dots at the end (older): the asking takes it as text, the command resolves it.

## How it would be built

One more question at the point where a command has settled on its folder and before it reads it: `doctor`, `bootstrap`, `upgrade` and lint's `_run_whole` ask about that resolved folder, and one that isn't there counts as a no. The reviewer tried it: every case above is refused, the race too (0 of 1,500). It covers every way in which these commands come to a vault. Four of their tests call `run` from a work shell and need the account said; two canary tests break the asking on purpose and catch the new question.

## Beside it

- **While one note is held, findings about other files are lost or told twice** (Windows; L6, L8, L9, L16). While something is unread, keep the earlier findings of these rules for files still there, and write time 0.0 for the changed files, unless it is the first run. Tried there.
- `"findings": ["x"]` in the state file makes every Stop fail (`lint.py:924` reads it before it is written anew): skip what isn't a finding.
- A traceback on Python 3.11 to 3.13 when the configured vault lies under a closed folder (`named.is_dir()`).
- A write between the look at a file's time and its read: compare the time again after the read.
- Tests for the variants that weren't caught (`_as_opened` and `doctor` don't resolve; the time taken after the read; `kept()` dropped).
- `vault_path = 5` ends in a `TypeError`; after a move `pending`, `digest --stats` and plain `lint` say the account isn't personal, not that the vault is missing.
