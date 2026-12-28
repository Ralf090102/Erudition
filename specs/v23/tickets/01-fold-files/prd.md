# 01 fold-files

The tests of five files that are named after a sweep or a round of fixes stand with the other tests of what they test, and no such name comes back (D1).

## Behaviour

1. These files are gone: `test_bug_sweep_v4.py`, `test_bug_sweep_v6.py`, `test_bug_sweep_v7.py`, `test_smoke_fixes_v6.py`, `test_review_fixes.py`.
2. Each of their tests goes to the file below, with its name, its parameters, its marks and its assertions as they were. What says where it came from ("Findings of the v6 bug sweep") goes; a docstring that says what is tested stays.

| From | Tests | To |
|---|---|---|
| sweep v4 | the index holds the newest text | `test_search_index.py` |
| | dailynote's read retries; a note that is a link stays one | `test_dailynote.py` |
| | resolving keeps what it wrote | `test_pending.py` |
| | a permission error isn't the writer's lock | `test_logline.py` |
| | a stalled `mklink` | `test_bootstrap.py` |
| sweep v6 | a redirected git folder; a host without a projects root refuses; the two about a local origin | `test_guard_repos.py` |
| | changes of access in any form of the module's name; reading its code is allowed | `test_guard_access.py` |
| | doctor warns of the missing projects root | `test_doctor_reach.py` |
| | the recent Log in another case | `test_server_scope.py` |
| | purge after a line landed above | `test_access_cli.py` |
| | the comma suffix | `test_interface.py` |
| | the refusal points to the personal account | `test_bootstrap_scope.py` |
| sweep v7 | all five | `test_suggest.py` |
| smoke v6 | all six | `test_hooks_scope.py` |
| review | commit messages of the shells | `test_transcript.py` |
| | the three about unsafe Daily lines | `test_git_utils.py` |
| | the two about unreadable Dailies, the edit, the bad number of days | `test_pending.py` |
| | the session start with a broken Daily; hooks and guards in automation | `test_hooks.py` |
| | a resumed session; the run's lock and its heartbeat | `test_digest.py` |
| | the Log's lock, twice; upsert | `test_logline.py` |
| | the two about "has Log lines"; the three about launching; the trimmed file | `test_digest_hooks.py` |
| | the working folder ignores itself; the state's folder | `test_dailynote.py` |
| | not a vault; the parent folder; bootstrap and Obsidian's vault | `test_bootstrap.py` |
| | the two of doctor | `test_doctor.py` |
| | the summariser's process tree | `test_summarise.py` |

   A test that turns out to test something else goes to the file whose module it calls; the pull request names each one that differs from the table.
3. A fixture, a helper or a constant (`INTERFACE` is in several files, each with its own text) that comes along takes the target's own when that does the same. Else it moves under a name that is free there. No fixture of the target changes, and none moves to `conftest.py`.
4. `.test_durations` names the moved tests in their new files, with the times they had.
5. `tests/test_code_rules.py` refuses a file in `tests/` whose name has a version (`_v` and a number), `sweep` or `fixes` in it. The one exception, named there, is `test_canary_v6.py`. What it says when it fails: put the test into the file of what it tests.
6. One commit moves the tests and changes nothing else; a second adds the rule.

## Non-goals

Folders; other files; merging tests that look alike; better names for tests; old specs that name the five files.

## Files

**May touch:** the five files, the files named under "To", `tests/test_code_rules.py`, `.test_durations`, `CLAUDE.md` (one line on names).
**Must not touch:** `erudition/`, `tests/conftest.py`, `.github/`, `specs/v1/` to `specs/v22/`.

## Depends on

0.25.0 merged.
