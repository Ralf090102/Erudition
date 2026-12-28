# 04 midnight

A test run starts far from midnight wherever and whenever it is started, so none crosses it.

## Why

Tests read the day when they are loaded, and compare it with what Erudition writes later. A run forced across midnight failed in 8 cases, at noon in none ([measured](../../evidence/measured.md), "Midnight").

## Behaviour

Amended on 2026-12-29 (the plan's Amendments): v22 had built most of it by then, with two zones instead of noon everywhere. A zone that is always at noon makes tests fail at some hours, since they hold a fixed time in UTC against a day.

1. Before any test file is loaded, `tests/conftest.py` sets the time zone (`TZ`): UTC, or UTC+8 when the day in UTC ends within four hours. So a run begins at least four hours before midnight. Whatever a test starts (git, the command line, a server) inherits it.
2. All workers of a run have the same zone: the first process chooses, the workers take it over.
3. A zone set from outside is overruled. A test sets one of its own with the fixture `in_zone`, which puts the run's back.
4. **Windows** has no `time.tzset`. The C library that tells Python the time there has one (`_tzset` in `ucrtbase`), and `conftest.py` calls it, so a run without workers has its zone too. No workflow needs a line for it.
5. A test that breaks in one of the two zones was resting on the machine's own: it is cured in its own file.
6. What Erudition does around midnight is tested by tests that play it, not by the hour of the run. They are listed in the pull request, each with the line it stands on. Since most runs are in UTC, where a day here and a day in UTC are the same, a session's, a commit's and a Log line's day are each played in a zone where they aren't.
7. `CLAUDE.md` says it in one line.

## Non-goals

One clock for each test; freezing the time; runs longer than 12 hours; UTC's own midnight, unless check 5 finds a test that reads a UTC day.

## Files

**May touch:** `tests/conftest.py`, `tests/test_ci_flakes.py` (the test of check 2), `tests/test_release_workflow.py` (rule 4 only), `tests/test_hooks_scope.py`, `tests/test_server_scope.py`, any test file that rule 5 names, `tests/test_logline.py` and `tests/test_digest.py` (rule 6), `.github/workflows/tests.yml` (rule 4 only), `CLAUDE.md`.
**Must not touch:** `erudition/`, `scripts/make_snapshot.py`.

## Depends on

01 (it moves tests into the same files).
