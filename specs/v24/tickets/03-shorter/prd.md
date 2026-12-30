# 03 shorter

The job that decided how long everybody waits goes, since another one already runs the same tests.

## Behaviour

1. **The three parts of the suite on Linux with Python 3.11 install what `uv.lock` names,** and the job `locked`, which ran the whole suite there a second time in one piece, goes. It took 17.4 of the 18.9 minutes of an ordinary pull request (medians of 17).
2. A pull request that updates `uv.lock` is tested by those parts. They show what was installed, as `locked` did.
3. **The price:** no job runs Linux on 3.11 with the newest packages that `pyproject.toml` allows. Windows on 3.11 and Linux on 3.15 still do.
4. `Tests summary`, `dependency_check.py` and the comments no longer name `locked`.

## Dropped

A list of tests that come close to their limit, which the user had approved on 2026-12-30 as an idea of the coordinator's. It would have named none of that day's three red runs: the walk that took 51 to 60 s has a limit of 300 as a test, and its 60 were those of a program it waits for. The coordinator had said it would have caught one.

## Files

**May touch:** `.github/workflows/tests.yml`, `tests/test_release_workflow.py`, `scripts/dependency_check.py`, `tests/test_dependency_check.py`, `CLAUDE.md`, `README.md`, `specs/`.
**Must not touch:** `erudition/`, any limit of a test.

## Depends on

01, in the same pull request.
