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

## Clarifications (build, 2026-12-08)

- Two writes outside `_write_vault_file` were needed. `server.append_log_line` passes the resolved account to `logline.append_log_line(account=…)`. `pending.py` reads a `(source, account)` tag in a pending line and writes a draft's `account`. Without these, the tag can't be written or survive `resolve_pending`.
- The tag is `(source, account)`, built by `logline.format_line(account=…)` and read by `logline.split_source`. Any comma in a caller's `source` is refused (`source '…' may not name an account`) for every account, the personal one included.
- `touched_by` is written inline and sorted (`touched_by: [tuncarp, zeta]`). A block list is rewritten inline. A personal write leaves the key as it is.
- The interface TOML has no closed list of frontmatter keys, so `touched_by` needs no declaration. `Interface.accounts` (the manifest's non-personal account IDs, None when the manifest can't say) feeds the new lint rule L15: a `touched_by` entry or a Log tag's account that the manifest doesn't declare is an error.
- `LogSpec.allows` matches the part before the comma.
- The digest tags session drafts in a non-personal run. Git lines run only for the personal account and stay untagged.
- From the PR #54 review:
  - Every write carries over the note's recorded `touched_by`, a personal overwrite included. A non-personal account never sets names itself: names it writes into its own zone are dropped, and anywhere else only its own ID is added.
  - Unindented block-list items are read and replaced.
  - The zone is judged on both the written path and the resolved path, so a link into a shared note gets the stamp.
  - A non-personal account's `resolve_pending` edit puts its own tag on the line.
  - L15 runs only on allowed source tags whose account has the ID shape, and it checks pending lines too.
