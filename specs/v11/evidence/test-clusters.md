# v11 ticket 13: test clusters

A test file belongs to the wave-2 module group (plan, tickets 03-11) whose modules it
imports and calls most (counted from `erudition.<module>` imports and `<module>.<name>(` calls).
Protected files (ticket 13 Definition 2) are not reduced; `test_concurrency_accounts.py` (stdio, left
out of mutation runs) and `test_release_workflow.py` (scripts only) are kept whole too. Overrides: a
file named for a module goes to that module's group.

## hooks (7)

- `tests/test_doctor_brief.py`
- `tests/test_gate.py`
- `tests/test_guard.py`
- `tests/test_guard_repos.py`
- `tests/test_hooks.py`
- `tests/test_hooks_scope.py`
- `tests/test_smoke_fixes_v6.py`

## access-core (6)

- `tests/test_access.py`
- `tests/test_access_account.py`
- `tests/test_access_lock.py`
- `tests/test_bug_sweep_v6.py`
- `tests/test_bug_sweep_v7.py`
- `tests/test_refusals.py`

## access-cli (5)

- `tests/test_access_cli.py`
- `tests/test_denyrules.py`
- `tests/test_prescan.py`
- `tests/test_scope_cli.py`
- `tests/test_suggest.py`

## server (8)

- `tests/test_cli.py`
- `tests/test_config.py`
- `tests/test_personal_snapshot.py`
- `tests/test_provenance.py`
- `tests/test_search_index.py`
- `tests/test_server.py`
- `tests/test_server_scope.py`
- `tests/test_taxonomy.py`

## setup (9)

- `tests/test_bootstrap.py`
- `tests/test_bootstrap_scope.py`
- `tests/test_claude_md_refresh.py`
- `tests/test_doctor.py`
- `tests/test_doctor_json.py`
- `tests/test_doctor_summarizer.py`
- `tests/test_portable_hooks.py`
- `tests/test_render_installed.py`
- `tests/test_scope.py`

## upgrade (1)

- `tests/test_upgrade.py`

## notes (6)

- `tests/test_interface.py`
- `tests/test_lint.py`
- `tests/test_manifest.py`
- `tests/test_render_current.py`
- `tests/test_render_dashboard.py`
- `tests/test_render_nested.py`

## digest (11)

- `tests/test_bug_sweep_v4.py`
- `tests/test_digest.py`
- `tests/test_digest_hooks.py`
- `tests/test_digest_logged.py`
- `tests/test_gitsource.py`
- `tests/test_pending.py`
- `tests/test_redact.py`
- `tests/test_review_fixes.py`
- `tests/test_summarise.py`
- `tests/test_transcript.py`
- `tests/test_verdicts.py`

## writes (6)

- `tests/test_ci_flakes.py`
- `tests/test_dailynote.py`
- `tests/test_git_sync.py`
- `tests/test_git_utils.py`
- `tests/test_logline.py`
- `tests/test_single_lock.py`

## protected (10)

- `tests/test_canary.py`
- `tests/test_canary_v6.py`
- `tests/test_code_rules.py`
- `tests/test_concurrency_accounts.py`
- `tests/test_model_concurrency.py`
- `tests/test_readme_examples.py`
- `tests/test_release_check.py`
- `tests/test_release_workflow.py`
- `tests/test_smoke.py`
- `tests/test_stress.py`
