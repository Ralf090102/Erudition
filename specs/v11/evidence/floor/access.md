# Ticket 13 floor: access cluster (access-core + access-cli)

Branch `v11/13-access` from `4f99c6a`. Files: `test_access.py`, `test_access_account.py`, `test_access_lock.py`,
`test_bug_sweep_v6.py`, `test_bug_sweep_v7.py`, `test_refusals.py`, `test_access_cli.py`, `test_denyrules.py`,
`test_prescan.py`, `test_scope_cli.py`, `test_suggest.py`, and the cluster's helper `access_world.py`.

## Numbers

| | before | after |
|---|---:|---:|
| tests collected, cluster files | 382 | 333 |
| tests collected, whole suite | 2042 | 1993 |
| test tokens, cluster files + `access_world.py` | 23936 | 22534 |
| `measure.py` tests row (tokens) | 156382 | 154980 |
| `measure.py` tests row (code lines) | 18933 | 18795 |

Per file (code lines / tokens): test_access 597/4070 → 580/3936; test_access_cli 499/4886 → 468/4575;
test_suggest 488/4133 → 442/3657; test_denyrules 247/2643 → 232/2443; test_access_account 213/1979 → 200/1871;
test_access_lock 165/1451 → 163/1442; test_prescan 115/958 → 107/899; test_refusals 76/687 → 71/635;
test_scope_cli 67/682 → 61/583; access_world 169/839 → 174/885; test_bug_sweep_v6 and v7 unchanged.

## Loops and the setup each builds once (coordinator ruling)

| Loop | Rows | Setup built once instead of per row |
|---|---:|---|
| `test_a_command_on_a_0_6_x_manifest_is_refused_and_changes_nothing` | 7 | `access_world.build` (vault + `git init`/commit of the Kioku repo) |
| `test_transcript_grep_by_account` | 3 | `access_world.build` + three CLI subprocesses (`zone add`, `zone grant`, `access approve`) |
| `access suggest` zone refusals, in `test_access_suggest_without_a_terminal_lists_and_exits_0` | 4 | the suggest vault build (shared with the test's own world) |
| `test_add_of_an_overlapping_zone_or_a_name_that_is_no_account_id_fails_and_restores` | 4 | `access_world.build` (vault + Kioku git repo) and the template write |
| `test_run_as_narrows_only_the_personal_account` | 5 | no parametrize table: five separate tests merged; they share the `world` fixture (vault build + approved lock) |

Every loop saves a vault build, so none goes back to parametrize.

## Distinct cases checked

A case is a collected test, a loop row, or a former test that now runs as a section of a merged test.

| | before | after |
|---|---:|---:|
| tests collected | 382 | 333 |
| rows moved from parametrize into the four loops (beyond one test each) | 0 | 15 |
| former tests now run as sections of merged tests | 0 | 28 |
| distinct cases checked | 382 | 376 |

The 6 fewer cases are the 6 removals below, each subsumed by a named test.

## Merges (old names → new name)

- test_access: `test_decide_log_ignores_a_note_that_is_not_a_project` → `test_decide_log` (Brand resource note joins the
  refused names; also checks its message and zone). `test_canonical_dedupes_lists` →
  `test_canonical_ignores_key_order_path_spelling_and_remote_form`. `test_hard_deny_cant_be_granted_through_a_zone` →
  a row of `test_invalid_access_raises_naming_the_entry`; `test_a_host_override_for_an_unknown_account_is_rejected` →
  a row of `test_invalid_top_level_raises` (same input, same `names in message` check).
- test_access_account: `test_unset_env_is_personal`, `test_env_naming_the_work_folder_is_tuncarp` → rows of
  `test_env_spellings_of_the_work_folder`. `test_personal_may_narrow_and_reads_the_lock_table`,
  `test_personal_narrowing_to_an_unknown_account_names_the_approved_ones`, `test_tuncarp_runs_only_as_itself`,
  `test_a_hook_asked_for_personal_mode_in_tuncarp_does_nothing`, `test_foreign_never_narrows` →
  `test_run_as_narrows_only_the_personal_account`. `test_no_approval_line_on_a_vault_without_access_or_a_lock` →
  `test_approval_line` (same input: no access table, no lock).
- test_access_lock: `test_approved_at_is_utc` → `test_lock_header`.
- test_refusals: `test_one_megabyte_default_cap` → `test_past_the_cap_the_newest_half_is_kept`;
  `test_a_torn_last_line_loses_only_itself` → row of `test_unreadable_lines_are_skipped`.
- test_access_cli: `test_approve_without_a_terminal_exits_2_and_writes_nothing` + `test_approve_writes_a_lock_whose_hash_matches_canonical`
  → `test_approve_without_a_terminal_exits_2_and_with_yes_writes_a_lock_whose_hash_matches_canonical`.
  `test_approve_calls_regenerate_once_with_the_lock_hash` + `test_approve_with_nothing_changed_still_regenerates_deny_rules`
  → `test_approve_calls_regenerate_once_with_the_lock_hash_even_with_nothing_changed`.
  `test_show_lists_zones_lock_and_the_path_decision`, `test_show_counts_refusals_by_rule_and_path`,
  `test_show_says_when_the_lock_is_behind`, `test_show_without_a_lock_says_nothing_is_approved` →
  `test_show_lists_zones_lock_the_path_decision_and_refusals`.
  `test_approve_from_a_work_config_folder_refuses`, `test_show_from_a_work_account_refuses` → rows of
  `test_changing_commands_refuse_a_work_account` (every row now checks exit 1, the refusal text, `tuncarp` named,
  `professional/tuncarp` not printed, and the whole vault tree unchanged, which covers the lock bytes).
  `test_scope_add_twice_is_a_no_op` → `test_scope_add_writes_tables_that_validate`.
  `test_purge_apply_without_a_terminal_exits_2` + `test_purge_apply_removes_the_tags_and_keeps_every_note` →
  `test_purge_apply_asks_then_removes_the_tags_and_keeps_every_note` (the first ends with the tree unchanged, so the
  second starts from the same state). `test_export_and_purge_survive_a_note_that_is_not_utf8` → its binary note is
  written first in `test_export_takes_the_zone_its_log_and_notes_the_account_touched` and
  `test_purge_reports_and_changes_nothing`, both of which run the same commands and must exit 0.
  `test_a_command_on_a_0_6_x_manifest_is_refused_and_changes_nothing` (7 cases) and `test_transcript_grep_by_account`
  (3 cases): one setup, the same table of inputs and expected values in a loop.
- test_prescan: `test_hits_are_listed_and_nothing_changes_without_a_terminal`, `test_hits_with_yes_are_written`,
  `test_grant_on_a_shared_zone_scans_too` → `test_hits_stop_zone_add_and_grant_without_a_terminal_and_yes_writes_them`.
  `test_repo_commit_messages_are_scanned`, `test_repo_tracked_files_and_secret_names_are_scanned`,
  `test_a_secret_named_note_in_the_zone_is_a_hit` → `test_repo_commits_tracked_files_and_secret_names_are_scanned`.
- test_scope_cli: `test_add_fills_the_project_template`, `test_add_keeps_the_rest_of_the_manifest`,
  `test_export_with_no_log_lines`, `test_add_rerun_after_a_crash_finishes_the_folders` →
  `test_add_fills_the_template_keeps_the_manifest_and_a_rerun_after_a_crash_finishes_the_folders`.
  `test_add_overlapping_an_existing_zone_fails_and_restores` + `test_add_rejects_a_name_that_is_no_account_id` (3) →
  `test_add_of_an_overlapping_zone_or_a_name_that_is_no_account_id_fails_and_restores`.
- test_suggest: `test_unresolved_targets_are_listed_once_including_dot_folders`, `test_an_ambiguous_basename_is_never_offered`,
  `test_a_hard_denied_target_is_never_grantable`, `test_a_professional_target_is_another_orgs_zone` →
  `test_unresolved_ambiguous_hard_denied_and_other_org_targets_are_reported_never_offered` (one alpha note links all
  targets; same kinds, same report lines, no offers). `test_approve_with_an_unchanged_table_offers_nothing` →
  end of `test_declining_every_suggestion_approves_what_yes_approves`. `test_access_suggest_refuses_anything_but_a_shared_zone`
  (4) → loop at the end of `test_access_suggest_without_a_terminal_lists_and_exits_0`.

## Removals (name → the test that subsumes it)

- `test_access.py::test_deny_beats_a_write_grant` → `test_decide_for_tuncarp[01-Projects/Tuncarp/Secret/plan.md-...]`
  (write refused) + `test_decision_names_zone_and_rule` (rule `deny 01-Projects/Tuncarp/Secret`); `_judge` checks deny
  before and independent of the action.
- `test_denyrules.py::test_rules_cover_the_vault_and_the_personal_repos_only` → `test_regenerate_writes_the_rules_and_its_record`
  (refresh writes exactly `deny_rules`' list; same expected list). The `repos is None` branch stays covered by the
  direct `deny_rules` calls left in the file.
- `test_denyrules.py::test_a_shared_read_grant_drops_the_repo` → `test_approve_regenerates_the_settings` (same grant,
  same two assertions on the settings written from `deny_rules`).
- `test_denyrules.py::test_a_read_write_grant_denies_nothing` → `test_own_stale_rules_are_removed` (same grant; asserts
  no Kioku rule in the deny list written from `deny_rules`).
- `test_suggest.py::test_a_wiki_link_to_a_personal_note_is_a_personal_suggestion` → `test_counted_link_forms[wiki]`.
- `test_suggest.py::test_a_denied_target_is_not_reachable_so_it_is_reported` →
  `test_bug_sweep_v7.py::test_a_target_denied_to_a_reader_of_its_zone_is_reported_not_offered` (identical manifest and
  files, same assertions plus the report line).

## Fixtures folded

- `as_personal(world, monkeypatch)` moved from `test_suggest.py` to `access_world.py`; it replaces four copies of the
  env loop in `test_access_cli.py`.
- `edit(world, old, new)` in `test_suggest.py` replaces five read-replace-write manifest edits (`ALPHA_GRANT.format()`
  replaces the hand-written brace unescaping).
- `test_denyrules.py::test_the_vault_as_a_repo_under_projects_root_is_not_listed_twice` uses the `world` fixture
  instead of building the same world itself.
- No `conftest.py` change.

## Gates

- Full suite with coverage (`env -u CLAUDE_CONFIG_DIR uv run --with pytest-cov pytest -q --cov=erudition --cov-branch --cov-report=term`):
  `1985 passed, 8 skipped, 1 deselected in 503.37s`. Every module's Stmts/Miss/Branch/BrPart is identical to
  `coverage-13-start.md` (TOTAL 8230 / 273 / 2768 / 100).
- Eval-named tests: every name in `eval-named-tests.md` is still a test file or a test function.
- `uv run ruff check tests`: All checks passed.
- `measure.py` tests row 156382 → 154980 tokens; `pytest --co -q | tail -1`: 2042 → 1993.
- mutmut not run (coordinator runs the comparison).
