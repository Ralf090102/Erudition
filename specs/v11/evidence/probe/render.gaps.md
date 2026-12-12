# Probe gaps: render group (render, suggest, refusals, upgrade)

Branch `v11/gaps-render` from 4936cc1 (the task's base; the brief's 84f7b7e does not apply). Triage:
`render.triage.md`. Row line numbers are 4936cc1's. Bite runs replaced the statement with `pass` in the working
file (numbers shifted by the dead-code deletions where noted), ran the named test with `-x`, and restored the file;
every run below failed on the mutation and passes on the code.

## Row outcomes

### erudition/render.py

| lines | final state |
|---|---|
| 195-196 | pinned by `test_render_dashboard.py::test_blocked_cell_and_empty_values` (`blocked: [vendor, legal]` → `vendor, legal`); bite: 1 failed |
| 229-230 | pinned by `test_render_dashboard.py::test_repo_forms` (`_attach_board(Entry(repo="Plain"), None)` leaves `repo_missing False`, `repo_path None`); bite: 1 failed |
| 230 | same test; bite: 1 failed |
| 253-254 | pinned by `test_render_current.py::test_parse_board_all_done_and_garbage` (a trailing non-ticket table and a table-less section leave the board unchanged); bite: 1 failed |
| 257 | left: equivalent (mypy `[return]` requires the explicit `return None`) |
| 262-263 | same test as 253-254; bite: 1 failed |
| 265-266 | same test as 253-254; bite: 1 failed |
| 379-380 | pinned by `test_render_current.py::test_recent_cuts_long_lines_at_a_word` (last word before `…` is a whole written word); bite: 1 failed |
| 380 | same; bite: 1 failed |
| 423 | deleted: nobody reads the path; `_write_view`, `write_current`, `write_dashboard` now return None (callers `hooks.py:245, 301, 309` discard it; grep over erudition/, scripts/, specs/v11/*.py, README, tests finds no other reader) |
| 532-533, 533 | left: equivalent (skips one read of `hotspots.json`; same result) |
| 543 | pinned by `test_render_dashboard.py::test_hot_spot_failure_renders_a_dash` (stderr names the repo and the error); bite (now line 541): 1 failed |
| 544 | deleted: the `except` block falls off the end and returns None; `lookup` is unannotated |

### erudition/suggest.py (bite line numbers 2 lower after the 149-150 deletion)

| lines | final state |
|---|---|
| 149-150, 150 | deleted: the personal account can't hold grants (`access.py:503-512` refuses the key; `PERSONAL_ACCOUNT.grants == ()`), so its loop body never ran |
| 161-162, 162 | pinned by `test_suggest.py::test_counted_link_forms[body-aliases-line]` (new parametrize case); bite: 1 failed each |
| 164-165 | **gap-high**, pinned by `test_suggest.py::test_a_frontmatter_property_link_counts` (a note opening `---` with no closing line still yields its link); bite: 1 failed |
| 169 | caught (timeout) |
| 170 | pinned by `test_a_frontmatter_property_link_counts` (`type:` line before `related: "[[Linked]]"`); bite: 1 failed |
| 171 | pinned by `test_suggest.py::test_frontmatter_aliases_are_not_links` (inline `aliases: ["[[Linked]]"]`); bite: 1 failed |
| 175 | pinned by `test_frontmatter_aliases_are_not_links` (second block item is the link); bite: 1 failed |
| 222-223, 223 | pinned by `test_suggest.py::test_own_zone_and_reachable_targets_are_skipped` (acme denies `Shared/Alpha/Other.md`; `[[Other]]` still reports nothing); bite: 1 failed each |
| 238 | pinned by `test_suggest.py::test_two_targets_in_one_shared_zone_are_one_prompt_unioned_with_a_log_grant` (prompt holds `  linked from Shared/Alpha/Alpha.md`); bite: 1 failed |

### erudition/refusals.py (bite line numbers 2 lower after the 45/47 deletions)

| lines | final state |
|---|---|
| 45 | deleted: `vault_lock` → `file_lock` already runs `ensure_workdir` on the same `.erudition` folder (`logline.py:444`); import dropped |
| 47 | deleted: CPython's FileIO seeks to the end on opening in append mode, so `tell()` is already the size |
| 80 | left: dead, but the `except` needs a body and `pass` is the same size |
| 90-91 | pinned by `test_bootstrap_scope.py::test_doctor_scope_reports_refusals` (a refusal for account `other` is recorded; the count stays 2); bite: 1 failed for the `if` and for the `continue` |
| 98-99, 99 | left: equivalent; bite against the subprocess test `test_access_cli.py::test_show_counts_refusals_by_rule_and_path`: 1 failed, so it is pinned |

### erudition/upgrade.py

| lines | final state |
|---|---|
| 110, 145, 155, 182 | left: equivalent (mypy `[return]`) |
| 169-170 | left (gap-low): only the refusal wording changes (`os.rename` refuses by itself; the POSIX parent discards `.prev` just before); pinning needs a new scenario |
| 247-250, 347 | caught (timeout) |
| 251 | left: equivalent (busy-poll instead of sleeping; tests inject `sleep`) |
| 450-451 | **gap-high**, pinned by new `test_upgrade.py::test_without_a_vault_or_an_approved_lock_only_the_personal_doctor_runs[no-vault]`; bite: 1 failed |
| 455-456 | pinned by `test_upgrade.py::test_to_with_an_unreadable_manifest_proceeds_as_no_pin` (without `--to` it refuses with `Can't read the machine manifest <path>: …`); bite: 1 failed |
| 473 | pinned by `test_upgrade.py::test_uv_missing_is_refused` (a `uv tool dir` exiting 2 refuses with `` `uv tool dir` failed (error: no dir) ``); bite: 1 failed |
| 478-479 | same test; bite: 1 failed |
| 562-563 | **gap-high**, pinned by the new test `[no-vault]`; bite: 1 failed |
| 568-569 | **gap-high**, pinned by the new test `[vault-without-lock]`; bite: 1 failed |
| 703-704 | left (gap-low): the `⚠️ couldn't delete` line needs a scenario where deleting `.prev` fails after a good install; no test builds one and it would be a new test function |

## Counts

47 rows: pinned 25 (4 gap-high, 21 gap-low), deleted 6 (render 423, 544; suggest 149-150, 150; refusals 45, 47),
left 13 (equivalent 10 incl. the subprocess-pinned refusals 98-99; gap-low 2: upgrade 169-170, 703-704;
dead-no-shrink 1: refusals 80), caught 3 (timeouts). Bugs: none found beyond the gaps (the current behaviour on each
row is the documented one).

## Tests

- New test functions: 1, `test_upgrade.py::test_without_a_vault_or_an_approved_lock_only_the_personal_doctor_runs`
  (2 parametrize cases; it pins 3 gap-high rows and is the only test of upgrade on a vault without an approved lock
  or with no vault at all). POSIX only, like the other install tests: it runs the bin shim.
- New parametrize case: `test_suggest.py::test_counted_link_forms[body-aliases-line]`.
- Extended (added lines, no existing assertion changed): `test_render_dashboard.py::test_blocked_cell_and_empty_values`,
  `::test_repo_forms`, `::test_hot_spot_failure_renders_a_dash` (adds `capsys`),
  `test_render_current.py::test_recent_cuts_long_lines_at_a_word`, `::test_parse_board_all_done_and_garbage`,
  `test_suggest.py::test_a_frontmatter_property_link_counts`, `::test_frontmatter_aliases_are_not_links`,
  `::test_own_zone_and_reachable_targets_are_skipped`, `::test_two_targets_in_one_shared_zone_are_one_prompt_unioned_with_a_log_grant`,
  `test_bootstrap_scope.py::test_doctor_scope_reports_refusals`,
  `test_upgrade.py::test_to_with_an_unreadable_manifest_proceeds_as_no_pin`, `::test_uv_missing_is_refused` (adds `monkeypatch`).

## Gates

```
env -u CLAUDE_CONFIG_DIR uv run pytest -q          1895 passed, 8 skipped, 1 deselected in 385.93s
uv run ruff check erudition tests                  All checks passed
uv run mypy erudition                              Success: no issues found in 35 source files
env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check    oracle: identical
uv run python specs/v11/oracle.py strings          431 gone or fewer, 339 new or more (its baseline predates v11);
                                                   this branch removes no string literal from erudition/ (git diff 4936cc1)
uv run python specs/v11/measure.py --files (code lines / tokens, 4936cc1 → now)
  erudition/render.py     427 / 4187 → 424 / 4178
  erudition/suggest.py    177 / 1781 → 175 / 1773
  erudition/refusals.py    73 /  625 →  71 /  609
  erudition/upgrade.py    596 / 4676 → 596 / 4676
```
