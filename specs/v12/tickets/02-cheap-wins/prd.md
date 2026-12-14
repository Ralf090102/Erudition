# 02 cheap-wins

Faster installs, no wasted runs, hangs that fail in minutes, and the Windows disk step only if 01 proved it. One PR from `v12/02-cheap-wins`.

## Behaviour

1. In `tests.yml`, jobs `test`, `smoke` and `lint` replace `python -m pip install -U pip` + `pip install -e . --group dev` with `astral-sh/setup-uv` (pinned by major tag as the repo pins its other actions, `enable-cache: true`, cache keyed on `pyproject.toml`) and `uv pip install --system -e . --group dev`. `actions/setup-python` stays, so the Python under test is the matrix's. `bootstrap-smoke` and `release-check` keep pip (D4).
2. Workflow-level `concurrency`: `group: tests-${{ github.event.pull_request.number || github.sha }}`, `cancel-in-progress: ${{ github.event_name == 'pull_request' }}`. A new push to a PR cancels that PR's older run; a push to `main` gets its own group per SHA and is never cancelled (D9).
3. `timeout-minutes: 20` on `test`, `smoke`, `lint` and `bootstrap-smoke`.
4. `pytest-timeout` joins the `dev` group in `pyproject.toml` (and `uv.lock`, regenerated with `uv lock`); the `test` and `smoke` jobs run pytest with `--timeout 300`. `addopts` is unchanged (D7).
5. Only if 01's D5 verdict kept one: the Windows disk step from 01 (TEMP/TMP and `--basetemp` on `D:\t` or the Dev Drive), on the Windows `test` and `smoke` jobs only. Otherwise nothing.
6. The workflow keeps `name: Tests`, its path, its triggers and its job names.
7. No job gets a job-level `if:` that is false on `pull_request` events: a skipped job leaves a `skipped` check run, and the merge gate needs every check run `success`. OS-specific work uses step-level `if:` (`runner.os == 'Windows'`). `release-check`'s existing `if:` is true on PRs and stays.

## Non-goals

No xdist (03). No `uv sync --locked`. No change to `bootstrap-smoke`'s or `release-check`'s install.

## Data, state, persistence

GitHub's cache holds uv's download cache. Nothing in the repo besides the workflow, `pyproject.toml` and `uv.lock`.

## UI states

n/a: CI only.

## Edge cases

- First run after a dependency change: cache miss, still correct; the second run shows the cached install time.
- `uv pip install --group` needs a uv that supports it; pin `setup-uv` to a version that does and check the install step's log lists `pytest`, `ruff`, `mypy`, `hypothesis`, `pytest-timeout`.
- A cancelled superseded run leaves "cancelled" check runs on the old head only; the merge gate reads the current head.
- A test over 300 s on a slow runner: on Linux/macOS it fails with pytest-timeout's traceback (signal method); on Windows (thread method, no SIGALRM) pytest-timeout dumps the stacks and kills the process, so under xdist (03) it reads as a crashed worker with the dumped stacks above it. the fix is the test or the limit, decided in that PR, never a rerun.

## Files

**May touch:** `.github/workflows/tests.yml`, `pyproject.toml` (`dev` group only), `uv.lock`, `specs/board.md` (evidence), `specs/v12/plan.md` (Amendments).

**Must not touch:** `erudition/`, `tests/`, `release.yml`, `mutation.yml`, `__version__`, the workflow's name and path.

## Depends on

01 (the D5 verdict).
