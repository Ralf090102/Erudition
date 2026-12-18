# Gaps: digest group (digest, dailynote, state, verdicts, memory_sync)

Branch `v11/gaps-digest` from 84f7b7e. Line numbers below are the triage's (HEAD 440a32d, same `erudition/` as 84f7b7e).

Bite proofs: each statement (or line range) replaced by `pass` at its indentation in the worktree, the named test file run
with `pytest -x -p no:randomly`, then the file restored (`scratchpad/bite.py`). "bites" = the run failed. Bites for the
pending-section rows were run while `find_heading` was briefly rewritten (lines shifted by 3); the statements mutated are
the ones named here.

## Counts

- gap-high: 4 of 4 pinned.
- gap-low: 38 of 44 rows pinned (digest 31 of 34, dailynote 5 of 8, state 1 of 1, verdicts 1 of 1); 6 left with a
  reason (digest 208-209, 212-213, 339; dailynote 58-59, 90, 91). digest 364 counts as pinned, but its bite shows only
  on Windows.
- dead: 3 deleted (digest 406-407, state 26, verdicts 40), 1 left (dailynote 133: mypy needs it).
- bugs: none found.
- New test functions: 2 (`test_digest.py::test_a_draft_the_interface_refuses_is_an_error_and_retried`,
  `test_pending.py::test_the_pending_section_keeps_one_blank_line_before_a_heading`, 4 parametrize cases).
  Every other pin is an assertion or a step added to an existing test.

## erudition/digest.py

| lines | verdict | final state |
|---|---|---|
| 53 | gap-low | pinned: `test_backfill_end_to_end` asserts `os_tag() in ("mac", "win", "linux")`. Bites (None). |
| 77-78, 78 | gap-low | pinned: `test_cli_runs_and_json` runs a second `--backfill` and asserts the line ends `Nothing to digest since <iso>.`. Both bite. |
| 87-88, 88 | gap-low | pinned: `test_backfill_end_to_end` asserts `git repos skipped: Notes (vault)` in the text (the fixture's allowlisted vault folder). Both bite. |
| 89 | gap-low | pinned: `test_dry_run_writes_nothing` asserts `would write: ` in the text. Bites. |
| 90 | gap-low | pinned: `test_a_draft_the_interface_refuses_is_an_error_and_retried` asserts `\n⚠️ 111111112222: ` in the text. Bites. |
| 131-133 | gap-low | pinned: `test_backfill_skips_quiet_window_and_advances` adds an empty transcript; asserts `skipped["no prompts"] == 1` and no errors. 131-133, 132, 133 bite. |
| 139 | **gap-high** | pinned: `test_rerun_resume_approve_discard` gains a step: the draft is pending, the transcript grows, the repo leaves `[automation.projects]` → `skipped == {"not allowlisted": 1}`, `llm == 0`, no errors. Bites. |
| 155-157 | **gap-high** | pinned: `test_rerun_resume_approve_discard` asserts the unchanged rerun made no summariser call (`again.llm == 0`). Bites. |
| 171-172, 172 | gap-low | pinned: `test_refused_summary_is_not_written` asserts the state records `refused`. Both bite (KeyError). |
| 173 | gap-low | pinned: same test asserts `report.errors == []`. Bites. |
| 186-188 | **gap-high** | pinned: new `test_a_draft_the_interface_refuses_is_an_error_and_retried`: an interface without `auto:session@*` → one error naming the id, no skip, no state entry; with the normal interface the next run writes it. Bites. |
| 196 | gap-low | pinned: same new test deletes the state file and reruns → `skipped == {"unchanged": 1}`. Bites. |
| 208-209 | gap-low | left: reaching it needs a transcript with no `cwd` and a scoped run started from inside a shared repo (new transcript shape + chdir); no existing test has that setup. |
| 212-213 | gap-low | left: needs the vault folder under `projects_root` and claimed by a shared zone; the scope fixtures keep the vault outside `code/`, so it needs a new world. |
| 215-216 | gap-low | pinned: `test_a_shared_repo_session_logs_to_its_project_with_the_account_tag` (all 4 cases) adds a transcript outside `projects_root` and asserts the skipped count (`1`/`2 not allowlisted`), which also rules out an error line. Bites. |
| 221-222, 222 | gap-low | pinned: same assertion; in the read+write (no log) cases the session is `not allowlisted`, not `outside the scope`. Both bite. |
| 226-227, 227 | gap-low | pinned: same test adds a second project note `01-Projects/Kestrel/Decks/Decks.md` in the zone; the drafted cases still draft to `[[Kestrel]]`. Both bite. |
| 254 | gap-low | pinned: `test_backfill_end_to_end` asserts `report.git_skipped == {"Notes": "vault"}`. Bites. |
| 275-279, 276-279, 277 | gap-low | pinned: `test_backfill_end_to_end` asserts a `.erudition/git-counted/2026-12-0*.json` day file exists. All three bite. |
| 320 | gap-low | pinned: the `Nothing to digest since <iso>.` assertion (77-78). Bites. |
| 339 | gap-low | left: observable only through `os.utime` on the lock (a spy on an internal call) or a run longer than 600 s. |
| 364 | gap-low | pinned for Windows only: `test_cli_runs_and_json` asserts `digest.lock` is gone after a run. On macOS deleting 364 does not bite (POSIX unlinks an open file); deleting the `unlink` (369) does bite, so the assertion is live. Windows CI is where 364's bite shows; not provable here. |
| 388-389 | gap-low | pinned: `test_cli_off_and_automation_env` gains steps; manifest without `[notes]` → `digest: the vault declares no note interface…`, exit 0. Bites. |
| 392-393 | gap-low | pinned: same test, `ERUDITION_HOST=laptop` → exact `digest: no projects_root for host laptop in the manifest`. Bites. |
| 394-395, 395 | gap-low | pinned: same test, `[automation] enabled = true` with no projects → exact `digest: no allowlisted projects ([automation.projects])`. 394-395 bites (395 alone is the same `return`). |
| 406-407 | **dead** | deleted, confirmed: `run_as` returns a name only for an `account`-kind Account (access.py:983-985), which `current_account` builds only from an `AccessTable` lock (access.py:947-951; the same `lock` is passed), or on the personal path after access.py:990 refused a non-table. Replaced by `assert isinstance(lock, access.AccessTable)`: mypy needs the narrowing (2 arg-type errors without it). |
| 410-411 | gap-low | pinned: `test_hooks_scope.py::test_unknown_scope_digest_fails_cleanly` drops the account's `config_dir`, re-approves, and asserts exit 0 and exactly `digest: account tundra has no config_dir`. Bites (TypeError). |
| 426-428 | equivalent | untouched. |
| 440 | caught | skipped, per the task. |
| 455 | gap-low | pinned: `test_cli_usage` asserts stdout starts `usage: erudition digest` (argparse's `print_usage` writes to stdout, not stderr as the triage sketch said). Bites. |
| 472 | **gap-high** | pinned: `test_cli_lock_held` asserts no Daily and no state file after the `already running` run. Bites. |
| 480-481, 481 | gap-low | pinned: `test_scoped_digest_writes_one_amber_draft` asserts stderr holds `digest: 1 session(s) dropped: no log grant on their project` (the fixture's Personal-Repo session). Both bite. |

## erudition/dailynote.py

| lines | verdict | final state |
|---|---|---|
| 55-60, 56, 155 | caught | untouched. |
| 58-59 | gap-low | left: the regression is a hang, so a test needs its own timeout plus a mode-000 file (skipped on Windows and as root); the bite run would hang rather than fail. |
| 60 | equivalent | untouched. |
| 90, 91 | gap-low | left: only observable by spying `os.fsync`/`os.fstat` inside `write_atomic` (implementation-coupled); crash safety can't be tested by crashing. |
| 133 | **dead** | left: mypy's warn_no_return reports `Missing return statement` for `-> int | None` without it. A `next(...)` rewrite cut 3 code lines but raised tokens 1122 → 1125, which rules.md reverts. |
| 174 | gap-low | pinned: `test_pending.py::test_add_to_daily_without_log_section` asserts the Daily ends `## Notes\nhi\n\n## Log\n-\n\n## Log (pending)\n<line>\n`. Bites. |
| 177-178 | gap-low | pinned: new `test_the_pending_section_keeps_one_blank_line_before_a_heading` case 1 (`insert_pending` before `## Notes`). Bites. |
| 191-193, 192 | gap-low | pinned: same test, case 3 (`drop_empty_pending` with the section last: trailing blanks collapse). Both bite. |
| 194-195 | gap-low | pinned: same test, case 4 (no blanks around the section: one blank is put back before `## Notes`). Bites. |

## erudition/state.py

| lines | verdict | final state |
|---|---|---|
| 26 | **dead** | deleted. Only reader is `digest.py:318` `data.get(...)`. Side effect to know about: a `digest-state.json` written before the first backfill no longer holds `"last_run": null` (derived, untracked, nothing reads the key by subscript). Docstring shape updated. `oracle.py check`: identical. |
| 56 | gap-low | pinned: `test_pending.py::test_approve_edit_discard` asserts a resolved id that the state never saw gets a tz-aware `last_seen` (what the 60-day pruning needs). Bites (KeyError). |

## erudition/verdicts.py

| lines | verdict | final state |
|---|---|---|
| 37-38, 38 | equivalent | untouched. |
| 40 | **dead** | deleted, confirmed: the only caller (`pending.resolve_pending`, pending.py:281) runs inside `logline.vault_lock` (whose `file_lock` calls `ensure_workdir(.erudition)`) and after `_write` → `write_atomic` → `ensure_workdir`. No test calls `verdicts.append` directly (grep). |
| 64 | gap-low | pinned: `test_a_record_with_a_wrong_field_type_is_unreadable_not_a_crash` adds a record with `resolved_at: "nope"` and asserts the whole `--stats` output (code 0, `skipped 1 unreadable lines`). Bites (ValueError traceback). |

## erudition/memory_sync.py

| lines | verdict | final state |
|---|---|---|
| 48 | equivalent | untouched. |

## Tally

| | pinned | deleted | left | bugs |
|---|---|---|---|---|
| gap-high (4) | 4 | | | |
| gap-low (44) | 38 | | 6 (digest 208-209, 212-213, 339; dailynote 58-59, 90, 91) | |
| dead (4) | | 3 | 1 (dailynote 133) | |

digest 364 is counted as pinned with its bite visible only on Windows.

## Tests

- Added: `tests/test_digest.py::test_a_draft_the_interface_refuses_is_an_error_and_retried`,
  `tests/test_pending.py::test_the_pending_section_keeps_one_blank_line_before_a_heading` (4 cases).
- Extended (assertions or steps only; no existing assertion changed): test_digest.py `test_backfill_end_to_end`,
  `test_rerun_resume_approve_discard`, `test_dry_run_writes_nothing`, `test_backfill_skips_quiet_window_and_advances`,
  `test_refused_summary_is_not_written`, `test_cli_off_and_automation_env`, `test_cli_runs_and_json`,
  `test_cli_lock_held`, `test_cli_usage`; test_hooks_scope.py `test_scoped_digest_writes_one_amber_draft`,
  `test_unknown_scope_digest_fails_cleanly`, `test_a_shared_repo_session_logs_to_its_project_with_the_account_tag`
  (gains `capsys`); test_pending.py `test_add_to_daily_without_log_section`, `test_approve_edit_discard`;
  test_verdicts.py `test_a_record_with_a_wrong_field_type_is_unreadable_not_a_crash`.
- The summariser is the existing fake script (or a monkeypatched `summarise` in the scope tests): the pins prove when
  it is called and what is written, not what a real `claude -p` returns.

## Gates

- `env -u CLAUDE_CONFIG_DIR uv run pytest -q`: 1897 passed, 8 skipped, 1 deselected (run 1, before the
  find_heading restore); run 2 on the final code: 1897 passed, 8 skipped, 1 deselected.
- `uv run ruff check erudition tests`: All checks passed.
- `uv run mypy erudition`: Success: no issues found in 35 source files.
- `env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check`: `oracle: identical`.
- `uv run python specs/v11/oracle.py strings`: diffed against the same command on 84f7b7e's modules; the only changes are
  `' ('` 38 → 37 and `')'` 75 → 74 (the removed `ScopeError(f"{access.NOT_APPROVED} ({lock.kind})")`) and `'last_run'`
  one occurrence fewer (state.py:26). All three are strings removed with dead code.
- `uv run python specs/v11/measure.py --files` (code lines / tokens, 84f7b7e → final):
  digest.py 402/3223 → 401/3214; dailynote.py 114/1122 → 114/1122; verdicts.py 70/598 → 69/584;
  state.py 44/404 → 43/396; memory_sync.py 28/242 → 28/242.
