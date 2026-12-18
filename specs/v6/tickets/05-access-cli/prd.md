# 05 access-cli

**Goal:** the user can see, change, approve, export and purge access from the CLI; onboarding a job is one command, and moving a project into a shared zone is a scanned grant plus an approve.

## Behaviour

- `erudition access show <account> [--path <rel>]`: zones with actions, deny entries, skills and hooks it gets, repos it may commit to (folder names and remote prefixes), whether the lock matches the live table, and refusal counts for the last 7 days by rule with the top 5 paths (from 03's log; Q18). With `--path`, the full `Decision` for read/write/log on that path. Personal account only; a non-personal caller is refused. `doctor --scope` run from a non-personal account prints refusal totals only (no rules, zones or paths).
- `erudition access approve [--yes]`: personal account only (02's resolver, transcript-free: an unset or `~/.claude` `CLAUDE_CONFIG_DIR`; 06's git-guard also blocks it from a work shell). Prints the diff between the live table and the current lock, one line per change (`+ grant tundra shared/kestrel read,write,log`, `- zone shared/smoke`, `~ remotes professional/tundra …`), or `first approval`; asks; then `write_lock` (02) and calls `denyrules.regenerate(vault, table, lock_sha, host)` once per non-personal config folder on this machine. Other machines pick the lock up by git pull (Q10).
- **Prompts without a TTY:** `approve`, `purge --apply` and a scan with hits, run without a terminal and without `--yes`, exit 2 with `rerun with --yes` and change nothing.
- **Editing `machines.toml`:** `migrate`, `zone …` and `scope add` edit the file textually (insert or replace whole tables, as `bootstrap._insert_into_section` does), keeping comments, host sections and key order; temp file + rename.
- `erudition access migrate [--dry-run]`: v5 `[scopes]` → v6 tables in `machines.toml`, by temp file and rename; refuses when `[access]` exists. Prints the next step: `erudition access approve`.
- `erudition zone add <kind>/<name> [--label L] [--notes P …] [--repos R …] [--remotes U …]`, `erudition zone grant <account> <zone> <actions>`, `erudition zone revoke <account> <zone> [<actions>]`. Each edits `machines.toml` only; the change reaches non-personal accounts after `access approve`.
- **Pre-share scan (Q19):** `zone add` with kind `shared`, and `zone grant` on a `shared/*` zone, scan every note path in the zone and every repo it claims, before writing anything:
  - `deny_terms`; email addresses; phone numbers (7+ digits with separators);
  - the H1 and file name of the notes `scripts/transcript_grep.py` treats as personal today (`02-Areas`, `05-Self`, top-level `00-Inbox`, project folders), **minus the notes and repo being shared** (otherwise sharing Kestrel would always hit on "Kestrel"); that list moves into `erudition/terms.py` so both use it;
  - files named `.env*`, `*.pem`, `*.key`, `credentials*`, `id_rsa*`;
  - for repos: tracked files (`git ls-files`) and the last 50 commit messages.
  Hits print as `path:line: <kind>: <matched text>`. With hits and no `--yes`, exit 1 and change nothing.
- `erudition scope add <Name>` (kept, Q6) writes an account `<name>`, a `professional/<name>` zone with its notes folders, and a `shared/reference` read grant (creating `shared/reference` with v5's default list when it doesn't exist), then tells the user to run `access approve`. `scope show` and `scope export` alias `access show` and `access export` through 0.7.x.
- `erudition access export <zone> <out>`: the zone's notes; its Log lines; every note whose `touched_by` names an account granted on the zone.
- `erudition access purge <account> [--apply]` (Q15): reports the account's tagged lines in every Daily's `## Log` and `## Log (pending)`; the notes whose `touched_by` names it; the subset "touched only by <account>"; and the count of untagged lines on projects in the account's zones dated before the lock's first `approved_at` (pre-v6 lines it can't attribute). `--apply`, after a prompt, removes the tagged lines and drops the account from `touched_by`; notes are listed, never deleted.
- `bootstrap --scope <account>` refuses when the lock has a problem, pointing to `access approve`; `doctor` and `doctor --scope` report lock status, missing zone folders and refusal counts.
- **`scripts/transcript_grep.py`** moves from `--scope` (v5 `manifest.scopes`) to `--account <id>` on the v6 table: every zone the account can read and every project it can log count as visible; folder names under `projects_root` are not terms (they are visible by design, plan.md).
- **Deny-rule interface for 06:** 05 creates `erudition/denyrules.py` with the final signature `regenerate(vault, table, lock_sha, host) -> list[Change]` returning `[]`; 06 fills in the body. No other module defines deny rules.

## Non-goals

`account remove`; a TUI; scanning on `zone grant` to a professional zone.

## Files

**May touch:** `erudition/scope_cli.py`, new `erudition/access_cli.py`, new `erudition/terms.py`, new `erudition/denyrules.py` (signature and stub only), `scripts/transcript_grep.py`, `erudition/cli.py`, `erudition/bootstrap.py`, `erudition/doctor.py`, tests.
**Must not touch:** `access.py` (bug fixes as amendments only), `server.py`, `hooks.py`, `guard.py`.

**Depends on:** 01, 02, 03 (refusal log), 04.

## Clarifications (build, 2026-12-09)

- **Approve and deny rules.** `access approve` calls `denyrules.regenerate(vault, table, lock_sha, host)` once. Looping over this machine's non-personal config folders is `regenerate`'s job (06), so "once per non-personal config folder" holds without a second loop here.
- **Exit codes.** With hits, a scan run without a terminal and without `--yes` exits 2 (`rerun with --yes`), like `approve` and `purge --apply`. In a terminal, answering anything but `y` exits 1 and changes nothing. That is the eval's "exit 1" case, tested through a pseudo-terminal and skipped on Windows.
- **Pre-share scan.**
  - Account IDs are never personal terms, alongside the shared notes and the repo names. Otherwise a `touched_by: [tundra]` stamp in the shared notes always hits on the `Tundra` project title.
  - ISO dates are blanked before the phone check, because `2026-12-09` has 8 digits with separators.
  - A claimed repo that is missing or isn't a git repository is reported as a hit (`not scanned`), never skipped.
- **`scope` aliases.**
  - `scope show <n>` is `access show <n>`, and `scope export <n> --out D` is `access export professional/<n> D`.
  - `scope add` on a v5 `[scopes]` manifest refuses and points to `access migrate`.
  - `scope add` creates `shared/reference` with `Memory/writing.md` and `Templates`, v5's README default list.
  - Account ID rules apply to the name: lowercase ASCII and not `personal`, `foreign` or `skills`.
- **Migrate.**
  - Comments inside the removed `[scopes]` tables go with them. Every other row, `[hosts.*]` included, stays byte for byte.
  - The new tables are appended at the end of the file.
  - The migrated table must give the same `canonical()` bytes as the v5 reading, or nothing is written.
- **Purge.** The "first approval" date is the commit that first added `System/access.lock` (git), else the lock's `approved_at` in local time.
- **Bootstrap and doctor.**
  - `bootstrap --scope` and `doctor --scope` build the account from the approved lock, never the live manifest, so an unapproved edit doesn't reach the account folder. Its write zones become `notes`, its read-only zones `shared`, and its config folder is this host's.
  - A lock problem refuses with the `access approve` hint.
  - `doctor` (personal) adds `access`, `zones` and `refusals` lines, only when the manifest has `[access]` or a lock exists, so a v5 vault's output is unchanged.
  - `doctor --scope` shows the per-rule refusal counts only to the personal account.
- **`access show`.** With no valid lock, it says `Lock: missing: run erudition access approve` instead of comparing tables. `approval_line` returns None for a v5 vault without a lock, which would have read "matches".
- **README test.** `tests/test_readme_examples.py::test_every_scopes_command_runs_as_shown` is a strict xfail. The README's v5 Scopes section no longer matches the aliases, and 08 rewrites both.
- From the PR #55 review:
  - `zone grant` and `revoke` edit an account only when it is one plain `[accounts.<id>]` table. Sub-tables, `[[…grants]]`, an inline table or dotted keys are refused with "edit it by hand". A TOML error is a refusal, not a traceback.
  - `export` (and the prescan) keep a file only when its link-resolved path is under the same zone entry. Symlinked notes are skipped in the `touched_by` walk. A note that isn't UTF-8 is read with replacement characters.
  - `scope add` creates folders only when the `professional/<n>` zone's notes are the standard pair. An existing zone with other notes is reported as it is and gets no new folders.
  - `approve` with nothing to approve still calls `denyrules.regenerate`, so a crash after `write_lock` is mended by a rerun, and a machine that pulled the lock builds its own rules.
  - Manifest edits keep the file's line endings and put their temp file in `.erudition/` (`dailynote.write_atomic`). A table that `zone grant`/`revoke` rewrites loses its own comments, as the docstring now says.
  - `terms.py` no longer names the private vault or carries personal phrases. The fixed phrases moved back to `scripts/transcript_grep.py`.
  - Declined: moving `ALLOWED_NAMES` into the manifest. It is the tool's own allowlist, and the eval needs none.
- CI's bootstrap-smoke job now checks that `bootstrap --scope` refuses before `access approve`, then approves and builds the account folder.
- `_confirm` treats end of input at the prompt as no terminal (exit 2), because Windows reports `NUL` as a terminal (found by Windows CI on PR #55).
