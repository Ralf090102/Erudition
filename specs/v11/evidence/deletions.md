# v11 deletion probe (plan A20)

Run on the tree ticket 12 left (erudition/ as at 440a32d), before ticket 13. Tool: `specs/v11/delete_probe.py`.

## Method

1. Per-test coverage of the full suite (`pytest-cov --cov-context=test`), stress, smoke and model-concurrency tests
   left out, and `test_search_index.py::test_open_index_raises_search_index_unavailable_without_fts5` left out of
   coverage only (it replaces `sqlite3.connect` process-wide, which coverage itself writes through).
2. Every statement inside a function body (6,234) replaced by `pass` alone, line numbers kept, and the tests that
   cover it run with `-x` in one of four worker copies, each with its own Python 3.11 venv.
3. Two probe bugs found and fixed mid-run, then every row rerun: a test id containing `|` was cut at it (41 rows
   errored), and Python's `.pyc` cache (keyed on whole-second mtime and size) could run an earlier same-length
   deletion's bytecode; workers now run with `PYTHONDONTWRITEBYTECODE=1` and a cleared `__pycache__`. After the
   rerun only `digest.py:440` and `access.py:1004` changed verdict (both to killed).
4. Statements no in-process test ran were re-measured with coverage's subprocess patch, so code the CLI tests run
   in a child process counts as reached.

Raw results: `probe/results.jsonl`. Per module: `probe/<module>.survivors.tsv`, `probe/unreached/<module>.tsv`.

## Result

| verdict | statements |
|---|---|
| killed (a covering test failed) | 5,085 |
| timeout (the covering tests hung: caught) | 17 |
| survived (every covering test passed) | 626 |
| run by a subprocess test only | 99 |
| run by no test at all | 407 |

## What was done with the 626 survivors

Each was triaged by a reviewer reading the code (`probe/<group>.triage.md`) and then acted on by a builder who
checked the triage (`probe/<group>.gaps.md`): **dead** statements were deleted when the redundancy was shown (mypy kept
about 30 trailing `return None` lines that are dead at runtime); **gaps** (a behaviour no test pinned) were pinned by
the smallest test change that fails with the statement deleted, every pin bite-checked; **equivalent** rows (speed,
an unread log line, or pinned by a subprocess test) were left with a reason. All user-visible gap-high rows are
pinned; gap-low rows left unpinned each carry a reason in their group's report.

Groups: access, bootstrap, digest, doctor, hooks, misc (installed, interface, launch), lint, logline (with manifest
and pending), server (with search_index), transcript (with summarise and redact), render (with suggest, refusals and
upgrade).

## What was done with the 407 statements no test ran

`probe/unreached-<group>.md` (groups upgrade, access, bootstrap, doctor, hooks, server). Each row is one of:
Windows-only and reached by a test on Windows CI; reached by a bare-interpreter child that coverage can't follow;
reached by tests added by the gap work above; dead (deleted); gap or external failure (pinned, or left with a reason).

## Bugs found (all already in 0.11.0), fixed test-first

1. `denyrules.fingerprint` ignored the vault path, so after a vault moved the refresh said "no change" and the new
   vault path was never denied to a work account.
2. A personal SessionEnd refreshed deny rules for the project folder instead of the configured vault.
3. Scoped hooks took the vault from an `erudition.toml` in the working folder (which the session can write);
   `_load_scope` now loads config with `in_cwd=False`, as `configured_vault_path` already did.
4. A `[hosts]` entry that is not a table crashed every command with a TypeError instead of a ManifestError.
5. One note that is not valid UTF-8 made every search fail; search now reads with `errors="replace"`, as lint does.

Smaller leftovers are in `specs/backlog.md` ("From the v11 deletion probe").

## Effect

erudition/ 9,753 → 9,694 code lines (deletions of dead code). Tests grew from 17,264 to 18,933 code lines for
the pins; ticket 13 reduces the suite to its floor.
