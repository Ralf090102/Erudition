# 05 speed-run

How fast something is gets checked in a run of its own, one test at a time, and no longer turns an unrelated pull request red (D2, D3, D4).

## Which tests

A test is a **speed test** when it can fail only because something took long, though every answer was right:

- **a target:** Home after one note's change, the 50 MB transcript, the page's four targets and the tests that show those targets can be missed;
- **a hostile input:** a text or a command built to be slow is read, judged or refused in time.

These are **not**, and stay where they are:

- **a timeout:** something gives up, is ended or stops waiting after its time. Its limit is what Erudition promises. So is "nothing was waited for": `test_access.py::test_an_unreadable_note_costs_no_wait_off_windows`, `test_render_dashboard.py::test_stop_without_changes_does_not_rewrite`, `test_ui_server.py::test_a_port_that_just_closed_is_bound_at_once`;
- `test_lint_scope.py::test_the_run_takes_no_longer_for_what_is_hidden`, which holds what an account can learn from the time a run takes.

## Behaviour

1. Speed tests carry the marker `speed`. An ordinary `pytest` leaves them out, as it does `smoke` and `wheels`; `pytest -m speed -n 0` runs them. The mutation run's own `-m` in `pyproject.toml` leaves them out too.
2. A test that claims something besides its time is split. The part without the time stays in the ordinary run under the old name. That a hostile text doesn't crash its reader is such a claim: it stays, with a text small enough to be quick.
3. A new workflow, `Speed` (`.github/workflows/speed.yml`), on Ubuntu with Python 3.15 and Windows with 3.11, one test at a time:
   - **a push to `main`:** it runs. A miss makes this run red and stops nothing: Release waits for Tests alone;
   - **a pull request from `release/…`:** it runs, and a miss blocks the merge;
   - **any other pull request:** only one job on Ubuntu starts, says that speed is checked on `main`, and ends green within a minute of its start. The check has to exist, since a required one that never reports blocks for good.
   - **A miss** is measured twice more in the same run, alone. It counts when all three miss (D9).
4. One job named `Speed` sums the others up and is green only when each of them is. It runs also when one failed (`if: ${{ !cancelled() }}`, as `Tests summary` has it): GitHub lets a skipped check pass, and `tests/test_release_workflow.py` holds the line. It becomes a required check of `main`, and joins `REQUIRED_CHECKS` in `scripts/dependency_check.py`. The setting on GitHub is changed **after** the workflow is on `main`, else every open pull request waits for a check it can't have. Between the two, each open pull request gets a new commit or `@dependabot rebase`, so that the check exists at its head.
5. What a miss says: which test, and in seconds how long it took each time and what the limit was on this machine; for a limit in passes, the passes as well.
6. A rule in `tests/test_code_rules.py`: a test with an upper limit on a time taken carries the marker or stands in a list of timeouts, each with what gives up there. It sees `tests/pace.py` and the bare clocks (`perf_counter`, `process_time`, `monotonic`, `time`), in the test and in a helper of the same file.
7. `CLAUDE.md`: what the marker is for, that `pytest -m speed -n 0` runs after a change to the guard, a reader or the page's documents, and on the Mac before a release; and that the last `Speed` run on `main` is looked at before a release pull request is opened.

No limit changes in this ticket.

## Non-goals

macOS in CI; a history or a chart of times; new speed tests; quicker code.

## Files

**May touch:** `.github/workflows/speed.yml` (new), `pyproject.toml`, `CLAUDE.md`, `scripts/dependency_check.py`, `tests/test_dependency_check.py`, `tests/test_release_workflow.py`, `tests/test_release_check.py`, `tests/test_code_rules.py`, `.test_durations`, and to mark or split: `tests/test_access_plan.py`, `tests/test_changes.py`, `tests/test_commands.py`, `tests/test_guard_above.py`, `tests/test_guard_powershell.py`, `tests/test_guard_reader.py`, `tests/test_hook_net.py`, `tests/test_inputs.py`, `tests/test_launcher.py`, `tests/test_lint.py`, `tests/test_lint_scope.py`, `tests/test_memories.py`, `tests/test_memoryuse.py`, `tests/test_objectives.py`, `tests/test_page_data.py`, `tests/test_page_speed.py`, `tests/test_reader.py`, `tests/test_redact.py`, `tests/test_roadmap.py`, `tests/test_search_index.py`, `tests/test_sessions.py`, `tests/test_sessions_compaction.py`, `tests/test_sessions_loads.py`, `tests/test_shellfiles.py`, `tests/test_thread_hook.py`, `tests/test_versions.py`.
**Must not touch:** `erudition/`, `tests/pace.py`, `.github/workflows/tests.yml`, `.github/workflows/release.yml`.

## Depends on

01, 04 (the same files).
