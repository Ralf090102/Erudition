# 03 hooks

The hook entry point: the largest module, with parallel personal and scoped code paths.

Follow `specs/v11/rules.md`. Reason for a separate builder: independence (its files are disjoint from every other wave-2 ticket) and isolation (reading these modules in full).

## Behaviour

Every behaviour of these modules at the wave's starting commit stays, as `rules.md` ("What must not change") defines it. The modules get as small as that allows.

Fallback fixes (numbers are the rows of `docs/fallback-audit.md`, "Open"):

- **1 (hooks side)**: in both Stops, when the Daily scan raises anything, or (scoped) cannot run because the note interface failed to load while `automation.enabled` is true, the Stop holds the commit: no `sync_at_stop`, and the payload's `systemMessage` carries a line. Personal: `⚠️ Daily scan could not run (<error>); not committed. The next Stop retries.` Scoped: the existing fixed `SCOPE_STATUS["held"]` line (the error text goes to the refusal log through `_scoped_error`). Write this against the contract in `plan.md` ("Shared interfaces"): treat any exception from `unsafe_daily_lines` as "could not run"; do not import `ScanFailed`.
- **2**: a `git-guard` call whose stdin is not a JSON object, or has no string `tool_input.command`, prints `erudition hook git-guard: no readable command in the hook input` to stderr. For the personal account it still exits 0. For a non-personal account (decided as `_account_guard` decides it) it exits 2 with `BLOCKED: git-guard couldn't read this command.` An empty stdin on a terminal (a human running the command by hand) counts as unreadable too.
- **3**: `_access_files_changed` returns `True` when the branch has no upstream.
- **5**: `_mirror_refusal` catches `ManifestError` only. When the manifest raised and the lock is a `LockProblem`, it returns `sync refused: can't tell which Claude config folders belong to other accounts (<manifest error>)`.
- **7**: a personal Stop puts its failures in `systemMessage`, one line each, after any lint message: the memory-sync refusal or error, a manifest error (`git sync skipped: …`), each `sync_at_stop` warning, `lint skipped: …`, `dashboard render skipped: …`, and the catch-all `erudition hook stop failed: …`. Each line is still printed to stderr as today. Claude Code's docs: "Claude never sees stderr from a hook that exits 0"; `systemMessage` is "shown to the user". SessionStart and SessionEnd are unchanged (SessionEnd's JSON output is discarded by Claude Code).
- **9**: `session_start_payload` catches `FileNotFoundError` (and `NotADirectoryError`) only.
- **10**: `gate.plan_statuses` gives an unreadable `plan.md` the status `unknown` instead of dropping it.
- **11**: `_has_log_lines` catches `FileNotFoundError` (and `NotADirectoryError`) only.
- **12**: when `_scoped_error` finds no vault, it prints `erudition hook: <ExceptionType>; no vault to record it in (<lookup error type>)` to stderr.
- **13**: a SessionEnd with no `session_id` prints `erudition hook session-end: no session_id in the hook input; nothing digested` to stderr and returns as today.
- **Owed test (settled keep)**: make `guard.check` raise and assert exit 0 and the `failed (allowing)` stderr line.
- **Dead branch**: `scope_skips_mirror` is always true inside `_scope_stop`; remove the branch (and the function if nothing else reaches it).

## May touch

- `erudition/hooks.py`, `erudition/gate.py`, `erudition/guard.py`, `erudition/worktree.py`, `erudition/launch.py`, `erudition/memory_sync.py`
- Tests: any file under `tests/`, only as `rules.md` ("Tests") allows. A new test goes in the existing test file for the module it tests.
- `pyproject.toml` and `uv.lock`, only through `uv add` for an approved dependency.

## Must not touch

- Any other file in `erudition/`. If one of your changes needs a change there, stop that change and put it in your report for ticket 12.
- `specs/` (the coordinator records evidence), `README.md`, `WHY.md`, `CLAUDE.md`, `scripts/`, `.github/`, `docs/`.
- `erudition/__init__.py`'s `__version__`.

## Non-goals

- Pruning tests (ticket 13). Cross-module merges (ticket 12).
- Any behaviour change not listed above.

## Depends on

02 legacy-removal.
