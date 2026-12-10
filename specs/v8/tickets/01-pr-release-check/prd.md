# 01 pr-release-check

**Goal:** every PR proves, before merge, that its version is either untouched or a new release on a `release/*` branch, and that the package builds and imports from its wheel. The release path stops being exercised only on a real release.

## Behaviour

- **`scripts/release_check.py`**, standard library only, run with the CI Python. Two subcommands:
  - `pr --base <sha> --head-ref <branch>`: compares `__version__` in the working tree with `git show <base>:erudition/__init__.py`. Prints one line per rule it checked and exits 1 on the first failure.
  - `wheel`: runs `python -m build` (sdist and wheel into `dist/`), installs the wheel into a fresh venv under a temp dir, and imports `erudition`, `erudition.cli` and `erudition.server` with `ERUDITION_VAULT_PATH` set to an empty temp folder (a bare `erudition` starts the MCP server, so only imports). Exits 1 unless the wheel's `erudition.__version__` equals the tree's. This is the check `release.yml` runs today, moved here so PRs and the Release run share one copy.
- **Rules of `pr`**, in order. `changed` means head and base versions differ; `release` means the head ref starts with `release/`.
  1. The version must match `^\d+\.\d+\.\d+$` in head (and in base when `changed`). Else: `release-check: __version__ "<v>" is not X.Y.Z`.
  2. `changed` and not `release`: `release-check: __version__ changed (<base> → <head>) outside a release/<version> branch`.
  3. `release` and not `changed`: `release-check: a release/* branch must change __version__ (still <v>)`.
  4. `release` and the branch name isn't exactly `release/<head version>`: `release-check: branch release/<x> sets __version__ to <head>`.
  5. `changed` and head ≤ base, compared as integer tuples: `release-check: __version__ goes from <base> to <head>; it must go up`.
  6. `changed` and `git ls-remote --tags origin refs/tags/v<head>` finds it: `release-check: tag v<head> already exists`.
  7. `changed` and `https://pypi.org/pypi/erudition-mcp/<head>/json` answers 200 (a yanked release counts): `release-check: erudition-mcp <head> is already on PyPI`. A 404 passes. Anything else (timeout of 15 s, 5xx, DNS) fails closed: `release-check: PyPI unreachable (<reason>); rerun the job`.
  - When not `changed` and not `release`, rules 6 and 7 never run, so an ordinary PR makes no network call.
  - Success prints `release-check: ok (<summary>)`, where summary is `version unchanged at <v>` or `new release <base> → <head>`.
- **The job.** `tests.yml` gains a job with id `release-check` (Ubuntu, Python 3.13, `fetch-depth: 0`) that runs on `pull_request` only: `pr` with `--base ${{ github.event.pull_request.base.sha }} --head-ref ${{ github.head_ref }}`, then `wheel`.
- **The tag path leaves `tests.yml`.** Remove the `tags: ["v*"]` push trigger and the `tag-version` job. After 02, nobody pushes a tag, and a tag created by the Release run's `GITHUB_TOKEN` starts no workflow.
- **Untrusted values go through `env:`.** The head ref and base SHA reach the script as environment variables (`HEAD_REF: ${{ github.head_ref }}`), never as `${{ }}` inside `run:`. A branch name like `release/$(…)` must not run.
- **`wheel` dependencies and platforms.** `pip install build` runs as a job step; the script imports nothing outside the standard library and shells out to `python -m build`. The venv's interpreter is `bin/python` on POSIX and `Scripts\python.exe` on Windows. Every subprocess has a timeout.
- **Where `wheel` is tested.** Only in the `release-check` job and by hand: it needs network and `build`, so it stays out of the pytest matrix. pytest covers `pr`'s rules, which need neither.
- **Required check (Q11).** Not during the build: an open PR whose `tests.yml` predates the job would stay "Expected" forever. `release-check` becomes required at step (c) of `plan.md` Build, after `v8/build` merges, with `gh api` (keep the 11 existing contexts, `strict` false, admins enforced). Log the call and response under Amendments.

## Non-goals

- Suggesting the next version, a changelog, or path rules for release PRs (Q10).
- Linting `scripts/` (CI's lint covers `erudition tests`; unchanged).

## Files

**May touch:** `.github/workflows/tests.yml`, `scripts/release_check.py` (new), `tests/test_release_check.py` (new), `specs/v8/plan.md` (Amendments only); the required-checks setting.
**Must not touch:** `.github/workflows/release.yml` (02), anything under `erudition/`.

**Depends on:** v7 closed and `v8/plan` merged (Q2).
