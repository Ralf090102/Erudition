# Gaps: doctor group (doctor, gate, git_utils, gitsource, guard, denyrules)

Branch `v11/gaps-doctor` from 84f7b7e. Row line numbers are the triage's (440a32d). Every "pinned" row was bitten:
the statement (or the named range) replaced by `pass` in place, the named test run with `-x`, a failure seen
(pytest exit 1), the file restored. The bite tool is a scratch script; the table gives the test each bite failed.

## Bug (item 4)

**denyrules 188-189, `fingerprint` ignores the vault path: pre-existing** (5a35ca2's `fingerprint` has the same
body). The record lives in the vault and moves with it; after a move every old rule is still in `settings.json`, so
the short-circuit returned `[]` and the new vault path was never denied. Fixed test-first:
`test_denyrules.py::test_a_moved_vault_gets_its_rules` failed (`assert set() == {…moved-vault Read/Edit added,
old vault Read/Edit removed}`), then passed after `str(vault)` joined the hashed body. The right behaviour is the
module docstring's ("a work account can't read the vault"). projects_root needed no change: it is in the lock, so
`lock_sha` already covers it. Effect on upgrade: every install's stamp changes once, so the next refresh recomputes
the rules and rewrites the record; `settings.json` changes only if the rules differ.

## Rows

| module | lines | final state |
|---|---|---|
| doctor | 91-92 | deleted (record invariant no caller reaches; strings `doctor record `, `: status `, ` with fix ` go with it) |
| doctor | 277-279 | pinned: `test_doctor.py::test_missing_mcp_entry_fails` (+ `no erudition server (No MCP server found …)`); bites |
| doctor | 297 | pinned: `test_doctor.py::test_doctor_writes_nothing_on_a_broken_machine` (CLAUDE.md removed, `❌ CLAUDE.md: … is missing`); bites |
| doctor | 302-304 | pinned: same test (vault skills folder removed, `❌ skills: System/Claude/skills is not in the vault`); bites |
| doctor | 343 | pinned: same test (`❌ settings: … is missing`); bites |
| doctor | 356-358, 357, 358 | pinned: `test_doctor.py::test_claude_missing_from_path_fails_the_mcp_check` (`_line(out, "untracked") == "❌ untracked: git not found → install git"`, `_line` asserts one line); each bites |
| doctor | 364-366 | pinned: `test_doctor_writes_nothing_on_a_broken_machine` (vault `.git` removed, `⚠️ untracked: can't list tracked files`); bites |
| doctor | 400-401, 401 | left: needs a scope run after an unapproved manifest change, a new scenario |
| doctor | 413 | left: needs a scope run without a lock, a new scenario |
| doctor | 416-418 | left: needs an approved account without `config_dir`, a new scenario |
| doctor | 432 | pinned: `test_doctor_json.py::test_a_missing_zone_entry_fails_notes_with_the_create_fix` (an unbootstrapped scope: `❌ settings: … settings.json is missing`); bites |
| doctor | 434 | left: needs a scope `settings.json` that is `[]`, a new scenario |
| doctor | 442-445, 443 | pinned: same test (`❌ mcp: no eru server in `); both bite |
| doctor | 451 | deleted (`run_scope` returns None; its one caller discarded the value) |
| doctor | 487-488, 493 | left: the scope fixture stubs `_gh_login`; pinning needs a fake `gh` and a new test |
| doctor | 504-512, 507-512, 510-512, 511, 512 | left: the scope fixture stubs `_git_value`; pinning needs writable repos with their own `user.email`, a new test |
| doctor | 508 | left (dead, kept): mypy needs the narrowing (`folder_zone` takes `Path`, `root` is `Path | None`) |
| doctor | 543, 562 | left: need a scope without `claude_md` / without skills, new manifest scenarios |
| doctor | 548 | left: needs a `claude_md` naming a missing note, a new scenario |
| doctor | 554 | pinned: `test_a_missing_zone_entry_fails_notes_with_the_create_fix` (`❌ CLAUDE.md: … CLAUDE.md is missing`); bites |
| doctor | 564-566 | left: needs scope skills with no `skills_dir`, a new scenario |
| doctor | 621-623 | left: unreachable from `run_scope` while 413 stays; only a direct call with a corrupt lock reaches it |
| doctor | 638-639, 645-646 | left: need a PATH without `claude` / a failing `auth status` in a scope run, new scenarios |
| doctor | 740-741 | left: needs a work-account `current_account` in a new test; the CLI refuses a work account first |
| doctor | 766-767 | pinned: `test_doctor_brief.py::test_a_json_list_is_unreadable` (+ `read_cached(vault, "..", "tuncarp") == "unreadable"`; mutated it reads `missing`); bites |
| gate | 50 | pinned: new `test_gate.py::test_macos_paths_match_the_root_in_any_case` (monkeypatched `darwin`; runs on every OS); bites |
| gate | 66-67 | pinned: `test_gate.py::test_paths_outside_the_projects_root_pass` (+ a file directly in projects_root passes); bites |
| gate | 84 | pinned: `test_gate.py::test_v10_is_newer_than_v2` (+ the same App2 check with `glob.glob` returning `v10` before `v2`); bites |
| gate | 94-95, 95 | pinned: `test_gate.py::test_never_blocks_on_its_own_bad_input` (+ stderr is empty); both bite. The triage's `file_path: ""` case does not exist: `"" or notebook_path` is None, so the empty path never reaches `abspath`; the bite is the `failed (allowing)` stderr line |
| git_utils | 66-67, 67 | pinned: `test_git_utils.py::test_commit_write_never_raises_when_not_a_git_repo` (+ starts `auto-commit skipped: git add failed`); both bite |
| git_utils | 70-71 | pinned: `test_git_utils.py::test_commit_write_tags_the_action_label` (+ a second write with nothing changed starts `auto-commit skipped: git commit failed`); bites |
| git_utils | 72, 305 | left (dead, kept): mypy reports `Missing return statement` without them (checked by deleting each) |
| git_utils | 160-161, 161 | pinned: `test_git_utils.py::test_daily_scan_reads_an_untracked_daily_in_a_repo_with_no_commit` (+ a non-Daily note with the same unsafe line is not reported); both bite |
| git_utils | 296-297, 297 | pinned: `test_gate.py::test_a_linked_worktree_is_gated_by_its_own_plan_under_its_repos_name` (+ from inside the worktree, relative `src/app.py` passes); both bite |
| git_utils | 301-302, 302 | pinned: same test (+ `git init` at `<worktree>/vendor/lib`, a file there passes); both bite |
| git_utils | 332-333 | left: needs a malformed `.git` file plus a planted `commondir`, contrived and a new test |
| git_utils | 339-340 | left: needs a worktree of a bare clone, a new test |
| gitsource | 99-100 / 231 | left (dead pair, kept): deleting 99-100 breaks mypy (`email` stays `str | None`) and the tests that call `commits(repo, SINCE)` without an email; deleting 231 alone keeps the `no user.email` skip but adds a wasted `user_email` call, so neither is smaller |
| gitsource | 109-110, 110 | pinned: `test_gitsource.py::test_git_lines_skips_what_it_must` (+ an `Empty` repo with `user.email` and no commit; `skipped` is asserted exactly); both bite |
| gitsource | 243 | left: a same-run cherry-pick needs a new test (the existing cherry-pick test counts across runs and deletes the branch) |
| gitsource | 244 | pinned: `test_gitsource.py::test_a_github_squash_of_counted_work_adds_nothing` (+ parametrize `counted_first=False`: the squash in the same run as its commits); bites |
| guard | 79, 118, 245 | left (dead, kept): mypy reports `Missing return statement` without them (checked by deleting each) |
| guard | 91-92 | pinned: `test_guard.py::test_blocks_each_dangerous_command` (+ `echo git; git push --force`, `cd ~/src/git && git reset --hard`); bites |
| guard | 173 | deleted: `_climbs_above_drive` is one `any(… accumulate(…))`, same result for every input; the win32 tests (monkeypatched platform, run everywhere) pass |
| guard | 193 | deleted: on win32 a relative `native` equals `target` (backslashes rejected at 181, drive rewrites only touch `/`-rooted paths, which return at 190) |
| guard | 195-196, 196 | pinned: new `test_guard_repos.py::test_commands_the_guard_can_place_are_not_refused` (`cd $X && git -C <abs> commit`); both bite |
| guard | 201-202 | pinned: same test (`cd && git status`); bites |
| guard | 203-204, 204 | pinned: `test_guard_repos.py::test_a_repo_the_guard_cant_follow_blocks_commit_and_push` (+ `cd JAT && cd Playground && cd - && git commit`); both bite |
| guard | 232-233 | pinned: same test (+ `env -C {code}/JAT git commit -am x`, `env --chdir={code}/JAT git push`); bites |
| guard | 234 | pinned: same test (+ `git status; (cd {code}/JAT && git commit -m x)`); bites |
| guard | 240 | pinned: `test_commands_the_guard_can_place_are_not_refused` (`git commit -m "cd docs" && git push`); bites |
| guard | 278-279 | pinned: same test (`which git`, `ls ~/src/git`); bites |
| denyrules | 71-72, 72 | pinned: new `test_denyrules.py::test_a_folder_without_git_has_no_origin_even_inside_a_repo`; both bite |
| denyrules | 77-78 | pinned: new `test_denyrules.py::test_rules_come_from_the_lock_when_the_live_hints_or_the_root_are_missing[host]`; bites |
| denyrules | 96 | pinned: same test `[manifest]`; bites |
| denyrules | 100 | pinned: same test `[interface]`; bites |
| denyrules | 131-132, 132 | left (dead, kept): mypy needs the `root is None` narrowing (`repo_zone` takes `Path`) |
| denyrules | 166-167 | pinned: `test_denyrules.py::test_one_unreadable_settings_file_does_not_stop_the_others` (+ parametrize `"[]"`); bites |
| denyrules | 188-189, 189 | bug fixed (above); the short-circuit itself pinned by `test_a_matching_fingerprint_changes_nothing` (+ the record's mtime is unchanged); both bite, and reverting the fingerprint fix bites `test_a_moved_vault_gets_its_rules` |
| denyrules | 215-216, 216 | pinned: `test_denyrules.py::test_regenerate_writes_the_rules_and_its_record` (+ `~/.claude` exists, gets no `settings.json` and no `deny-personal.json`); both bite |
| (all) | equivalent / caught rows | untouched |

Seen while pinning, not changed: guard `_moved` returns None for an absolute `cd` when the folder is already
unknown (`cd $X && cd /abs/work && git commit` is refused "can't tell which repo"). Fails closed; not pinned.

## Counts

- gap-high: 22 rows, all pinned (gate 3, guard 10, denyrules 9; denyrules 188-189/189 via the bug fix).
- gap-low: 28 pinned, 23 left (doctor 20, git_utils 2, gitsource 1), each for a new scenario a pin would need.
- dead: 4 deleted (doctor 91-92, 451; guard 173, 193), 10 left (mypy needs 9 of them; gitsource's pair is not smaller either way).
- bugs: 1 (denyrules fingerprint), pre-existing at 5a35ca2, fixed.
- New test functions: 5 (`test_a_moved_vault_gets_its_rules`, `test_rules_come_from_the_lock_when_the_live_hints_or_the_root_are_missing`,
  `test_a_folder_without_git_has_no_origin_even_inside_a_repo`, `test_commands_the_guard_can_place_are_not_refused`,
  `test_macos_paths_match_the_root_in_any_case`). Every other pin is an assertion or parametrize case in an existing test.

## Gates

- `env -u CLAUDE_CONFIG_DIR uv run pytest -q`: `1911 passed, 8 skipped, 1 deselected` (run 1, before the last
  denyrules commit); run 2 at the final commit: see the final message.
- `uv run ruff check erudition tests`: `Ruff: No issues found`.
- `uv run mypy erudition`: no errors (the one `annotation-unchecked` note in lint.py is pre-existing).
- `env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check`: `oracle: identical`.
- `uv run python specs/v11/oracle.py strings`: against the same command at 84f7b7e the only new lines are
  `-1 ' with fix '`, `-1 ': status '`, `-1 'doctor record '` and `'fail'` 8 → 7: the removed doctor invariant.
- `measure.py --files`, code lines (tokens), 84f7b7e → now: doctor 643 (5702) → 640 (5662); guard 226 (1870) →
  221 (1869); denyrules 156 (1488) → 156 (1496, the fix); gate 90, git_utils 208, gitsource 214 unchanged.
