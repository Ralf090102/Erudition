# 02 doctor-json

**Goal:** every doctor run produces a list of check records with stable IDs. `--json` prints those records as schema 1 (see `specs/v7/plan.md`). Text output is rendered from the same records, and the personal account's runs leave a cached result for 05 to read.

## Behaviour

- **Records.** `Report` records `(id, status, subject, detail, fix)` for every check. In text mode it still prints each record **as it is recorded**, so a check that raises leaves the lines before it printed. Tests that call check functions with a `Report` and read stdout keep working: `tests/test_bootstrap_scope.py`, `tests/test_bug_sweep_v6.py`, `tests/test_denyrules.py`. Only `--json` mode buffers. Text lines keep today's order and wording:
  - `✅ <name>: detail`
  - `⚠️ <name>: detail`
  - `❌ <name>: reason → fix`
  - `ℹ️ <name>: detail`

  `<name>` is today's display name, so a text run's output is byte-identical to 0.7.3's, `Vault: <path>` line and scope refusal lines included. Existing tests that assert on text keep passing unchanged.
- **`notes` check fix.** `run_scope` checks an account's writable zone entries with `is_dir()`, which fails an entry that is a file (04 adds such entries). It becomes `exists()`, and the fix text becomes "create them in the vault". A test covers a file entry.
- **IDs.**
  - `doctor.CHECK_IDS` maps each ID to its display name and covers every check in the normal and `--scope` runs: `vault`, `commands`, `version`, `user_config`, `host`, `mcp`, `claude_md`, `skills`, `required_skills`, `settings`, `untracked`, `access`, `zones`, `refusals`, `scope`, `notes`, `hooks`, `deny`, `vault_hooks`, `login`, `git_email`, `credential_helper`, `gh_login`, `identity`.
  - A builder who finds a check not on this list adds it and records that in the PR.
  - Recording an ID that isn't in `CHECK_IDS` raises in tests: an assertion or a `KeyError`, never silently allowed.
- **`subject`.** It is set where one check emits several lines:
  - `commands`: the command name, one record per missing command
  - `identity`: `email` or `gh`
  - any other check that loops: the loop item

  Otherwise it is null.
- **`--json`.** It prints exactly one JSON document to stdout (UTF-8, `ensure_ascii=False`, one trailing newline) and no text lines.
  - It works with `--scope X`, `--vault` and `--home`.
  - Early exits are records too:
    - no vault found: `vault` fail, `"vault": null`
    - not a vault, or a bad manifest: a `vault` fail
    - the shell-scope refusal: a `scope` fail whose detail is the refusal text
  - The exit code is unchanged.
- **Cache.**
  - When the personal account runs doctor without `--home`, text or JSON, it writes the same schema-1 document to `<vault>/.erudition/doctor/<host key>/<account>.json`. `<account>` is `personal`, or the `--scope` argument.
  - The folder is created through `workdir.ensure`, which writes `.erudition/.gitignore`, so git sync never commits the cache. The write is atomic (temp file + replace).
  - A failed write prints one line to stderr and does not change the exit code.
  - No cache is written when:
    - there is no vault, or the vault check failed
    - the shell-scope refusal fired
    - the `--scope` name doesn't match `[a-z0-9][a-z0-9-]*` or isn't an account in the approved lock (no traversal through `--scope ../x`)
- **CLI.**
  - `cli.py`'s `PERSONAL_ONLY` is unchanged: a work account running `erudition doctor --json` gets the same refusal, as plain text, exit 1.
  - `--json` is listed in `--help`.
- **Smoke.** `tests/test_smoke.py` (marker `smoke`, the installed entry point) runs `erudition doctor --json --vault <fixture>`. It parses stdout as JSON, checks the schema (keys, types, statuses, `failed` ↔ any fail, every ID in `CHECK_IDS`), and checks that the exit code matches `failed`.

## Edge cases

- A check that raises inside doctor behaves as it does today. This ticket adds no new exception handling.
- `generated_at` is UTC ISO-8601 with `Z`. Tests freeze or ignore it.
- `vault` holds the absolute path. The cached file lives inside that vault, so it holds no path the reader doesn't already know.

## Files

**May touch:** `erudition/doctor.py`, `tests/test_doctor.py`, `tests/test_doctor_json.py` (new), `tests/test_smoke.py`, `tests/test_bootstrap_scope.py` (only if the `notes` fix changes an asserted line), `README.md` (one line on `--json` under doctor; 07 does the rest).
**Must not touch:** `erudition/cli.py`'s `PERSONAL_ONLY`, `erudition/hooks.py` (05), `erudition/bootstrap.py` (06), `erudition/access_cli.py`.

**Depends on:** none.
