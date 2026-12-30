# 06 new-tests-report

A pull request says what its new and changed tests cost, and which of them fail when the machine is busy (D5, D6).

## What one sees

On the page of the run, for a pull request that adds or changes tests:

> **New and changed tests: 12 functions, 48 cases, 21 s**
> Tests +310 lines, Erudition +120.
>
> **Failed under load: 1**
> `test_home.py::test_a_row_is_new[acme]`: 2 of 5 copies. *(its last line)*
>
> **Slowest**: a table of up to ten, with their times.
>
> Not run here: 3 cases for Windows, 1 speed test.

A test that failed is also a warning on the pull request's checks. Without new or changed tests it says so in one line and ends.

## Behaviour

1. A workflow of its own, `New tests` (`.github/workflows/new-tests.yml`), on pull requests into `main`: Ubuntu, Python 3.15, with a token that can only read. `scripts/new_tests.py` does the work, with the standard library alone.
2. **New or changed** is a test function whose source, its decorators included, isn't the same at the point where the branch left `main`. The job checks out the branch's own head, not GitHub's merge with today's `main`, whose new tests aren't this pull request's. A table of rows that a decorator names counts as part of it when it stands in the same file. A function that only moved to another file isn't new.
3. They run once with `-n auto`, which gives the times. One that fails there is listed as "Failed", apart from "Failed under load". Then five copies run at once, each with `-n auto` and a temp folder of its own.
4. Everything ends after 10 minutes. What didn't run by then is listed as "not run in time", never as passed.
5. **It never blocks** (until 2026-12-30: D6 is decided the other way, see the plan's amendments). A test that fails, no tests, too little time and a fault of the script, of the install or of the network all end green (`continue-on-error` on those steps, and a last step that always writes); a fault is a warning that says "The report couldn't be made" and why. So nobody may read green as "nothing found": the first line always says how many cases ran, and how often.
6. Text of a test or a branch reaches the summary with its Markdown and workflow commands made harmless.
7. `CLAUDE.md`: a test named under "Failed under load" is cured in the same pull request, and how to run the script at home.

## Non-goals

Blocking (decided in 07); a comment on the pull request; Windows and macOS; a limit on a test's time or on the number of tests; helpers and fixtures that changed under a test that didn't.

## Files

**May touch:** `scripts/new_tests.py` (new), `tests/test_new_tests.py` (new), `.github/workflows/new-tests.yml` (new), `tests/test_release_workflow.py` (the list of rights), `CLAUDE.md`.
**Must not touch:** `erudition/`, `.github/workflows/tests.yml`, `.github/workflows/speed.yml`, `pyproject.toml`.

## Depends on

05 (the marker; the same files).
