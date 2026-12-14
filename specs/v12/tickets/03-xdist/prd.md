# 03 xdist

Run the suite in parallel on every OS and Python version, keep the timing-sensitive tests serial, and write down the flake rule. One PR from `v12/03-xdist`.

## Behaviour

1. `pytest-xdist` joins the `dev` group (`pyproject.toml`, `uv.lock`).
2. The `test` job runs `pytest -n auto --dist loadgroup --max-worker-restart 0 --timeout 300 --durations=25` (D7; `--durations` only prints, so the `serial` share is readable from each run). A step before it prints `pytest --collect-only -q -m "not smoke" | tail -1` on that cell, so each cell's run can be checked against its own collection. `addopts` and `[tool.mutmut]` are unchanged. The `smoke` job stays serial (`pytest -m smoke --timeout 300`).
3. The `serial` group: every test in `tests/test_model_concurrency.py`, `tests/test_concurrency_accounts.py`, `tests/test_single_lock.py` and `tests/test_stress.py` carries `pytest.mark.xdist_group("serial")`, set once per file as a module-level `pytestmark = pytest.mark.xdist_group("serial")` (none of the four defines one today; `test_stress.py`'s per-function `@pytest.mark.stress` stays as it is). Plus any test on 01's flake list, with its 01 evidence cited in the PR. Nothing else (D8).
4. `CLAUDE.md` Conventions, beside the test command: local runs use `uv run pytest -q -n auto` (work account: `env -u CLAUDE_CONFIG_DIR uv run pytest -q -n auto`), and the flake rule of D6 in one line.
5. If the PR's run shows the `serial` group taking more than half of a cell's parallel pytest time (sum of the group's tests' durations from 01's serial run, scaled to the cell, compared with the cell's pytest wall time; the run's `--durations=25` table is the cross-check), it is fixed in this PR before the merge: the group splits into named groups that don't share a resource (e.g. `serial-locks`, `serial-model`), each still one worker. That split is logged under Amendments.

## Non-goals

No test body changes, except a flake fix the rule demands (then logged under Amendments with its node ID). No `-n` in `addopts`. No `pytest-rerunfailures`. No sharding (04).

## Data, state, persistence

Markers in four test files; one `CLAUDE.md` paragraph.

## UI states

n/a: CI only.

## Edge cases

- A test that passes serially and fails under xdist on one OS: D6, fixed or pinned in this PR, never rerun to green.
- A worker crash: `--max-worker-restart 0` fails the run; the crash is a bug to fix, not a restart.
- Windows file locks on a temp folder another worker touches: impossible by construction (each worker has its own `--basetemp` subfolder), so a lock error points at a test writing outside `tmp_path`, which is a bug.
- Hypothesis under xdist: the `ci` profile loads per process (`tests/conftest.py`) and keeps the default example database, so workers share `.hypothesis/` in the working directory. Accepted: Hypothesis's directory database tolerates concurrent writers, and only `test_model_concurrency` uses Hypothesis, inside the `serial` group.

## Files

**May touch:** `.github/workflows/tests.yml`, `pyproject.toml` (`dev` group only), `uv.lock`, `tests/test_model_concurrency.py`, `tests/test_concurrency_accounts.py`, `tests/test_single_lock.py`, `tests/test_stress.py` (markers only), test files on 01's flake list (markers, or the flake fix), `CLAUDE.md`, `specs/board.md`, `specs/v12/plan.md` (Amendments).

**Must not touch:** `erudition/`, `release.yml`, `mutation.yml`, `addopts`, `__version__`, the workflow's name and path.

## Depends on

02 (same file, merged first), 01 (flake list).
