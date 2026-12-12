# Probe gaps: bootstrap group (erudition/bootstrap.py, erudition/cli.py)

Branch `v11/gaps-bootstrap` from 84f7b7e. Line numbers are 440a32d's (identical to 84f7b7e).
Bite run: the row's lines replaced by `pass` (same indent), the named test run, file restored. Every bite below
FAILED the test on the mutant and the test passes on the current code.

No new behaviour, no bugs found: every gap-high row describes what a mutant does; the current code behaves as
the README and docstrings say (each scenario was run before its assertion was written).

## Tests

New test functions: 1 (`tests/test_bootstrap.py::test_a_manifest_without_hosts_skips_the_host_step`, 2 parametrize
cases). Every other pin is an assertion (or a setup line) added to an existing test:

| test | what was added |
|---|---|
| test_access_account.py::test_lock_recorded_custom_personal_folder_is_personal | `cli.account_refusal` with no `--vault`, `ERUDITION_VAULT_PATH` set, cwd outside the vault: None for the lock-recorded personal folder; the work folder's refusal names `tuncarp` |
| test_access_account.py::test_no_lock_only_unset_or_dot_claude_is_personal | `account_refusal(..., ["--vault", vault])` is None with `CLAUDE_CONFIG_DIR=~/.claude` |
| test_bootstrap_scope.py::test_deny_rule_absolute_form | the same expected literal from `vault_rule(vault)` with no `windows=`, `bootstrap.os` replaced by a stand-in whose `name` is `nt`/`posix` (runs on every OS; patching the real `os.name` breaks `Path()`) |
| test_bootstrap_scope.py::test_scope_settings_hooks_deny_and_fragment | PreToolUse matcher → commands map |
| test_bootstrap_scope.py::test_scope_bootstrap_builds_the_config_folder | `\n\nChanged: CLAUDE.md, skills, settings, deny, mcp.\n` |
| test_bootstrap_scope.py::test_unscoped_erudition_hooks_are_dropped_and_doctor_flags_them | settings also hold `"Notification": "x"` and a `Read`-matcher group of only an unscoped hook: the string stays, the group goes |
| test_bootstrap_scope.py::test_second_scope_run_changes_nothing | the step list `vault, scope, prerequisites, CLAUDE.md, skills, settings, deny, mcp` |
| test_bootstrap_scope.py::test_stale_vault_skill_link_removed_others_kept | `✅ skills: removed eru-daily` |
| test_bootstrap_scope.py::test_scope_dry_run_says_what_it_would_link | config folder absent and vault files unchanged after the dry run; planned steps `CLAUDE.md, skills, settings, deny, mcp` |
| test_bootstrap_scope.py::test_next_steps_printed | blank line + header, step 2 text, output ends with step 3 |
| test_bootstrap_scope.py::test_a_missing_scope_template_fails_bootstrap_and_doctor_with_the_fix | no `↷ CLAUDE.md` after the ❌ |
| test_bootstrap.py::test_fresh_home_writes_the_user_config | `\n\nChanged: user config, mcp, CLAUDE.md, skills, settings.\n` |
| test_bootstrap.py::test_second_run_changes_nothing | the step list `vault … settings`, `↷ skills: 2 already linked` |
| test_bootstrap.py::test_a_real_skill_folder_is_moved_aside_before_linking | `Backup: <moved folder>` |
| test_bootstrap.py::test_a_known_host_is_asked_for_a_missing_key_and_it_goes_in_its_section | a `--dry-run` first: no prompt, `• host: would ask for eru_files and add …`, manifest unchanged |
| test_bootstrap.py::test_a_required_key_left_blank_twice_fails_and_writes_nothing | fragment needs a second host key (setup only; the existing `len(asked) == 2` bites) |
| test_bootstrap.py::test_unknown_host_is_asked_for_and_appended | manifest written without a final newline; the new table follows a blank line |
| test_bootstrap.py::test_a_missing_import_target_fails_the_step | skills folder removed too: `❌ skills: System/Claude/skills is not in the vault`, `✅ settings` still printed |
| test_claude_md_refresh.py::test_approve_skips_an_account_whose_config_folder_is_not_on_this_host | `refresh_scope_claude_md(...) is False` |
| test_review_fixes.py::test_not_a_vault | a missing path reads `<path> is not a folder` |

## erudition/cli.py

| lines | verdict | final state |
|---|---|---|
| 35 | gap-high | pinned by test_lock_recorded_custom_personal_folder_is_personal; bite: `'Refused: … (this is foreign).' is None` FAILED |
| 41-42 | gap-high | pinned by test_lock_recorded_custom_personal_folder_is_personal and test_no_lock_only_unset_or_dot_claude_is_personal; bite: `'Refused: … (this is personal).' is None` FAILED in both |
| 29-30, 30, 73-77, 79-83, 86-88, 87-88, 88, 89-91, 92-94, 98 | equivalent-ish | left as triaged |

## erudition/bootstrap.py

### gap-high

| lines | final state |
|---|---|
| 128-130 | pinned by test_a_manifest_without_hosts_skips_the_host_step; bite: both cases FAILED (`--yes`: exit 1; no `--yes`: manifest rewritten) |
| 130 | same test; bite: both cases FAILED |
| 143-145 | pinned by test_a_known_host_is_asked_for_a_missing_key…; bite FAILED (`unexpected prompt: eru_files for thisbox …`) |
| 463 | pinned by test_deny_rule_absolute_form; bite FAILED (`'/D:\\GitHub\\Eru' == '//d/GitHub/Eru'`) |
| 689-690, 690 | pinned by test_scope_settings_hooks_deny_and_fragment; bite FAILED (`KeyError: 'matcher'`) |
| 937-944, 944 | pinned by test_scope_dry_run_says_what_it_would_link; bite FAILED (config folder written) |

### gap-low pinned

| lines | test | bite |
|---|---|---|
| 48, 318, 374, 1075, 1079 | test_fresh_home_writes_the_user_config | FAILED (Changed line) |
| 107, 786, 788, 389, 897, 917, 954 | test_second_scope_run_changes_nothing | FAILED (step list) |
| 112, 234, 313, 389, 410 | test_second_run_changes_nothing | FAILED (step list) |
| 355 | test_second_run_changes_nothing | FAILED (`2 already linked`) |
| 129, 1033 | test_a_manifest_without_hosts_skips_the_host_step | FAILED (exact ↷ host / ↷ mcp lines) |
| 153 | test_a_required_key_left_blank_twice… | FAILED (`4 == 2` questions) |
| 160-161 | test_unknown_host_is_asked_for_and_appended | FAILED (no blank line before the table) |
| 338-340 | test_a_missing_import_target_fails_the_step | FAILED (`FileNotFoundError`) |
| 367, 375 | test_a_real_skill_folder_is_moved_aside_before_linking | FAILED (no Backup line) |
| 383 | test_stale_vault_skill_link_removed_others_kept | FAILED |
| 744-746 | test_unscoped_erudition_hooks_are_dropped… | FAILED (`['x'] == 'x'`) |
| 751-752 | test_unscoped_erudition_hooks_are_dropped… | FAILED (empty `Read` group kept) |
| 877-878, 878 | test_approve_skips_an_account_whose_config_folder_is_not_on_this_host | FAILED (`AttributeError`) |
| 894 | test_a_missing_scope_template_fails… | FAILED (`↷ CLAUDE.md` after the ❌) |
| 899, 919, 940-943, 941 | test_scope_dry_run_says_what_it_would_link | FAILED (planned step list) |
| 902, 922, 950-954, 952 | test_scope_bootstrap_builds_the_config_folder | FAILED (Changed line) |
| 962, 963, 968-969, 970 | test_next_steps_printed | FAILED |
| 1003-1004 | test_not_a_vault | FAILED (`not a vault` message) |

### gap-low left (each needs a new test function or a scenario no existing test has)

- 166-169, 200-201: dotted-key host section; needs a new manifest shape and an answered prompt.
- 291-293: `claude mcp remove` failing; needs a fake claude that fails on `remove`.
- 365: a regular file in the way of a skill link; no existing test has one, and the `.bak` folder already exists by the time a second name is moved.
- 531-534: a same-command hook with an extra key; the existing merge test asserts the exact hook lists, so adding the key would change its assertion.
- 572: claude's stderr in the failure line; needs a fake claude that fails on `add`.
- 782-784: an account without `config_dir`; needs a lock edit and approval.
- 789-790, 790: differs only when settings fail and the scope sets neither claude_md nor skills; three setup changes.
- 795-798: an account granted skills on a manifest without `skills_dir`; needs a manifest edit and approval.
- 798, 889: `skills_dir` / `claude_md` unset for a scope; no existing scope test has that manifest.
- 933-935: a lock that changes between two reads in one run; a race, better removed by passing the loaded lock in (ticket 13 or later).

### dead

| lines | final state |
|---|---|
| 423 | deleted (commit 3617a88): every `except SettingsError` reads `.reason`/`.fix` (bootstrap 405, 912; doctor 342, 431); grep over erudition/, tests/, scripts/, specs/v11/*.py, README: no `str()`/`.args` use. Suite green. |
| 101, 190, 610, 1025 | left: disagree with "dead". The trailing `return None` is what mypy's `[return] Missing return statement` check needs on a `-> X \| None` function; deleting 190, 610 and 1025 made `uv run mypy erudition` report 3 errors (L176, L598, L1007), so they were restored. 101 (`except OSError: return None`) has the same problem, and `pass` would save no line. |

### other

- 204 (caught by timeout), 646-647, 647, 767, 1077: left as triaged.

## Gates

- `env -u CLAUDE_CONFIG_DIR uv run pytest -q`: `1894 passed, 8 skipped, 1 deselected in 590.91s`
- `uv run ruff check erudition tests`: `No issues found`
- `uv run mypy erudition`: `Success: no issues found in 35 source files`
- `env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check`: `oracle: identical`
- `uv run python specs/v11/oracle.py strings`: output byte-identical to the same command with bootstrap.py at 84f7b7e (diffed); it lists only earlier v11 changes, none from this branch.
- `uv run python specs/v11/measure.py --files`: bootstrap.py code 820 → 819, tokens 7446 → 7438; cli.py 62 / 450 unchanged.
