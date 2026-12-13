# Ticket 13 floor: digest cluster

Branch `v11/13-digest` from 4f99c6a. Files: the 11 under `## digest` in `test-clusters.md`. Only `tests/` changed.

## Numbers

| | before (4f99c6a) | after |
|---|---|---|
| tests collected, cluster files | 274 | 267 |
| tests collected, whole suite | 2042 | 2035 |
| test tokens, cluster files (`measure.py --files`) | 22437 | 21311 |
| test code lines, cluster files | 2620 | 2503 |
| `measure.py` tests row (code / tokens) | 18933 / 156382 | 18816 / 155256 |

Per file, tokens before → after: test_digest 3716 → 3679, test_review_fixes 3255 → 2904, test_gitsource 3232 → 2972, test_digest_hooks 2783 → 2627, test_pending 2365 → 2368, test_transcript 1477 → 1541 (took review_fixes' commit-message table), test_summarise 1237 → 1176, test_verdicts 1446 → 1387, test_digest_logged 1567 → 1298, test_bug_sweep_v4 744 → 744, test_redact 615 → 615.

## Removals (name → the test that subsumes it)

- `test_digest_hooks::test_session_end_does_nothing[no-id]` → `test_session_end_without_a_session_id_says_so`: same manifest, same stdin `{"cwd": "/x"}`, same `code == 0`, `payload == {}`, `launches == []`, plus the exact stderr line.
- `test_summarise::test_parse_summarizer_keeps_tools_equals_as_one_word` → `test_default_summarizer_command_runs_claude_in_safe_mode_with_no_tools`: `_command(DEFAULT_SUMMARIZER)` is `parse_summarizer` plus appended flags, and that test asserts the whole argv, `--safe-mode`, `--tools=` included.

## Merges (old names → new name)

- `test_digest_hooks::test_stop_puts_the_lint_message_before_the_scan_hit` + `test_stop_holds_the_commit_when_the_note_interface_cannot_be_loaded` → `test_stop_holds_the_commit_when_the_note_interface_cannot_be_loaded` (same fixture and input; all assertions of both kept).
- `test_digest::test_cli_lock_held` → new case `pid only` (lock text `"123"`) of `test_cli_lock_of_a_dead_run_is_taken_over`; its "no Daily, no state" assertion now runs for every blocked case.
- `test_pending::test_approving_the_last_line_removes_the_pending_section_cleanly` → folded into `test_add_creates_daily_with_pending_after_log` (same draft; approve after the add assertions; exact substring assertions kept).
- `test_summarise::test_summarizer_stdin_is_the_formatted_prompt` → folded into `test_json_reply` (same `json` run; the exact `PROMPT.format(...)` equality and every heading/limit assertion kept, so the v10/01 eval check still finds them in `test_summarise.py`).
- `test_review_fixes::test_workdir_ignores_itself` + `test_state_save_creates_ignored_workdir` → `test_workdir_ignores_itself`, now through the public `state.save` (asserts the `.gitignore`'s last line is `*`, stronger than "exists"); the negative `ensure_workdir(other)` check kept.
- `test_review_fixes::test_pending_list_bad_days_is_usage` → inputs `abc` and `²` added to `test_pending::test_cli_approve_all_list_days_and_usage` (CLI → `pending.run`, same exit code 2).
- `test_review_fixes::test_commit_messages_shells` (8 cases) → moved into the table of `test_transcript::test_commit_messages` (same function, every input and expected value).
- Parametrised (count unchanged, tokens down):
  - `test_digest_logged`: `test_the_project_matches_case_insensitively`, `test_an_already_logged_result_counts` → cases of `test_a_session_ending_in_its_own_log_gets_no_draft` (now also assert the `logged` state); `test_a_prompt_after_the_log_keeps_the_draft`, `test_an_edit_after_…`, `test_a_commit_after_…`, `test_a_log_for_another_project_…`, `test_an_errored_log_call_…`, `test_text_that_only_mentions_the_tool_…`, `test_a_subagent_log_doesnt_count`, `test_a_log_reported_as_failed_text_keeps_the_draft` (3), `test_a_log_call_with_no_result_…`, `test_an_edit_sent_with_the_log_call_counts_as_after`, `test_a_failed_second_log_doesnt_hide_work_sent_with_it` → `test_work_after_the_log_or_a_log_that_missed_keeps_the_draft` (13 cases, records unchanged).
  - `test_verdicts`: `test_a_discard_records_no_final_line`, `test_an_edit_identical_to_the_draft_is_an_approve`, `test_a_scoped_approve_with_unchanged_text_is_an_approve` → cases of `test_an_edit_records_edited_with_the_new_line`; each now asserts verdict, draft and exact final line (the scoped case's `endswith` became the full line).
  - `test_gitsource`: `test_a_commit_on_a_detached_linked_worktree_counts` → case `--detach` of `test_commits_on_a_linked_worktrees_branch_count`; `test_latest_names_the_newest_commit_whatever_the_folder_order` → case of `test_two_folders_of_one_project_share_one_line` (commit subjects are now `In one`/`In two`; the behaviour, newest commit wins whatever the folder order, is the same); `test_a_failing_git_log_skips_the_repo_and_says_so` → case `log` of `test_a_failing_patch_id_skips_the_repo_and_keys_nothing` (patch-id's extra checks kept for its case).

## Fixtures and helpers folded

- `INTERFACE`, `write`, `git` now imported from `test_digest` in `test_digest_hooks`, `test_review_fixes`, `test_gitsource` (`git` only) and `test_pending` (`INTERFACE` only); the copies were identical text (`test_digest.git` passes `os.environ` plus extras, the same environment a bare `subprocess.run` inherits). The bare-repo `subprocess.run` in `repo_vault` now uses `git`.
- `test_review_fixes::_seeded(vault, rel, text)` replaces three copies of the repo-init-and-seed block.
- `test_digest_logged::_both(log, edit)` builds the "log call and edit in one message" record two cases shared.

No `conftest.py` change. No `erudition/`, `scripts/` or protected file touched.

## Gates

- Full suite with coverage (one full run): `env -u CLAUDE_CONFIG_DIR uv run --with pytest-cov pytest -q --cov=erudition --cov-branch --cov-report=term` → `2027 passed, 8 skipped, 1 deselected in 506.49s`; the coverage table is identical to `coverage-13-start.md` on every row (TOTAL 8230 / 273 / 2768 / 100, 96%).
- Eval-named tests: every name in `eval-named-tests.md` still defined (grep loop: nothing missing).
- `uv run ruff check tests` → `All checks passed!`
- `measure.py` tests row 156382 → 155256 tokens; `pytest --co -q | tail -1` 2042 → 2035.
- mutmut not run (per brief); every removal above is a subset or a fold with the same inputs and expected values.
