# 08 one loader

A cleanup after the release, with no new behaviour: one place that loads the config, the manifest and the note interface, and `hooks.py` split into its steps. v20 (the context load tree) adds work to the hooks and reads projects from notes, so both areas come first. The user approved the shape and an unattended build on 2026-12-22.

## What differs today, and stays

`load_config`, `load_manifest` and `load_interface` are called apart in 20 modules. The calls differ in three ways:

1. **The working folder.** `load_config()` reads `./erudition.toml` before the user-level file, and a session can write that file. The hooks of a work account, the repo hooks, the page and the deny rules skip it (`in_cwd=False`). The vault's own session hooks take `$CLAUDE_PROJECT_DIR` for the vault.
2. **The manifest's place.** Callers that hold a config follow its `manifest_path`. `access`, `bootstrap`, `upgrade`, `lint --vault`, the context settings, the deny rules and git-guard's `projects_root` hold only a vault and read `System/machines.toml`, where the first two also write. `doctor` checks that file too, but publishes a machine's health by the config's `manifest_path`, which it is given without a config.
3. **The moment.** The personal session-start pulls the vault and then reads the manifest and the interface again for the note, the Dashboard and the digest, so the pulled ones count there. The version pin and the host are judged by the manifest from before the pull, for every account. The server and the page read them for each call.

## The loader

- `config.py` gets three named sources, and its callers must pick one: `from_working_folder()`, `from_project_folder()`, `from_machine()`. Each keeps today's resolution for its callers (table below).
- `vault.py` (new) holds `Vault`: one reading of what a vault declares. `Vault.of(config)` takes the manifest from where the config says; `Vault(path)` from `System/machines.toml`, or from the place it is given (`doctor`'s publishing, `lint`). `.manifest` and `.interface` are read on first use and kept; an error is raised at that moment as `ManifestError` or `InterfaceError` and is not kept.
- Each hook step and each request makes its own `Vault`, so files are read at the moments they are read today. The two steps that read the manifest twice (the session note, and the Dashboard at a Stop) make two. A longer-lived holder keeps the config, not a `Vault`.
- A new code rule (R6 in `tests/test_code_rules.py`) refuses a call of the three loaders anywhere else in `erudition/`.

| Source | Callers |
|---|---|
| `from_working_folder` | the MCP server, `lint`, `digest`, `pending`, `access`/`zone`/`scope`, the account check of the CLI, the ticket gate, the personal session-end |
| `from_project_folder` | the vault's own session-start and stop; which vault's lock names a hook's account, when no vault is configured |
| `from_machine` | repo-start, repo-stop, every hook run as a work account, the page |
| `from_machine(vault)`: this vault unless `ERUDITION_VAULT_PATH` names another, the other keys from the machine's config | the deny rules |
| `configured_vault_path`, unchanged | which vault's lock names a hook's account; which vault the memory mirror copies |

## The split

| Module | Holds |
|---|---|
| `hooks.py` | dispatch: stdin, `--scope`, the hook tables, exit codes, the thread filter's runner, telling the page |
| `hook_account.py` | which vault and account a hook runs as, and what its errors may say |
| `hook_start.py` | session-start, personal and scoped |
| `hook_stop.py` | stop, personal and scoped: memory mirror, lint, Dashboard, commit |
| `hook_digest.py` | session-end, the backfill, the nudges |
| `hook_repo.py` | repo-start and repo-stop |
| `hook_guard.py` | git-guard's account and review checks |
| `brief.py` | the scoped session-start brief |
| `projectnote.py` | which project note a folder belongs to (the brief and the thread page) |

- `doctor_line` goes to `doctor.py`, whose cached result it words.
- Flat modules, no `hooks/` package: `pyproject.toml` lists one package and the code rules read `erudition/*.py`, so a folder would be missing from the wheel and from the rules.
- `hooks.py` keeps no aliases of what moved: a test that patches a name that is gone must fail, not patch nothing.
- `cli.py`'s entry `erudition.hooks.run_hook_cli` stays.

## The fact it is safe because of

Every hook is reached through `run_hook_cli`, which finds it by name in a table. Function bodies move as they are, so the order of steps, the locks they take and the git state they assume are those of today. Shown by running each hook before and after (eval 3).

## Failure behaviour

As today, for each caller. Hooks fail open; `thread-filter` hides the answer and `git-guard` refuses a work account's command when they can't judge.

## Non-goals

- Any change in what a user or an agent sees, `__version__` included.
- The three findings under "From v19/08" in `backlog.md`, and the rest of "From the v19 review".
- Fewer reads per hook.

## Build

Five PRs, each merged before the next is cut from `main`: (1) tests for what no test holds; (2) the loader and its callers; (3) `projectnote.py`, `brief.py`; (4) `hook_account.py`, `hook_guard.py`; (5) the other hook modules, `CLAUDE.md`, v19 back to `done`.

## Files

**May touch:** `erudition/*.py` where it calls a loader or a name that moves, `tests/`, `scripts/` where they call a loader, `CLAUDE.md`, `specs/`.
**Must not touch:** `ui_static/`, `access.py`, `guard.py`, `review.py`, `erudition/__init__.py`, the snapshots under `tests/fixtures/`.

## Depends on

07.
