# Gaps: logline group (logline, manifest, pending)

Branch `v11/gaps-logline` from 0404996 (not 84f7b7e; erudition/ is the probe's tree). Triage: `logline.triage.md`.
No module under `erudition/` changed: the one dead row could not be deleted (below), and no bug was found.

Bite proof: each row's statement(s) replaced by `pass` at the same indent, the named test run, the file restored.
Every pinned row below failed its test under that mutation (`rc=1`) and passes on the current code.

## erudition/logline.py

| lines | final state | test | bite |
|---|---|---|---|
| 108-109 | pinned | `test_server_scope.py::test_recent_log_personal_mode_sees_everything` (extended: a Daily without `## Log` 3 days back, exact output lines) | failed (TypeError) |
| 112-113 | pinned | same test (the blank line before `## Log (pending)` would become a `"<date> "` line) | failed |
| 200-201 | pinned | `test_review_fixes.py::test_upsert_validates` (extended: id-less upsert refusal message) | failed |
| 281 | left (dead) | Falling off the end returns the same None, but `mypy erudition` refuses the implicit return: `logline.py L267: [return] Missing return statement`. Restored. | n/a |
| 296-297 | pinned | `test_logline.py::test_title_placeholder_is_the_file_name` (extended: `_from_template(..., "Fri 5")` gives `# Fri 5`) | failed |
| 312-313 | left (gap-low) | Shows only with a vault file literally named `.md`. | n/a |
| 315-316 | left (gap-low) | Shows only for a project link into `.obsidian/` or `.erudition/`. | n/a |
| 328-341 | equivalent | Pinned on Windows CI by `test_single_lock.py::test_pid_alive`. | n/a |
| 388, 453, 456, 472-473 | equivalent | Spin rate / one sleep / a daemon thread already told to stop. | n/a |
| 390 | pinned | `test_single_lock.py::test_stale_takeover_removes_a_stale_lock` (extended: the next free fd number is unchanged across the takeover) | failed |
| 420 | pinned (gap-high) | new `test_single_lock.py::test_releasing_retries_a_refused_delete_and_never_removes_the_next_holders_lock` | failed (NameError) |
| 424 | pinned (gap-high) | same new test (the re-created lock must survive the release) | failed |
| 467 | pinned | `test_single_lock.py::test_the_lock_names_its_holder` (extended: next free fd unchanged) | failed |
| 422-431, 447-461, 452, 471 | caught | timeout in the probe | n/a |

## erudition/manifest.py

| lines | final state | test | bite |
|---|---|---|---|
| 65 | pinned | `test_manifest.py::test_project_for_case_follows_the_filesystem` (extended: `{"Foo": "A", "foo": "B"}` maps `foo` to `B`) | failed (macOS) |
| 150-151 | left (gap-low) | Needs a new test function: the parametrized `test_wrong_automation_types_name_the_key` prefixes `[automation]`, so a non-table `automation = "on"` can't be a case. Effect: AttributeError instead of `ManifestError("automation must be a table")`. | n/a |
| 193-194 | pinned | `test_manifest.py::test_macos_falls_back_to_the_hostname_when_scutil_gives_nothing` (new param `scutil fails with output`) | failed |

## erudition/pending.py

| lines | final state | test | bite |
|---|---|---|---|
| 160-161 | pinned | `test_server_scope.py::test_list_pending_hides_personal_lines` (extended: no `couldn't be read`) | failed |
| 173 | pinned | `test_pending.py::test_list_newest_first_across_dailies` (extended: one header per date) | failed |
| 185-186 | pinned | new `test_pending.py::test_resolve_keeps_the_draft_for_edits_it_cannot_use_and_reports_an_id_named_twice` | failed (AttributeError) |
| 188 | pinned | same new test (edit `"[[Beta]] moved\n project"`) | failed |
| 195-196 | pinned (gap-high) | same new test (edit `"→ "` approves the draft unchanged) | failed |
| 198-199 | pinned | same new test (already tagged draft edited by `tuncarp`: one tag) | failed |
| 207-208 | pinned | same new test (the unparseable draft approved) | failed (AttributeError) |
| 258-260 | pinned | same new test (`approve=["a1", "a1"]` → `unknown == ["a1"]`) | failed (IndexError) |
| 274 | pinned | same new test (`report.paths == [DAILY]`) | failed |
| 303 | pinned | `test_pending.py::test_cli_approve_all_list_days_and_usage` (`run("list", "two") == (2, _USAGE + "\n")`) | failed |
| 312-314 | pinned | `test_pending.py::test_cli` (extended: before the manifest, `pending list` exits 1 with `pending is off: `) | failed |
| 318 | pinned | `test_pending.py::test_cli` (extended: `pending list` output equals `format_list(...)` + newline) | failed |

Observed while pinning (current behaviour, pinned as is): when `resolve_pending` empties the pending section at the
end of a Daily, the file loses its trailing newline (`drop_empty_pending`). Not a regression from this branch; noted
for the reader of the new test's expected text.

## Counts

- Pinned: 22 rows (gap-high 3 of 3, gap-low 19 of 22), deleted 0, left 4 (logline 281, dead but mypy needs it;
  gap-low logline 312-313, 315-316 and manifest 150-151), bugs 0.
- Tests: 2 new functions (`test_releasing_retries_a_refused_delete_and_never_removes_the_next_holders_lock`,
  `test_resolve_keeps_the_draft_for_edits_it_cannot_use_and_reports_an_id_named_twice`), 1 new parametrize case,
  10 existing tests extended (one extra parameter: `vault` on `test_recent_log_personal_mode_sees_everything`; `_next_fd`
  helper added in `test_single_lock.py`).

## Gates

- `env -u CLAUDE_CONFIG_DIR uv run pytest -q`: `1895 passed, 8 skipped, 1 deselected in 510.57s`
- `uv run ruff check erudition tests`: `No issues found`
- `uv run mypy erudition`: `Success: no issues found in 35 source files`
- `oracle.py check`: `oracle: identical`
- `oracle.py strings`: `strings: 431 gone or fewer, 339 new or more`; no line comes from this branch, which changes no
  file under `erudition/` (`git diff 0404996 --stat -- erudition` is empty), so the list is the v11 tree's, unchanged.
- `measure.py --files` (code lines / tokens, unchanged from 0404996): logline 329 / 2637, pending 249 / 2395,
  manifest 146 / 1339.
