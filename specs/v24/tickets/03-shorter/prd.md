# 03 shorter

The longest job no longer decides how long everybody waits, and what comes close to its limit is named before it fails.

## Behaviour

1. **`locked` runs in three parts,** as the other Linux jobs do, and `Tests summary` proves that they had every collected test once. It took 17.4 of the 18.9 minutes of an ordinary pull request (medians of 17).
2. **Close to a limit:** `Tests summary` lists each test that took more than half of its own time limit, with its time and the machine.
3. **Waits inside a test count too:** the tests' helpers that wait (`until`, today four of them) become one, which writes down how long each wait took of what it had. A wait over half of its limit is listed.
4. The list is a warning and never red. The macOS run after a release (04) has it too, and there it goes into the issue only when the run is red.

**What this would have caught of 2026-12-30's three red runs:** one, the walk that took 51 to 60 s of its 60. The file that opened again after half a second and the page that asked only once had no limit that anything could see.

## Files

**May touch:** `.github/workflows/tests.yml`, `scripts/shard_union.py` and its test, `tests/ui_world.py`, `tests/update_world.py`, `tests/test_catchup.py`, `tests/test_threadgroups.py`, `tests/conftest.py`, `tests/test_release_workflow.py`, `tests/test_code_rules.py`, `CLAUDE.md`, `specs/`.
**Must not touch:** `erudition/`, any limit of a test.

## Depends on

01.
