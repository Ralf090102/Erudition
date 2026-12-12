# Unreached statements: group "doctor" (doctor, gate, git_utils, gitsource, guard)

Branch `v11/unreached-doctor` from `c779cc5`. Inputs: `specs/v11/evidence/probe/unreached/<module>.tsv` (lines at
4936cc1). Line numbers below are 4936cc1's; "now" gives the statement's line at c779cc5 where it moved.

Every pin was bite-proved: the statement replaced by `pass` (or the branch removed, or for a no-op body the `try`
removed), the named test run and seen failing, the file restored. Eleven statements were already reached at c779cc5 by
tests the gap branches added after the probe ran; for those the bite was run against the existing test.

## doctor.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 92 | dead | `Record.__post_init__`'s status/fix check; already deleted between 4936cc1 and c779cc5 | gone at base |
| 168 (now 166) | external | `claude --help` can't start (OSError) | `test_doctor_summarizer.py::test_a_claude_that_cannot_start_warns_the_summarizer_and_fails_mcp` (a real executable with no `#!` line, POSIX only); mutant (message → "timed out") killed |
| 247-248 (now 245-246) | gap-low | user config isn't TOML | `test_doctor.py::test_a_broken_or_unset_file_gets_its_own_line[config not TOML]`; killed |
| 251 (now 249) | gap-low | user config without `vault_path` | same test `[config without vault_path]`; killed |
| 275-276 (now 273-274) | external | `claude mcp get` can't start | same test as 168; killed |
| 303-304 | gap-low | skills_dir not in the vault | already pinned at base: `test_doctor.py::test_doctor_writes_nothing_on_a_broken_machine`; killed |
| 334 (now 332) | gap-low | settings.json isn't JSON | `test_a_broken_or_unset_file_gets_its_own_line[settings not JSON]`; killed |
| 362-363 (now 360-361) | external | git found but hangs or can't start. A non-runnable `git` on PATH doesn't reach it: CPython's exec loop skips ENOEXEC and runs the next `git` on PATH, so a monkeypatched `run_git` raising TimeoutExpired stands in | `[git hangs]`; killed |
| 365-366 | gap-low | `git ls-files` fails (vault isn't a repo) | already pinned at base: `test_doctor_writes_nothing_on_a_broken_machine`; killed |
| 388-389 (now 386-387) | gap-low | every zone entry exists | `test_doctor_json.py::test_each_broken_part_gets_its_own_line[zones]`; killed |
| 417-418 (now 415-416) | gap-low | account without config_dir | `[no config_dir]`; killed |
| 445 (now 443) | gap-low | scope MCP entry with a changed env | `[mcp env]`; killed |
| 488 (now 485) | gap-low | no `gh` on PATH (the fixture stubs `_gh_login`; the case restores the real one) | `[no gh]`; killed |
| 492 (now 489) | external | `gh` found but can't start | `[gh can't start]` (a real non-runnable `gh`/`gh.exe`; absolute path, so no PATH fallback); killed |
| 565-566 (now 562-563) | gap-low | scope lists skills, manifest has no skills_dir | `[no skills_dir]`; killed |
| 585 (now 582) | gap-low | scope settings.json without the scope hooks | `[no hooks]`; killed |
| 600-601 (now 597-598) | gap-low | vault `.claude/settings.json` isn't JSON | `[vault settings]`; killed |
| 622-623 (now 619-620) | external | lock unreadable at the deny check after `approved_scope` read it: only a race between two reads reaches it. Pinned by monkeypatching `bootstrap.approved_scope` to the scope read before the lock is deleted | `[lock gone]`; killed |
| 639 (now 636) | gap-low | no `claude` on PATH in a scope run | `[no claude]`; killed |
| 644 (now 641) | gap-low | `claude auth status` prints non-JSON | `[auth not json]`; killed (ValueError dropped from the except) |
| 646 (now 643) | gap-low | auth status fails | `[auth not json]`, `[auth fails]`; killed |
| 649 (now 646) | gap-low | logged in, with org name | `[logged in]`; killed (org name dropped) |
| 666 (now 663) | gap-low | `vault_path` names a missing folder: `samefile` raises, string compare | `[config naming a missing folder]`; killed (except narrowed to ValueError) |
| 691 (now 688) | gap-low | a [bootstrap] key unset | `[settings unset]`; killed |
| 741 (now 742) | gap-low | `cache_account` with a bad scope name | already pinned at base: `test_doctor_json.py::test_no_cache_for_another_home_a_bad_scope_name_or_an_unknown_account[extra3]`; killed |
| 767 (now 764) | gap-low | `read_cached` with a host that is a path | already pinned at base: `test_doctor_brief.py::test_a_json_list_is_unreadable`; killed |

## gate.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 67 | gap-low | a file directly in projects_root has no project | already pinned at base: `test_gate.py::test_paths_outside_the_projects_root_pass` (second assertion); killed (mutant blocks `notes.md`) |

## git_utils.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 71 | gap-low | `git commit` fails (nothing to commit) | already pinned at base: `test_git_utils.py::test_commit_write_tags_the_action_label`; killed |
| 169 | external, left | an untracked daily that git lists but the OS won't read (permissions, or deleted in between). The skip is silent and writes nothing; the Stop sync's `git add` of the same file fails next and reports it, so nothing unscanned is committed | none |
| 261 | gap-high | a pull that fails before any merge (here: an untracked file it would overwrite). Without the line the session-start sync reports "Pulled 1 commit" on a vault it never updated | `test_git_sync.py::test_a_pull_that_fails_without_starting_a_merge_is_reported` (new); killed |
| 333 | gap-low | a `.git` file that doesn't start with `gitdir:` | `test_git_utils.py::test_only_a_linked_worktree_of_a_main_checkout_is_found[corrupt .git file]` (new); killed |
| 337 | gap-low | a submodule: its gitdir has no `commondir` | same test `[submodule]` (real `git submodule add`); killed |
| 340 | gap-low | a worktree of a bare repo: the shared folder isn't `.git` | same test `[worktree of a bare repo]` (real `clone --bare` + `worktree add`); killed |

## gitsource.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 100 | dead | `commits()`'s `if not email: return []`. Its one caller, `git_lines`, skips the repo as "no user.email" before calling it with that email (gitsource.py:228-231); nothing else in erudition/, scripts/ or specs/v11 calls it (grep). The `email or user_email(repo)` default only tests used | deleted with the default: `email` is now a required `str`; the 5 test calls retargeted to pass `ME` (rules exception 1, values asserted unchanged) |
| 156 | gap-low | a day file not named for a date (`continue` in a `try` is a no-op body; the mutant removes the `try`) | `test_gitsource.py::test_old_day_files_are_pruned_and_the_window_stops_at_retention` extended (`notes.json` neither read nor pruned); killed |
| 192 | gap-low | a stored entry with no `committed` time sorts first | `test_gitsource.py::test_a_corrupt_day_file_is_read_as_empty` extended; killed (TypeError comparing None) |

## guard.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 92 (now 93) | gap-high | `_judge` on a `git` word with no subcommand. Without it `dangerous()` raises, the hook fails open, and `echo git; git push --force` goes through | already pinned at base: `test_guard.py::test_blocks_each_dangerous_command[echo git; git push --force-git push --force]`; killed |
| 202 (now 197) | gap-low | a bare `cd` goes home. Mutants fail closed (TypeError, or `None` refuses), so no cross-account let-through; the extension pins the placement itself | `test_guard_repos.py::test_a_cd_followed_only_by_and_and_carries` extended (commit after bare `cd` judged in `Path.home()`); killed by `pass`, `return None` and `return here` |
| 233 (now 228) | gap-high | `env -C <repo> git commit` leaves the repo unknown; without it the commit is judged in the cwd (a writable work repo) and a commit into a personal repo goes through | already pinned at base: `test_guard_repos.py::test_a_repo_the_guard_cant_follow_blocks_commit_and_push[env -C …]`; killed |
| 279 (now 274) | gap-low | `_git_block` on a `git` word with no subcommand; the mutant raises and the account check fails closed | already pinned at base: `test_guard_repos.py::test_commands_the_guard_can_place_are_not_refused[which git-repos3]`; killed |

## Counts (50 statements)

| verdict | statements | action |
|---|---|---|
| windows | 0 | |
| dead | 2 | 1 deleted here (gitsource:100), 1 already gone at base (doctor:92) |
| gap-high | 3 | all pinned (1 new test, 2 already pinned at base) |
| gap-low | 36 | all pinned (9 already pinned at base, 27 by new or extended tests) |
| external | 9 | 8 pinned (4 with a real failure, 4 by monkeypatch), 1 left (git_utils:169) |

No real bug found.

## Tests

New functions (5):
- `tests/test_doctor.py::test_a_broken_or_unset_file_gets_its_own_line` (6 cases; the TOML case matches the parser's wording with `*`, which differs across Python versions)
- `tests/test_doctor_summarizer.py::test_a_claude_that_cannot_start_warns_the_summarizer_and_fails_mcp` (skipped on Windows)
- `tests/test_doctor_json.py::test_each_broken_part_gets_its_own_line` (13 cases)
- `tests/test_git_sync.py::test_a_pull_that_fails_without_starting_a_merge_is_reported`
- `tests/test_git_utils.py::test_only_a_linked_worktree_of_a_main_checkout_is_found` (4 cases)

Extended: `test_gitsource.py::test_old_day_files_are_pruned_and_the_window_stops_at_retention`,
`test_gitsource.py::test_a_corrupt_day_file_is_read_as_empty`, `test_guard_repos.py::test_a_cd_followed_only_by_and_and_carries`.
Retargeted: five `commits(repo, SINCE)` calls in `test_gitsource.py` now pass `ME`.

What the fakes stand in for: `[lock gone]` fakes a lock that changes between two reads; `[git hangs]` fakes a git that
outlives `run_git`'s timeout; the scope fixture's stubbed `_gh_login` and `_git_value` stay stubbed except in the two gh
cases.

## Gates

```
$ env -u CLAUDE_CONFIG_DIR uv run pytest -q
1984 passed, 8 skipped, 1 deselected in 391.86s (0:06:31)
$ uv run ruff check erudition tests scripts specs/v11
Ruff: No issues found
$ uv run mypy erudition
(only the pre-existing annotation-unchecked note for lint.py:208)
$ env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check
oracle: identical
$ uv run python specs/v11/oracle.py strings
+1	'⚠️ Daily scan could not run ('
-2	'⚠️ git sync skipped: a git command timed out'
-2	'⚠️ git sync skipped: git is not installed or not on PATH'
-1	"❌ upgrade: couldn't start the background install ("
strings: 438 gone or fewer, 343 new or more
```
The strings output is identical at c779cc5 (run there too): no string changed on this branch.

`measure.py --files`, code lines / tokens, c779cc5 → this branch:

| file | c779cc5 | here |
|---|---|---|
| erudition/doctor.py | 640 / 5662 | 640 / 5662 |
| erudition/gate.py | 90 / 777 | 90 / 777 |
| erudition/git_utils.py | 208 / 1804 | 208 / 1804 |
| erudition/gitsource.py | 214 / 1853 | 211 / 1834 |
| erudition/guard.py | 221 / 1869 | 221 / 1869 |
