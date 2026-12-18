# Gaps report: hooks group (erudition/hooks.py)

Branch `v11/gaps-hooks`, based on c1a7094 (not 84f7b7e: the coordinator's instruction; `erudition/` there is the tree the
probe's line numbers refer to). Triage: `hooks.triage.md`. Line numbers below are c1a7094's.

## Deviations

- Base c1a7094 instead of 84f7b7e, as instructed.
- One behaviour change, a bug fix (item 4 of the brief): line 408. See "Bugs".
- One pre-existing bug is reported, not fixed (the scoped hooks read `./erudition.toml`): the fix belongs in
  `config.load_config` or a hook-only loader, outside this group, and the right precedence for `ERUDITION_CONFIG`
  in a scoped hook is not settled by any doc.
- Bite proofs: each row was replaced by `pass` exactly as the probe does (same line numbers) and the changed test file
  run; every pinned row failed, every run on the unmutated tree passed.

## Per row

| lines | verdict | final state |
|---|---|---|
| 83 | gap-low | pinned by `test_hooks.py::test_session_start_payload_reports_a_note_it_cannot_read`; bite: 1 failed |
| 92-93 | gap-low | pinned by `test_hooks.py::test_session_start_payload_reads_configured_note`; bite: 1 failed |
| 103-104 | gap-low | pinned by `test_hooks.py::test_run_hook_cli_unknown_subcommand_returns_empty_payload` (a fake tty stdin); bite: 1 failed |
| 174 | gap-low | pinned by `test_hooks.py::test_the_memory_mirror_refuses_a_v6_accounts_config_folder`; bite: 1 failed |
| 178 | gap-high | pinned by the same test (manifest broken, the lock alone names acme's folder); bite: 1 failed |
| 193 | equivalent | left: mypy `Missing return statement` without it |
| 200-201, 201 | gap-low | pinned by `test_digest_hooks.py::test_stop_without_a_declared_interface_still_commits` (digest off, broken interface, Stop still commits); bite (200-201): 1 failed; 201 is the same body |
| 264 | dead | deleted |
| 408 | gap-high + bug | fixed and pinned by `test_digest_hooks.py::test_session_end_ignores_project_dir`; red before the fix, bite after: 1 failed |
| 430 | gap-low | pinned by `test_portable_hooks.py::test_session_start_warns_instead_of_failing_on_a_broken_manifest`; bite: 1 failed |
| 432-433 | gap-low | pinned by `test_digest_hooks.py::test_session_start_without_automation_adds_nothing[False]` (new parametrize case); bite: 1 failed |
| 537 | gap-high | pinned by `test_hooks_scope.py::test_a_refused_hook_is_logged` (`_active_scope` faked to return the account after the lock went away, the race and the bug below both reach this); bite: 1 failed |
| 541-546 | gap-high | pinned by the same test; bite: 1 failed |
| 572 | dead | deleted |
| 603 | dead | deleted |
| 623 | equivalent | left: mypy needs it |
| 630-631, 631 | equivalent | left: `test_claude_md_refresh.py::test_session_start_re_renders_after_a_pulled_lock` (subprocess) fails on both deletions |
| 636 | gap-low | pinned by new `test_hooks_scope.py::test_a_scoped_brief_that_cannot_be_built_is_the_header_alone`; bite: 1 failed |
| 637 | gap-low | pinned by the same new test; bite: 1 failed |
| 662 | gap-low | pinned by `test_hooks_scope.py::test_cwd_outside_projects_root_gets_the_index_note`; bite: 1 failed |
| 683-684 | gap-low | pinned by `test_hooks_scope.py::test_oversize_brief_is_capped_and_keeps_the_header` (a 3000-char ticket); bite: 1 failed |
| 700-701, 701 | gap-low | pinned by `test_hooks_scope.py::test_version_and_host_status`; bite (700-701): 1 failed |
| 715-720 | gap-low | pinned by `test_hooks_scope.py::test_unmapped_repo_gets_the_index_note_brief` (a shared Kestrel project sorts first); bite: 1 failed |
| 716-717, 717 | gap-low | left: the filter only changes the answer for nested zone entries (a professional zone entry the account can't log to, inside a folder another zone lets it log to); no shipped manifest has that shape, and the test would need a new zone table for one branch |
| 719-720 | gap-low | pinned by the 715-720 test; bite: 1 failed |
| 720 | gap-low | pinned by the 715-720 test; bite: 1 failed |
| 750 | equivalent | left: mypy needs it |
| 790 | equivalent | left: mypy needs it |
| 835 | gap-low | pinned by `test_hooks_scope.py::test_session_start_brief_for_a_mapped_repo` (a legend table before the board); bite: 1 failed |
| 850 | gap-high | pinned by `test_hooks_scope.py::test_scoped_stop_mirrors_no_memory`; bite: 1 failed |
| 866 | gap-low | pinned by `test_hooks_scope.py::test_scoped_stop_holds_the_commit_when_the_note_interface_cannot_be_loaded`; bite: 1 failed |
| 897-898 | gap-high | pinned by `test_hooks_scope.py::test_a_manifest_outside_the_vault_never_holds_the_stop`; bite: 1 failed |
| 909 | gap-high | pinned by `test_hooks_scope.py::test_scoped_session_end_launches_the_scope_digest_without_config_dir`; bite: 1 failed |
| 959-960, 960 | equivalent | left: performance only (`guard.account_block("")` returns None) |
| 963 | gap-low | pinned by `test_guard_repos.py::test_an_unreadable_command_is_blocked_for_a_work_account` (new case `{"command": 7}`); bite: 1 failed |
| 980-981, 981 | gap-low | pinned by `test_hooks_scope.py::test_without_a_vault_no_lock_from_cwd_is_trusted`; bite (980-981): 1 failed |
| 1021 | dead | deleted |
| 1023 | dead | deleted |
| 1068-1069 | gap-low | pinned by `test_denyrules.py::test_one_unreadable_settings_file_does_not_stop_the_others`; bite: 1 failed |
| 1071-1072, 1072 | gap-low | pinned by `test_denyrules.py::test_session_start_regenerates_from_a_newer_lock`; bite (1071-1072): 1 failed |
| 1097 | gap-low | pinned by `test_guard.py::test_a_crashing_destructive_check_allows_and_says_so` (the ticket gate crashing); bite: 1 failed |
| 1177-1179 | gap-high | pinned by `test_hooks_scope.py::test_a_refused_hook_is_logged`; bite: 1 failed |

Counts: pinned 34 rows, deleted 5, left 10 (8 equivalent, 2 gap-low), bugs 2 (1 fixed, 1 reported).

Tally by final state: gap-high 8/8 pinned; gap-low 26/28 pinned, 2 left (716-717, 717); dead 5/5 deleted;
equivalent 8 left.

## Bugs

1. **Line 408, pre-existing (same call at 5a35ca2), fixed.** A personal SessionEnd refreshed the deny rules of
   `_hook_config().vault_path`, which is `$CLAUDE_PROJECT_DIR` when the vault is configured in the user-level file, so
   a session ending in any repo ran `denyrules.refresh(<repo>)`. `_session_end`'s docstring rules it out ("Config from
   the user-level file, never $CLAUDE_PROJECT_DIR"). Now `_refresh_deny_rules(config.vault_path)`, the same config the
   digest uses. Red run (test first, user-level config file + `CLAUDE_PROJECT_DIR` = another folder):
   `assert [PosixPath('/…/test_session_end_ignores_proje0')] == [PosixPath('/…/test_session_end_ignores_proje0/vault')]`
   → after the fix `25 passed` (test_digest_hooks.py).
2. **Scoped hooks read `./erudition.toml`, pre-existing (5a35ca2's `_load_scope` also calls `load_config()`), reported.**
   `_active_scope` judges the account with `configured_vault_path()` (never the working folder), then `_load_scope`
   loads `load_config()`, which ranks `erudition.toml` in the working folder above the user-level file. Reproduced:
   user config → vault, `./erudition.toml` → an empty folder; scoped session-start says `access not approved for this
   account: ask the user (tundra: missing)` and writes `access-refusals.jsonl` into the empty folder. A folder with a
   hash-consistent lock would get the scoped hooks' writes (deny rules and CLAUDE.md for the account's config folder
   named in that lock, lint state, commits). Fix proposal for ticket 12: `_load_scope` (and `_session_end`) build the
   config from `configured_vault_path()`, or `load_config` gains `in_cwd=False` for hooks.

## Tests

New test functions: 1 (`test_hooks_scope.py::test_a_scoped_brief_that_cannot_be_built_is_the_header_alone`).
New parametrize cases: 2 (`test_session_start_without_automation_adds_nothing[False]`,
`test_an_unreadable_command_is_blocked_for_a_work_account[…"command": 7…]`).
Extended (assertions added, nothing loosened): `test_hooks.py` ×4, `test_digest_hooks.py` ×2 (+ the parametrize),
`test_hooks_scope.py` ×12, `test_portable_hooks.py` ×1, `test_guard.py` ×1, `test_denyrules.py` ×2.
`test_session_end_ignores_project_dir` now configures the vault through the user-level file instead of
`ERUDITION_VAULT_PATH`, which is what its name says it tests (the env var ranks above `CLAUDE_PROJECT_DIR` and hid the
bug).

## Gates

- `env -u CLAUDE_CONFIG_DIR uv run pytest -q`: `1895 passed, 8 skipped, 1 deselected in 510.97s`
- `uv run ruff check erudition tests`: `All checks passed!`
- `uv run mypy erudition`: `Success: no issues found in 35 source files`
- `env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check`: `oracle: identical`
- `uv run python specs/v11/oracle.py strings`: output byte-identical to the same command on c1a7094's `hooks.py`
  (`strings: 431 gone or fewer, 339 new or more`, all from earlier v11 work); this branch removes no string.
- `uv run python specs/v11/measure.py --files`, `erudition/hooks.py`: c1a7094 `1183 raw, 783 code, 6638 tokens` →
  here `1178 raw, 778 code, 6614 tokens`.
- Probe rerun: all 49 rows replaced by `pass` again in a copy of c1a7094 against the hook, subprocess and stress test
  files: 47 survive, 630-631 and 631 are caught by the subprocess test named above.
