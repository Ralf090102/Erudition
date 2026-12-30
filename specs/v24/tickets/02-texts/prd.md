# 02 texts

A change to texts alone runs the tests that read them, and is through in 5 minutes.

## Behaviour

1. **Texts** are `specs/**/*.md` and the `.md` files at the repo's root, `CLAUDE.md` and `README.md` among them. Nothing else is one: `specs/v21/evidence/cage.sb` is read by a test on macOS.
2. **What changed** is git's list without renames (`--no-renames`), as `dependency_check.py` takes it: a file moved from `erudition/` to `specs/` is a change of both.
3. **The tests that read them** carry the marker `texts`. They are marked by hand, once, after the check that finds them (eval, 1). One that is forgotten later shows at the next change to code, which runs everything, and so before any release.
4. A pull request of texts alone runs `pytest -m texts` on Linux, `lint`, and `release-check`, which builds the package and so reads the README. The other required checks report green with their steps left out; what nothing requires doesn't run.
5. Such a merge runs the same on `main`.
6. The answer comes from the whole pull request, so a push of one README sentence to one that also changes code runs everything.

## Files

**May touch:** the tests that get the marker, `pyproject.toml`, `scripts/what_to_test.py`, `tests/test_what_to_test.py`, `.github/workflows/tests.yml`, `tests/test_release_workflow.py`, `CLAUDE.md`, `specs/`.
**Must not touch:** `erudition/`, `.github/workflows/release.yml`.

## Depends on

01, in the same pull request.
