# Gaps pinned: group "access"

Branch `v11/gaps-access` from 84f7b7e. Line numbers are 440a32d's (identical to 84f7b7e for these modules).
Bite proof: `scratchpad/mutate.py` turns the row's lines into `pass` (the probe's substitution), clears the
module's `.pyc`, runs the named tests with `-x`, restores the file. Every "BITE" below is that run failing
(1 failed) on the mutation, with the same tests green on the unmutated code.

Rows marked equivalent-ish in the triage need nothing (coordinator ruling) and are not repeated here.

## erudition/access.py

| lines | final state |
|---|---|
| 166-167, 167 | deleted (pure `_judge` called twice on the same input) |
| 199 | left: the `except` body needs a statement; `return None` there is the shortest spelling |
| 213-214, 214 | deleted (`decide_log` callers pass `view.account`, never personal; `test_decide_log`'s personal assertion still passes through `decide`) |
| 237-238, 238 | left (gap-low): needs a POSIX-only folder named `a\b` and a new skip-on-Windows test function |
| 239 | deleted (every caller passes a Path) |
| 265 | pinned: test_access.py::test_same_name_notes_inside_one_zone_still_log (`.trash/Kioku2.md`), BITE |
| 286-287 | pinned: test_access.py::test_account_config_dir_per_host (unknown account → None), BITE |
| 289-290, 290 | pinned: test_access.py::test_invalid_access_raises_naming_the_entry (`[hosts.box] account_config_dir.acme = "~/.claude"`), BITE both |
| 311-312, 312 | deleted (empty text fails the scp regex) |
| 349, 371, 424, 1014 | left: removing the trailing `return None` fails the mypy gate (`[return] Missing return statement`, checked on 349) |
| 456 | pinned: invalid_access case `[accounts] skill = ["x"]`, BITE |
| 528-529 | pinned: invalid_access case `grants = 5`, BITE |
| 539-540 | pinned: invalid_access case two grants on one zone, BITE |
| 542-543 | pinned: invalid_access cases missing `allow` and `allow = []`, BITE |
| 557-558 | left (gap-low): today a non-table `[hosts] h = 1` in a lock is silently ignored and the lock loads; pinning that would encode a questionable behaviour as truth |
| 589-593, 590-593, 591-593 | pinned: invalid_access case personal on `~/elsewhere`, `me` on `~/.claude` ("its ID must be `personal`"), BITE all three |
| 598-599, 599 | pinned: test_access.py::test_valid_edge_cases_load (two accounts without config_dir load), BITE both |
| 620-621 | pinned: test_access.py::test_invalid_top_level_raises case `access = 2`, BITE |
| 632-633 | pinned: invalid_access case `config_dir = ""`, BITE |
| 638-639 | pinned: invalid_access case `skills = "abc"`, BITE |
| 644-645 | pinned: invalid_access case `deny = "Private"`, BITE |
| 652-653, 653 | pinned: invalid_access case `deny = [5]`, BITE both |
| 675-676 | pinned: test_access.py::test_folder_name_claim_beats_remote_claim (remote prefix ending `.git` claims the repo), BITE |
| 766-767, 767 | deleted (NUL on one side still gives False via `samefile` ValueError and differing keys; test_access_lock.py NUL test green) |
| 860 | deleted; `write_lock` now returns None (no caller in erudition/, scripts/ or tests reads the value) |
| 890-891 | pinned: test_access_lock.py::test_each_lock_problem_fails_closed_with_the_one_refusal_text case `unversioned`, BITE |
| 952 | pinned: test_access_account.py::test_transcript_inside_the_work_folder_is_tuncarp (work folder `~/.claude/work`), BITE |
| 1004 | already pinned (triage miss): test_access_account.py::test_no_approval_line_on_a_vault_without_access_or_a_lock fails on the mutation, BITE; no change |
| 1056-1057 | pinned: test_access.py::test_account_view_folders_and_projects (`covers_folder("../x") == "outside"`), BITE |
| 1058-1059, 1059 | pinned: same test (`covers_folder("01-Projects/Tuncarp/Sub") == "inside"`), BITE both |
| 1068-1069 | left, disagree with "dead": it skips a full `os.walk` of the vault for an account with no project notes; reachable and not redundant in cost |
| 1071-1072, 1072 | pinned: same test (`02-Areas/Tuncarp.md` drops `Tuncarp` from `projects()`), BITE both |

## erudition/access_cli.py

| lines | final state |
|---|---|
| 142-144, 143-144 | pinned: test_access_cli.py::test_zone_grant_and_revoke_edit_only_the_account_table (blank row above the next header kept), BITE both |
| 218 | left (gap-low): only crash safety differs; needs an in-process test counting `write_atomic` calls |
| 223-230, 224 | pinned: test_access_cli.py::test_zone_grant_with_an_unknown_action_changes_nothing (`deny_terms = 5`, `zone add` → "manifest restored", bytes unchanged), BITE both |
| 293-294, 294 | pinned: test_access_cli.py::test_approve_with_nothing_changed_says_so (`~ projects_root testbox <root>2 -> none`), BITE both |
| 297-298, 298 | pinned: same test (`~ host_config_dirs tuncarp none -> testbox=~/x`), BITE both |
| 299 | pinned: same test (`~ projects_root testbox <root> -> <root>2`), BITE |
| 306-309, 308-309 | pinned: same test (projects_root-only change is approved and the lock matches the live table), BITE both |
| 391-392, 392 | left (gap-low): needs a claude_md fixture for an account with no folder on this host |
| 433-434 | pinned: test_prescan.py::test_the_shared_notes_repo_names_and_account_ids_are_not_personal_terms (`Build 12345678 done.` is no hit), BITE |
| 441-442 | pinned: same test (1 MB note holding an email is not scanned), BITE |
| 446-447 | pinned: same test (NUL-led note holding an email is not scanned), BITE |
| 489-491 | pinned: test_prescan.py::test_a_missing_repo_is_reported_not_skipped (repo folder without `.git`), BITE |
| 561-562 | deleted: the offer's `source_zone` comes from `suggest.classify` on `_checked_table(text)` of the same `text` (re-checked after each accepted offer, line 597), and `load_access` accepts only a zone that is a table, so `tomllib` gives a dict; the lookup is now a plain index |
| 563 | left (gap-low): interactive path, needs a fake terminal and an inline zone |
| 574-575, 575 | pinned: test_suggest.py::test_access_suggest_without_a_terminal_lists_and_exits_0 (`[[Nowhere]]` → "Links not offered:"), BITE both |
| 586, 596 | left (gap-low): interactive-only output/counting; each needs a new tty-patched test |
| 605 | pinned: test_access_cli.py::test_changing_commands_refuse_a_work_account[suggest], BITE |
| 612-613 | pinned: test_suggest.py::test_access_suggest_without_a_terminal_lists_and_exits_0 ("No suggestions for shared/alpha."), BITE |
| 622 | pinned: test_changing_commands_refuse_a_work_account[zone add], BITE |
| 624-625 | pinned: test_access_cli.py::test_zone_grant_with_an_unknown_action_changes_nothing (`zone add shared/kioku` → "already exists", bytes unchanged), BITE |
| 678-679, 679 | pinned: test_zone_grant_and_revoke_edit_only_the_account_table (output starts "Granted read"), BITE both |
| 688 | left (gap-low): hand-written account without `grants`; needs its own manifest and subprocess run |
| 827-828 | left (gap-low): needs a vault without a note interface (new fixture) |
| 845-846 | pinned: test_access_cli.py::test_export_into_the_vault_refuses (unknown zone lists known ones), BITE |
| 848 | left (gap-low): a quoted `~` argument; the mutated run writes a literal `~` folder into the test's cwd (the repo) |
| 861 | left (gap-low): needs a zone whose notes folder is empty |
| 883 | pinned: test_export_takes_the_zone_its_log_and_notes_the_account_touched ("Exported professional/tuncarp to …"), BITE |
| 896-900 | left (gap-low): needs a committed lock and a later re-approval in a git vault |
| 912-913 | left, disagree with "dead": `notes` is computed before `vault_lock` and the file re-read inside it; a note rewritten in between without frontmatter would let `_drop_name` rewrite a `touched_by:` row in the body. Reachable under a concurrent writer |
| 919-920 | pinned: test_purge_apply_removes_the_tags_and_keeps_every_note (block-list `touched_by` becomes `[personal]`), BITE |
| 932 | pinned: test_changing_commands_refuse_a_work_account[purge --apply --yes], BITE |
| 933-934 | pinned: test_purge_reports_and_changes_nothing (`purge personal` → exit 1, "nothing to purge"), BITE |
| 974 | pinned: test_purge_apply_removes_the_tags_and_keeps_every_note ("Purge report for tuncarp:"), BITE |
| 991 | pinned: same test ("Purged tuncarp: removed 3 Log line(s)"), BITE |

## Bugs

None found. Every gap row's current behaviour matched its README/docstring intent when run.

## Tests

New test functions (2): test_access.py::test_account_view_folders_and_projects (pins 1056-1059, 1071-1072);
test_access_cli.py::test_changing_commands_refuse_a_work_account (3 cases; pins 605, 622, 932).

Extended (assertions or parametrize cases): test_access.py: test_account_config_dir_per_host,
test_invalid_access_raises_naming_the_entry (+12 cases), test_invalid_top_level_raises (+1),
test_valid_edge_cases_load, test_folder_name_claim_beats_remote_claim, test_same_name_notes_inside_one_zone_still_log;
test_access_lock.py: test_each_lock_problem_fails_closed_with_the_one_refusal_text (+1 case);
test_access_account.py: test_transcript_inside_the_work_folder_is_tuncarp; test_access_cli.py:
test_approve_with_nothing_changed_says_so, test_export_takes_the_zone_its_log_and_notes_the_account_touched,
test_export_into_the_vault_refuses, test_purge_reports_and_changes_nothing,
test_purge_apply_removes_the_tags_and_keeps_every_note, test_zone_grant_and_revoke_edit_only_the_account_table,
test_zone_grant_with_an_unknown_action_changes_nothing; test_prescan.py:
test_the_shared_notes_repo_names_and_account_ids_are_not_personal_terms, test_a_missing_repo_is_reported_not_skipped;
test_suggest.py: test_access_suggest_without_a_terminal_lists_and_exits_0.

## Gates

- `env -u CLAUDE_CONFIG_DIR uv run pytest -q`: 1909 passed, 8 skipped, 1 deselected (609.80s mid-way; 570.09s final run after the 561-562 deletion)
- `uv run ruff check erudition tests`: No issues found
- `uv run mypy erudition`: Success: no issues found in 35 source files
- `oracle.py check`: oracle: identical
- `oracle.py strings`: against the v11 recording; the lines my change moves are `'\x00'` (two literals gone from
  `same_folder`, still used in `inside`) and `'personal account'` (one gone from `decide_log`, still used in `decide`).
  Both strings remain in the code, as does `'Unknown zone '` (one use gone with 561-562, two left); every other
  line predates this branch.
- `measure.py --files`: access.py 838 → 827 code lines (7610 → 7555 tokens); access_cli.py 901 → 899
  (8498 → 8475 tokens).
