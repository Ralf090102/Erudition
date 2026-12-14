# 11 writes

The Daily-note writers and the one git module.

Follow `specs/v11/rules.md`. Reason for a separate builder: independence (its files are disjoint from every other wave-2 ticket) and isolation (reading these modules in full).

## Behaviour

Every behaviour of these modules at the wave's starting commit stays, as `rules.md` ("What must not change") defines it. The modules get as small as that allows.

Fallback fixes (rows of `docs/fallback-audit.md`, "Open"):

- **1 (git_utils side)**: add `class ScanFailed(RuntimeError)`. `unsafe_daily_lines` raises it, naming the git command and its first output line, when `git status` returns non-zero or when a `git diff` for a changed Daily returns non-zero. A file that vanished between the status and the read (`OSError` on an untracked Daily) is still skipped. In a repo with no commit yet (`HEAD` missing), tracked-and-changed cannot occur, so the diff is not run; a test covers a brand-new repo with one untracked Daily.
- **8**: `conflicted_files` treats `git grep` exit 1 as none and raises `OSError("git grep failed: <first line>")` on a higher exit. `sync_at_stop` and `sync_at_session_start` already turn `OSError` into a `git sync skipped` warning; assert that in a test.

`logline` is imported by 12 modules, `dailynote` by 10, `git_utils` by 7, `workdir` by 10: their public names are frozen in this wave.

## May touch

- `erudition/logline.py`, `erudition/dailynote.py`, `erudition/git_utils.py`, `erudition/workdir.py`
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
