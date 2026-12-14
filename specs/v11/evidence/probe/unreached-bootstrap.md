# Unreached statements: bootstrap group

Branch `v11/unreached-bootstrap` from c779cc5. Modules: `erudition/bootstrap.py`, `cli.py`, `launch.py`, `installed.py`,
`manifest.py`, `interface.py`. Inputs: `specs/v11/evidence/probe/unreached/<module>.tsv` (lines at 4936cc1).

Since 4936cc1, `bootstrap.py` lost one line at 423 (`super().__init__(reason)`) and `installed.py` one at 84 (a
`continue`), so base lines after those points are one lower. The tables give the 4936cc1 lines first and the base
line in brackets where it differs.

The first step was to re-measure each module's own test files with coverage at the base (`coverage run --source=erudition
-m pytest <files>`). Rows marked **reached** are run at c779cc5 by a test that a gap branch added or extended
after 4936cc1, so nothing more was needed for them. There is no "reached" verdict in the brief; it is a deviation.

Bite proofs used `scratchpad/bite.py`. For each row it replaced the statement with `pass` (or, for a `fail` call,
with a no-op call; for a `raise`, with a plain value), ran the pinning tests, checked that they failed, and restored
the file. All 41 mutations bite. The first attempt at 432/440/442 produced a syntax error; those three were rerun with
valid mutations (`return {}` / `fragment = {}`) and still bite.

## bootstrap.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 144-145 | reached | dry run of a known host that lacks a fragment key | `test_bootstrap.py::test_a_known_host_is_asked_for_a_missing_key_and_it_goes_in_its_section` ("• host: would ask for …") |
| 161 | reached | manifest without a trailing newline, then a new host is appended | `test_unknown_host_is_asked_for_and_appended` |
| 167-169 | gap-high | refusal; nothing is written when `[hosts.<key>]` is a dotted key | **new** `test_a_host_table_without_its_header_fails_and_writes_nothing`; bites |
| 201 | gap-high | `_insert_into_section` returns None when the header is missing (same input) | same test; bites |
| 232 | gap-high | a user config without `vault_path` keeps its other keys, with the line prepended | **new** `test_a_user_config_without_vault_path_keeps_its_other_keys`; bites |
| 292-293 | external | `claude mcp remove` fails; the fail line is shown and add is not attempted | **new** `test_a_failing_claude_mcp_command_fails_the_step[remove]` (the fake claude exits 1 under `FAKE_CLAUDE_FAIL`, no monkeypatch); bites |
| 298 | external | `claude mcp add` fails | same test `[add]`; bites |
| 339-340 | reached | skills_dir missing | `test_a_missing_import_target_fails_the_step` |
| 370-373 [369-373] | external | link can't be made (OSError). Triggered for real: `skills` is a file, so mkdir raises. Personal run returns after the first failure; a scope run goes on | **new** `test_a_skill_link_that_cant_be_made_stops_the_skills_step` (personal: one ❌, `return`) + `test_bootstrap_scope.py::test_scope_steps_that_cant_finish_say_why[skills is a file]` (two ❌, `continue`, "↷ skills: 0 already linked"); bites |
| 433 [432] | gap-high | settings.json isn't JSON: fail, file untouched | **new** `test_unreadable_settings_or_fragment_fail_and_write_nothing[settings]`; bites |
| 441 [440] | gap-high | fragment missing | same `[missing fragment]`; bites |
| 443 [442] | gap-high | fragment isn't JSON | same `[bad fragment]`; bites |
| 480 [479] | gap-low | `fragment_keys` returns an empty set when the fragment is missing or bad (the host step runs first) | same test (2 cases); bites |
| 497 [496] | gap-low | `_fill` passes through non-string scalars (numbers, booleans) | **new** `test_a_hook_already_there_in_another_shape_is_not_added_again` (`cleanupPeriodDays=30`, `includeCoAuthoredBy=False`); bites |
| 534 [533] | gap-high | a hook whose command is already there in another shape (extra `timeout`) is not added a second time, so it doesn't run twice | same test; bites |
| 557-558 [556-557] | windows | `mklink /J` returns non-zero. 556 runs on Windows CI with every link, but 557 is reached by no Windows test | **new** `test_a_failed_junction_raises_mklinks_first_line` (runs everywhere: `bootstrap.os` → `name="nt"`, `capture` faked); bites |
| 578 [577] | gap-high | a value with `'` is written double-quoted (host answers, vault path) | `test_a_user_config_without_vault_path_keeps_its_other_keys` (tomllib round-trip of `it's` and `C:\Users\o'brien "x"`); bites |
| 636 [635] | gap-high | `Scope.writable` is False for a link in a notes folder that leaves the vault (`relative_to` raises). The existing test only linked inside the vault | extended `test_scope.py::test_a_link_inside_notes_pointing_outside_is_neither` (`is False`; `pass` gives None); bites |
| 745-746 [744-745] | reached | non-list hook event kept | `test_unscoped_erudition_hooks_are_dropped_and_doctor_flags_them` ("Notification": "x") |
| 752 [751] | reached | a group left with no hooks is dropped | same test (PreToolUse/Read group) |
| 783-784 [782-783] | gap-high | lock account without `config_dir` (optional in `access.py:512`): refusal | **new** `test_scope_steps_that_cant_finish_say_why[no config_dir]`; bites |
| 796 [795] | gap-high | scope lists skills but the manifest has no `skills_dir` | same `[no skills_dir]`; bites |
| 821 [820] | gap-low | broken `[notes] interface`: CLAUDE.md render falls back to `01-Projects` | same `[broken interface]` (exit 0, "Projects: Amblee, Tuncarp"); bites |
| 913-914 [912-913] | gap-high | scope settings.json isn't JSON | same `[bad settings]`; bites |
| 934-935 [933-934] | external | the lock goes bad between `approved_scope` and the deny step, which only happens with a concurrent writer such as a pull mid-run. Not dead: `load_lock` is read twice, and mypy needs the narrowing | same `[lock gone mid-run]` (monkeypatched `approved_scope`, lock removed); bites |
| 943 [942] | gap-low | dry run when the deny rules already match | extended `test_second_scope_run_changes_nothing` (a third run with `--dry-run`); bites |
| 948-949 [947-948] | gap-high | corrupt deny record raises `DenyRulesError`: ❌ deny | same param test `[bad deny record]`; bites |
| 965 [964] | windows | reached on Windows CI: `test_bootstrap_scope.py::test_next_steps_printed` runs `run_scope` to the end with no skip | none needed |
| 987-988 [986-987] | gap-high | no vault anywhere and no `--yes`: asks "Vault path: " | **new** `test_no_vault_found_asks_for_one`; bites |
| 1004 [1003] | gap-high | answer is not a folder: "… is not a folder" | same test; bites |

## cli.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 39 [38-39] | gap-low | `CLAUDE_CONFIG_DIR` set, no `--vault`, nothing configured: the refusal is decided from the cwd's lock (deleting it gives a NameError) | extended `test_access_account.py::test_lock_recorded_custom_personal_folder_is_personal` (unset `ERUDITION_VAULT_PATH`, chdir to vault, same refusal); bites |
| 42 | reached | personal account returns None | same test and `test_no_lock_only_unset_or_dot_claude_is_personal` |

## launch.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 64 | windows (+external) | Windows job forbids breakaway, so it retries without the flag. No Windows test makes the job refuse | **new** `test_review_fixes.py::test_launch_starts_inside_the_job_when_it_forbids_breakaway` (runs everywhere: `sys.platform` and the flag constants patched, a fake Popen refuses breakaway; asserts the flags of both calls); bites |

## installed.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 81 | reached | dot-folder skipped | `test_vault_public_and_broken_skills` (`.hidden`) |
| 86 [85] | reached | non-folder skipped | same (`notes.txt`) |
| 99 [98] | gap-low | skill folder without SKILL.md: "–" | extended `test_block_scalar_and_long_descriptions` (`bare`); bites |
| 101, 104 | reached | no frontmatter / frontmatter closes before a description | same test (`nofm`, `late`) |
| 118 [117] | gap-low | frontmatter never closed, no description | same test (`open`); bites |
| 132 [131] | reached | non-dict MCP spec skipped | `test_every_section_from_a_fixture_home` (`junk`) |
| 139 [138] | gap-low | MCP server with neither command nor url: "–" | extended `test_mcp_env_and_headers_never_appear` (`bare`); bites |
| 151 [150] | gap-high | `urlsplit` raises (`https://[…`): the URL is dropped, so no token leaks (row "`http `") | same test (`bad-url`, whose URL carries SECRET; `SECRET not in text` holds); bites |
| 211 [210] | external | Popen raises (an executable file that isn't a program: ENOEXEC on POSIX, bad `.exe` on Windows). Triggered for real, no monkeypatch | extended `test_cli_versions` (`badcli`: "failed ("); bites |

## manifest.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 151 | gap-low | `automation = 3` raises "automation must be a table" | extended `test_manifest.py::test_malformed_manifest_error_names_the_file`; bites |

## interface.py

| lines | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 281 | reached | `{folder}` with no parent folder | `test_interface.py::test_folder_names_with_glob_characters_match_literally` (`top.md`) |

## Counts

59 rows (44 bootstrap, 2 cli, 1 launch, 10 installed, 1 manifest, 1 interface).

| verdict | rows |
|---|---|
| reached (at base; not a brief verdict) | 15 (bootstrap 144, 145, 161, 339, 340, 745, 746, 752; cli 42; installed 81, 86, 101, 104, 132; interface 281) |
| windows | 4: bootstrap 557-558 (2 rows) and launch 64 pinned by tests that run everywhere; bootstrap 965 reached by Windows CI |
| external | 10, all pinned: bootstrap 292, 293, 298, 370, 371-372, 372, 373, 934, 935; installed 211 |
| gap-high | 21, all pinned |
| gap-low | 9, all pinned |
| dead | 0 |

Of the external rows, the mcp failures, the link failure and the Popen failure are triggered for real (a failing fake
`claude`, a file in place of a folder, a non-program executable). Only the lock-mid-run row uses a monkeypatch.

## Tests

New test functions (9): `test_bootstrap.py`: `test_a_host_table_without_its_header_fails_and_writes_nothing`,
`test_a_user_config_without_vault_path_keeps_its_other_keys`, `test_a_failing_claude_mcp_command_fails_the_step` (2
cases), `test_a_skill_link_that_cant_be_made_stops_the_skills_step`,
`test_unreadable_settings_or_fragment_fail_and_write_nothing` (3 cases),
`test_a_hook_already_there_in_another_shape_is_not_added_again`, `test_a_failed_junction_raises_mklinks_first_line`,
`test_no_vault_found_asks_for_one`; `test_bootstrap_scope.py`: `test_scope_steps_that_cant_finish_say_why` (7 cases);
`test_review_fixes.py`: `test_launch_starts_inside_the_job_when_it_forbids_breakaway`. That is 10 functions in total.

Extended (assertions or inputs added; no existing assertion was changed):
- `test_second_scope_run_changes_nothing`
- `test_a_link_inside_notes_pointing_outside_is_neither`
- `test_lock_recorded_custom_personal_folder_is_personal`
- `test_malformed_manifest_error_names_the_file`
- `test_block_scalar_and_long_descriptions`
- `test_mcp_env_and_headers_never_appear`
- `test_cli_versions`

`test_bootstrap.py`'s `FAKE_CLAUDE` also gained two lines: it exits 1 with "boom" when `FAKE_CLAUDE_FAIL` names the
subcommand.

## Bug found (reported, not fixed)

`bootstrap._toml_string` writes a value that contains a newline as `"…\n…"` with a raw newline, which is invalid TOML
(tomllib: "Illegal character '\n'"). This is pre-existing: the same code is at 5a35ca2. It is reachable only through a
vault folder whose name holds a newline (`step_user_config`). Host answers come from one stripped `input()` line and
can't contain one. It was not fixed because the input is practically unreachable, and the fix (escape `\n`) would
change written bytes outside this probe's scope.

## Gates

- `env -u CLAUDE_CONFIG_DIR uv run pytest -q`: `1978 passed, 8 skipped, 1 deselected in 398.91s`
- `uv run ruff check erudition tests scripts specs/v11`: `No issues found`
- `uv run mypy erudition`: `Success: no issues found in 35 source files`
- `oracle.py check`: `oracle: identical`
- `oracle.py strings`: its lines (`⚠️ Daily scan could not run (`, the two `git sync skipped` lines, `❌ upgrade:
  couldn't start the background install (`) are other modules' changes from earlier tickets. This branch changes no
  `erudition/` file (`git diff c779cc5 -- erudition/` is empty).
- `measure.py --files`: the group's modules are unchanged (bootstrap 819, interface 189, installed 164, manifest 146,
  cli 62, launch 40 code lines).
