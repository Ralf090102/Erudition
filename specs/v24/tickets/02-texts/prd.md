# 02 texts

A change to texts alone runs the tests that read them, and is through in 5 minutes.

## Behaviour

1. **Texts** are `specs/**` and the `.md` files at the repo's root. `CLAUDE.md` is one. Files that go into the package, workflows, scripts and tests are none.
2. **The tests that read them** carry the marker `texts`. `conftest.py` watches which files a test opens: one that opens a text of this repo without the marker fails and says what to add. So the list can't fall behind.
3. A pull request of texts alone runs `pytest -m texts` on Linux, `lint`, and `release-check`, which builds the package and so reads the README. All other jobs report green with their steps left out, or don't run where nothing requires them.
4. Such a merge runs the same on `main`.
5. A release pull request is never one of texts alone: it changes `erudition/__init__.py`. The answer comes from the whole diff to `main`, so a push of one README sentence to a pull request that changes code runs everything.

## The price

A test that reads a text through a program it starts isn't seen by rule 2. The few that do are found once (eval, check 3) and marked.

## Files

**May touch:** `tests/conftest.py`, the tests that get the marker, `pyproject.toml`, `scripts/what_to_test.py`, `tests/test_what_to_test.py`, `.github/workflows/tests.yml`, `tests/test_release_workflow.py`, `CLAUDE.md`, `specs/`.
**Must not touch:** `erudition/`, `.github/workflows/release.yml`.

## Depends on

01.
