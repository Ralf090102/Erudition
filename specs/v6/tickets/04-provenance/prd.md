# 04 provenance

**Goal:** what a non-personal account writes outside its own professional zone says which account wrote it, and every Log line it writes carries its account, so 05 can export or purge by account.

## Behaviour

- **Notes (Q9, Q14):** a note created or changed through `_write_vault_file` by a non-personal account, when the note's zone is not `professional/<account-id>` (the account's own zone, by ID; a second professional zone the account is granted counts as "not own"), gets frontmatter `touched_by: [<account>]` (set union, sorted). A note without frontmatter gets one holding only that key. Writes inside its own professional zone and all personal writes never add or change the key.
- **Log lines (Q8):** every Log line a non-personal account appends, by `append_log_line` or the digest, carries the account in its source: `(manual, tuncarp)`, `(auto:session@win, tuncarp)`. The account comes from the resolver (02), never from the caller: a `source` argument containing a comma is refused. `logline.py` parses `(source[, account])` and formats both; lint's `LogSpec.allows` (`interface.py`, fnmatch) matches the source part only, so tagged lines raise no L5 warning. A tagged pending draft keeps its tag when the personal account approves or edits it through `resolve_pending`. Personal lines stay `(manual)` / `(auto:…)`.
- The stamp goes into the same atomic write, under the same lock, as the change.
- Lint: an account ID in `touched_by` or a Log source that the manifest doesn't declare is an error; the note-interface TOML declares `touched_by` as an allowed frontmatter key.

## Non-goals

Per-line provenance in note bodies other than Log lines; git commit metadata; dates on stamps.

## Edge cases

- A personal edit of a note with `touched_by` keeps the key.
- A Log line for a project in the account's own zone still gets the tag (Dailies sit in the personal zone).
- Old `(manual)` lines written by the work account before v6 stay untagged; 05's purge says so in its report.

## Files

**May touch:** `erudition/server.py` (`_write_vault_file` only), `erudition/logline.py`, `erudition/digest.py` (source tag only), `erudition/lint.py`, `erudition/interface.py`, tests.
**Must not touch:** `access.py`, `hooks.py`, `guard.py`, `scope_cli.py`.

**Depends on:** 03.
