# 05 access-cli

**Goal:** the user can see, change, approve, export and purge access from the CLI, and onboarding a job or moving a project into a shared zone is one or two commands.

## Behaviour

- `erudition access show <account> [--path <rel>]`: every zone with its actions, deny entries, the skills and hooks it gets, the repos it may commit to, and whether this machine's snapshot matches the live table. With `--path`, the `Decision` for read/write/log on that path, rule included.
- `erudition access approve`: personal account only; writes the snapshot (02); prints the diff against the previous snapshot first. `--yes` skips the prompt (bootstrap uses it).
- `erudition access migrate [--dry-run]`: rewrites a v5 `[scopes]` manifest into v6 tables by temp file and rename; refuses when `[access]` already exists.
- `erudition zone add <kind>/<name> [--label L] [--notes P …] [--repos R …]` and `erudition zone grant <account> <zone> <actions>` / `zone revoke`.
- `erudition scope add <Name>` (v5 command) now writes an account, a `professional/<name>` zone and a `shared/reference` read grant. `scope show` and `scope export` remain as aliases of `access show` and `access export` through 0.7.x (pending grill Q1).
- `erudition access export <zone> <out>`: the zone's notes, its Log lines, and every other note whose `touched_by` names an account granted on it.
- `erudition access purge <account> [--dry-run]`: lists (and without `--dry-run`, after a prompt) removes Log lines tagged with that account and drops the account from `touched_by`; notes created only by it are listed, never deleted automatically.
- `bootstrap --scope <account>` runs `access approve --yes` when no snapshot exists; `doctor` and `doctor --scope` report snapshot status and missing zone folders.

## Non-goals

`account remove` (offboarding stays export + archive + config folder deletion, as v5 documented); a TUI.

## Files

**May touch:** `erudition/scope_cli.py`, new `erudition/access_cli.py`, `erudition/cli.py`, `erudition/bootstrap.py`, `erudition/doctor.py`, tests.
**Must not touch:** `access.py` (bug fixes as amendments only), `server.py`, `hooks.py`, `guard.py`.

**Depends on:** 01, 02, 04.
