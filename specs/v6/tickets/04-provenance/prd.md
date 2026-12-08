# 04 provenance

**Goal:** anything a non-personal account writes says which account wrote it, in the note itself, so 05 can export or purge by account.

## Behaviour (formats pending grill Q3/Q4)

- A note created or changed through `_write_vault_file` by a non-personal account gets frontmatter `touched_by: [<account>]` (set union, sorted). Notes without frontmatter get one with only that key. Personal writes never add or change it.
- Log lines appended by a non-personal account, by `append_log_line` or by the digest, carry the account in the source tag: `(manual, tuncarp)`, `(auto:session@win, tuncarp)`. `logline.py` parses both forms; personal lines are unchanged.
- `str_replace_in_note` and `append_to_note` from a non-personal account update `touched_by` as part of the same atomic write, under the same lock.
- Lint: an unknown account ID in `touched_by` or a Log tag is an error.

## Non-goals

Per-line provenance inside note bodies other than Log lines; git commit metadata.

## Edge cases

- A personal edit of a note with `touched_by` leaves the key as is.
- A note the user edits in Obsidian while a work write lands: the atomic write rules from v4 apply; the stamp is in the same write.

## Files

**May touch:** `erudition/server.py` (`_write_vault_file` only), `erudition/logline.py`, `erudition/digest.py` (tag only), `erudition/lint.py`, `erudition/interface.py`, tests.
**Must not touch:** `access.py`, `hooks.py`, `guard.py`, `scope_cli.py`.

**Depends on:** 03.
