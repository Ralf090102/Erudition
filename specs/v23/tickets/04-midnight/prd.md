# 04 midnight

A test run starts at noon wherever and whenever it is started, so none crosses midnight.

## Why

Tests read the day when they are loaded, and compare it with what Erudition writes later. A run forced across midnight failed in 8 cases, at noon in none ([measured](../../evidence/measured.md), "Midnight").

## Behaviour

1. Before any test file is loaded, `tests/conftest.py` sets the time zone (`TZ`) to the one in which it is noon now, of the same calendar day as in UTC. The offset is a whole number of minutes, since git writes no finer one: the run starts between 12:00:00 and 12:00:59. Whatever a test starts (git, the command line, a server) inherits it.
2. All workers of a run have the same zone: the first process chooses, the workers take it over.
3. A zone set from outside is overruled. A test that sets a zone of its own still does.
4. **Windows** has no `time.tzset`. Whether a change of `TZ` in a running Python reaches `datetime.now()`, and what a started program makes of it, is tried first, in CI. If it doesn't, the zone is set before Python starts, by one line that stands in each job that runs tests on Windows (a shared action or a YAML anchor is refused by `tests/test_release_workflow.py`), and `conftest.py` says when it is missing. `speed.yml` of 05 gets the same line then. This choice is written down in the plan's Amendments.
5. A test that breaks at noon in a made-up zone was resting on the machine's own: it is cured in its own file.
6. What Erudition does around midnight is tested by tests that play it, not by the hour of the run. Those that exist (`resumed_session_keeps_its_first_day` and what `rg -i midnight` finds in `tests/`) are listed in the pull request. If none of them covers the Log's or the digest's day, one is added.
7. `CLAUDE.md` says it in one line.

## Non-goals

One clock for each test; freezing the time; runs longer than 12 hours; UTC's own midnight, unless check 5 finds a test that reads a UTC day.

## Files

**May touch:** `tests/conftest.py`, `tests/test_ci_flakes.py` (the test of check 2), `tests/test_release_workflow.py` (rule 4 only), `tests/test_hooks_scope.py`, `tests/test_server_scope.py`, any test file that rule 5 names, `tests/test_dailynote.py` and `tests/test_digest.py` (rule 6), `.github/workflows/tests.yml` (rule 4 only), `CLAUDE.md`.
**Must not touch:** `erudition/`, `scripts/make_snapshot.py`.

## Depends on

01 (it moves tests into the same files).
