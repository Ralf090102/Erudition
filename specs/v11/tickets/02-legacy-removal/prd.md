# 02 legacy-removal

Remove the readers of formats older than the current one, and everything that exists only to serve them (plan D2). Runs alone, before the module tickets, because it cuts across them.

Follow `specs/v11/rules.md`; where this file names a removal, it overrides "What must not change".

## What goes

1. **The 0.6.x / v5 `[scopes]` manifest shape**: the reader in `access.py` that turns a `[scopes]` block into accounts and zones, the `[scopes]` defaults and `Scope` plumbing in `manifest.py`/`scope.py` that only that reader feeds, the host key `scope_config_dir` (0.6.x's spelling of `account_config_dir`), and `erudition access migrate`.
2. **The 0.7.3 lock compatibility test**: `tests/test_compat_lock.py`, the `compat` pytest marker in `pyproject.toml`, and any CI step that runs it.
3. **Pre-0.10 upgrade handling** in `upgrade.py`: anything conditional on the installed or target version being older than 0.10.0 (for example `JSON_DOCTOR_SINCE = "0.8.0"` and the branch it guards).
4. **Whatever only those served**: helpers, messages, tests, fixtures, README sections ("Migrating from 0.6.x", the `scope_config_dir` sentence) and WHY paragraphs. Find them by deleting the reader and following what becomes unreferenced; prove each with a grep.

## What replaces it

A manifest that still has a `[scopes]` table, or a host section with `scope_config_dir`, is refused with one `ManifestError`:

`<manifest path>: [scopes] is the 0.6.x format, which erudition 0.12 no longer reads. Install erudition-mcp==0.11.0, run its access migrate command, then upgrade.`

(For `scope_config_dir` the message starts `<manifest path>: scope_config_dir is the 0.6.x key; rename it to account_config_dir.`) It surfaces wherever a manifest error surfaces today (hooks: a ⚠️ line or stderr; commands: the error and a non-zero exit). It is never read as "no access table". Test-first.

## What stays

- `--scope <name>` on hooks, `bootstrap`, `doctor`, `digest` and the `ERUDITION_SCOPE` variable: current.
- The `erudition scope` command (`add`, `show`, `export`): `scope add` is not a pure alias, so by the plan's ruling the command stays.
- `erudition access approve|show|suggest|export|purge`, `zone`, the lock format (schema as it is).
- The summariser (D8).

## Surface change

`specs/v11/oracle/access.txt` loses the `migrate` subcommand. Paste `oracle.py check`'s diff in the report; the coordinator re-records the oracle after confirming the diff is only that.

## May touch

`erudition/` (any module, only for the removals above), `tests/`, `README.md`, `WHY.md`, `pyproject.toml` (the `compat` marker and `addopts`), `.github/workflows/tests.yml` (only a step that runs the compat test), `erudition.example.toml`.

## Must not touch

`specs/` outside nothing (the coordinator records), `scripts/`, `docs/`, `erudition/summarise.py`, `__version__`. No shrinking beyond the removals: the module tickets do that next, and a wider diff here makes their starting point harder to review.

## Edge cases

- A manifest with both `[access]` and `[scopes]`: today's "can't both be present" error is replaced by the new one.
- A lock written by 0.7–0.11 (schema as today) still loads.
- `hooks._mirror_refusal` reads `scope.scope_config_dirs` "from 0.6.x `[scopes]`": that source goes; the lock and the live `[accounts]` remain.
- `bootstrap.scope_config_dir` and `doctor` call it with `{}` for the host: check whether the function is the v5 reader or the current per-account folder lookup before removing anything; only the `scope_config_dir` host key is legacy.
- Error text in `bootstrap`/`doctor` that says "fix claude_md in [scopes]": the table is now `[accounts]`; correct the text and its test (a named change).

## Depends on

01.
