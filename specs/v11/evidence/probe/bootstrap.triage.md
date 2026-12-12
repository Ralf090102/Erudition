# Deletion-probe triage: bootstrap group (erudition/bootstrap.py, erudition/cli.py)

Line numbers are the files at 440a32d. "Output only" rows remove a status line or summary line that
bootstrap's own docstring promises ("Each step prints one line"); no test asserts the full step list of a
run, only `startswith("↷")` on whatever lines appear (test_bootstrap.py::test_second_run_changes_nothing).
Two golden tests would pin most of them at once (sketch G1, G2 below); rows that need only those say "G1"/"G2".

- **G1** `tests/test_bootstrap.py::test_every_step_prints_one_line`: fresh run, then a second run, then a
  `--dry-run` on a home with nothing set up; assert the step names of `_status_lines(out)` equal
  `["vault","prerequisites","host","user config","mcp","CLAUDE.md","skills","settings"]` each time, the
  first run's markers are ✅ for user config/mcp/CLAUDE.md/skills/settings, the first run prints
  `Changed: user config, mcp, CLAUDE.md, skills, settings.`, the second prints `Nothing to change`, and a
  blank line precedes the summary.
- **G2** `tests/test_bootstrap_scope.py::test_every_scope_step_prints_one_line`: same for `--scope tuncarp`
  (steps `vault, scope, prerequisites, CLAUDE.md, skills, settings, deny, mcp`), fresh, second and
  `--dry-run` runs, plus the next-steps block (blank line, header, lines 1-3 incl. `erudition doctor --scope tuncarp`).

## erudition/bootstrap.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 48 | gap-low | `run.changed` stays empty, so a run that changed things prints "Nothing to change: this machine is already set up." (1078-1081). test_second_scope_run_changes_nothing checks "Nothing to change" only on the second run. | G1 (first run prints `Changed: user config, mcp, CLAUDE.md, skills, settings.`) |
| 101 | dead | `except OSError: return None` → `pass`: the function then falls off the end and returns None anyway. | Body must stay non-empty; no line saved, but `return None` can go (e.g. `except OSError: pass` + implicit None, or contextlib.suppress). |
| 107 | gap-low | Output only: no `↷ prerequisites: none listed` when `[checks.commands]` is empty. | G1 variant with no `[checks.commands]` |
| 112 | gap-low | Output only: no `↷ prerequisites: all found: git`. | G1 |
| 128-130 | gap-high | Manifest with no `[hosts]` and a fragment with no host placeholders: without the guard, `--yes` hits 140 and fails the run (exit 1, "❌ host: <key> is not in …"); without `--yes` it appends an empty `[hosts.<key>]` table to the vault's machines.toml (171) and prints ✅. Wrong failure + unrequested write to a tracked vault file. | `test_bootstrap.py::test_a_manifest_without_hosts_skips_the_host_step`: manifest without `[hosts.*]`, fragment using only `{vault_path}`/`{home}`; run with `--yes` → exit 0, `"↷ host:" in out`, machines.toml bytes unchanged; and again without `--yes` → no prompt, bytes unchanged. |
| 129 | gap-low | Output only (the `↷ host: … lists no hosts` line). | Same test, assert the exact `↷ host:` line |
| 130 | gap-high | `return manifest` → `pass`: falls through to 131 and then the same wrong `--yes` failure / empty-table write as 128-130 (after printing ↷). | Same test as 128-130 |
| 143-145 | gap-high | `--dry-run` on a host missing a fragment key (no `--yes`): asks the questions and writes the answers into machines.toml (171), breaking "Dry run: nothing was changed." test_dry_run_changes_nothing uses a host that lacks nothing. | `test_bootstrap.py::test_dry_run_with_a_missing_host_key_asks_nothing_and_writes_nothing`: setup with `{eru_files}` in the fragment, `--dry-run`, ask=no_prompt → exit 0, `"• host: would ask for eru_files" in out`, machines.toml unchanged. |
| 153 | gap-low | `return manifest` → `pass` after "no value for …": the loop goes on asking the remaining fields, writes the ones answered (171) and prints `✅ host: added …` after the ❌. test_a_required_key_left_blank_twice… has one field, so the write is a no-op and it passes. | Extend that test: fragment needs two host keys, first left blank twice → `len(asked) == 2`, `"✅ host" not in out`, manifest unchanged. |
| 160-161 | gap-low | Manifest not ending in "\n": the new table follows the last line with no blank line between (`…\n[hosts.k]`). Still valid TOML; cosmetic difference in a file written into the vault. | `test_bootstrap.py::test_unknown_host_appended_after_a_file_without_final_newline`: manifest without trailing newline → text contains `"\n\n[hosts.newbox]"` and loads. |
| 166-169 | gap-low | Host section written as dotted keys (`hosts.thisbox.projects_root = …`) and a fragment key missing: `new = None`, `path.write_text(None)` raises TypeError (pathlib checks the type before opening, so no truncation): traceback instead of "❌ host: can't find the [hosts.thisbox] header", later steps don't run. | `test_bootstrap.py::test_a_dotted_host_section_fails_the_host_step_by_name`: dotted host keys + `{eru_files}` in fragment, answer given → exit 1, `"❌ host: can't find the [hosts.thisbox] header" in out`, manifest unchanged, `"• "`/settings step still ran. |
| 190 | dead | Last statement of `_ask_field`; falling off the end returns None. | Delete line 190. |
| 200-201 | gap-low | Same dotted-key input: `start` None → `range(None + 1, …)` TypeError crash instead of the ❌ line. | Same test as 166-169 |
| 204 | timeout (caught) | `end -= 1` → `pass` loops forever whenever a trailing blank/comment row precedes the next table; the suite hangs, so it is caught. | none |
| 234 | gap-low | Output only (`↷ user config`). | G1 |
| 291-293 | gap-low | `claude mcp remove` failing: the step goes on to `mcp add`, which with real claude then fails "already exists" with a different message (or, if it succeeds, two add paths diverge); the "remove {name} by hand" fix is lost. | `test_bootstrap.py::test_a_failed_mcp_remove_stops_the_mcp_step`: fake claude exits 1 on `remove` → `"❌ mcp: claude mcp remove failed" in out`, no `add` in `_claude_calls`. |
| 313 | gap-low | Output only (`↷ CLAUDE.md`). | G1 |
| 318 | gap-low | Output only, and CLAUDE.md missing from `Changed:`. | G1 |
| 338-340 | gap-low | Missing `skills_dir` folder: `source.iterdir()` raises FileNotFoundError, the run dies with a traceback, settings step and summary never run (docstring: "the run goes on and exits 1"). | `test_bootstrap.py::test_a_missing_skills_dir_fails_the_step_and_the_run_goes_on`: remove System/Claude/skills → exit 1, `"❌ skills: System/Claude/skills is not in the vault" in out`, `"✅ settings" in out`. |
| 355 | gap-low | Output only: `↷ skills: 0 already linked` instead of `2 already linked`. | G1 (assert the ↷ skills detail on the second run) |
| 365 | gap-low | Without the mkdir, `shutil.move` of a folder falls back to copytree+rmtree (copytree makes the parents; verified), but a regular file at `skills/<name>` fails: FileNotFoundError → "❌ skills: can't link". Also loses the atomic rename. | `test_bootstrap.py::test_a_file_in_the_way_of_a_skill_link_is_moved_aside`: write a file at home/.claude/skills/tdd → exit 0, link made, file in `.bak/`. |
| 367 | gap-low | Moved skill folders aren't listed as `Backup: …` (1082-1083), so the user isn't told where the old folder went. | Extend test_a_real_skill_folder_is_moved_aside_before_linking: `f"Backup: {moved[0]}" in out`. |
| 374 | gap-low | Output only: real links made but the step prints `↷ skills: 0 already linked` and skills is left out of `Changed:`. | G1 |
| 375 | gap-low | Same as 367 (no Backup lines for moved folders). | Same as 367 |
| 383 | gap-low | Stale scope links are still removed (382) but the step says ↷ instead of `✅ skills: removed eru-daily`; a dry run doesn't say it would remove. | Extend test_stale_vault_skill_link_removed_others_kept: `"✅ skills: removed eru-daily" in out`. |
| 389 | gap-low | Output only. | G1 |
| 410 | gap-low | Output only. | G1 |
| 423 | dead | `super().__init__(reason)` only feeds `str(exc)`/`exc.args`; every raise site is caught by `except SettingsError` that reads `.reason`/`.fix` (bootstrap 405, 912; doctor 342, 431), nothing pickles or prints it. | Delete line 423. |
| 463 | gap-high | Windows only: `windows` stays None (falsy), so `D:\GitHub\Eru` becomes `/D:/GitHub/Eru` instead of `//d/GitHub/Eru`: every generated `Read(...)`/`Edit(...)` deny rule for a work account misses the vault. Not pinned on Windows CI either: every call without `windows=` is compared with `vault_rule` itself. | `test_bootstrap.py::test_vault_rule_defaults_to_this_os`: `monkeypatch.setattr(bootstrap.os, "name", "nt")`; `assert bootstrap.vault_rule("D:\\GitHub\\Eru") == "//d/GitHub/Eru"`. |
| 531-534 | gap-low | A settings.json hook with the fragment's command but an extra key (e.g. `"timeout": 30`) isn't equal, so the fragment's copy is appended: the hook runs twice. | `test_bootstrap.py::test_a_hook_with_the_same_command_is_not_added_twice`: existing Stop hook `{"type":"command","command":"erudition hook stop","timeout":30}` → after run, exactly one hook with that command. |
| 572 | gap-low | Messages read "claude mcp add failed: None" / "mklink …: None" instead of claude's first stderr line. | `test_bootstrap.py::test_a_failed_mcp_add_names_claudes_error`: fake claude prints "boom" to stderr, exits 1 on add → `"❌ mcp: claude mcp add failed: boom" in out`. |
| 610 | dead | Last statement of `shell_scope`; implicit None. | Delete line 610. |
| 646-647 | equivalent-ish (performance) | With `found == []` the filter on 649 returns `[]` too; the guard only skips walking the vault's notes (648). | Can be deleted if the walk's cost is acceptable. |
| 647 | equivalent-ish (performance) | Same as 646-647. | Same |
| 689-690 | gap-high | Scope PreToolUse groups lose their matchers: ticket-gate then runs on every tool with a `file_path` (Read, Grep…) and blocks reads in a project whose latest plan isn't open (gate.check 92-130), git-guard runs on every tool. Wrong refusals in the work account. test_scope_settings_hooks_deny_and_fragment checks only commands and event names. | `test_bootstrap_scope.py::test_scope_pretooluse_hooks_keep_their_matchers`: `{g["matcher"]: [h["command"] for h in g["hooks"]] for g in settings["hooks"]["PreToolUse"]} == {"Bash": ["erudition hook git-guard --scope tuncarp"], "Edit\|Write\|NotebookEdit": ["erudition hook ticket-gate --scope tuncarp"]}` and no matcher on SessionStart/Stop/SessionEnd. |
| 690 | gap-high | Same as 689-690. | Same |
| 744-746 | gap-low | A non-list event value in the account's settings.json is iterated: a string becomes a list of characters, a dict a list of its keys, None crashes. Corrupts a (malformed) user value. | `test_bootstrap_scope.py::test_a_non_list_hook_event_is_kept_as_is`: settings `{"hooks": {"Notification": "x"}}` → after run `hooks["Notification"] == "x"`. |
| 751-752 | gap-low | A group whose only hooks were unscoped erudition hooks is kept as `{"hooks": []}` instead of dropped: stray empty group in the account's settings.json. | `test_bootstrap_scope.py::test_a_group_of_only_unscoped_hooks_is_dropped`: SessionStart group holding only `erudition hook session-start` → no group with empty `hooks` remains. |
| 767 | equivalent-ish (Windows CI) | Windows only: vault `C:/…` compares as `c:/…` while old rules in `//c/…` form compare as `c/…`, so old hand rules survive. Pinned on Windows CI by test_bootstrap_scope.py::test_old_hand_rules_and_vault_dirs_removed_unrelated_keys_kept (its `Read({rule}/02-Areas/**)` uses the `//c/` form and the test asserts the exact deny list); the macOS probe can't see it. | none |
| 782-784 | gap-low | Reachable: `config_dir` is optional on an account (manifest 511/519). Without the guard: AttributeError on `None.mkdir` (790) or TypeError in a dry run, a traceback instead of "❌ scope: account X has no config_dir". | `test_bootstrap_scope.py::test_an_account_without_config_dir_fails_naming_the_fix`: lock account without config_dir → exit 1, `"add config_dir to [accounts.tuncarp]" in out`, no traceback. |
| 786 | gap-low | Output only (`↷ scope: tuncarp → <folder>`). | G2 |
| 788 | gap-low | Scope runs skip the prerequisite check: a missing tool no longer fails the run (exit 0 instead of 1). | `test_bootstrap_scope.py::test_a_missing_prerequisite_fails_a_scope_run`: `[checks.commands] no-such-tool-xyz = "…"` → exit 1, `"❌ prerequisites: no-such-tool-xyz not found" in out`. |
| 789-790 | gap-low | Nearly dead: the settings step always writes on a first run (generated hooks never equal `{}`), and `r.write` creates the folder. Differs only when the settings step fails (bad settings.scope.json) and the scope sets no claude_md and no skills: the folder isn't created and `claude mcp add` runs against a missing CLAUDE_CONFIG_DIR. | `test_bootstrap_scope.py::test_the_config_folder_exists_even_when_settings_fail`: invalid settings.scope.json, account without claude_md/skills → `setup["config"].is_dir()`. Or delete if that case is accepted. |
| 790 | gap-low | Same as 789-790. | Same |
| 795-798 | gap-low | Manifest without `[bootstrap] skills_dir` and an account granted skills: silently links nothing and exits 0 instead of "❌ skills: the manifest has no [bootstrap] skills_dir". | `test_bootstrap_scope.py::test_skills_without_a_skills_dir_fail`: drop skills_dir → exit 1 and that line. |
| 798 | gap-low | Output only (`↷ skills: none listed`). | G2 with `skills = []` |
| 877-878 | gap-low | Reached from the session-start hook (`hooks._refresh_claude_md`; access_cli 391 pre-checks the path): an account whose config folder isn't on this host → `_read(None)` AttributeError, which the hook reports to stderr and the refusal log as "CLAUDE.md not refreshed". | `test_claude_md_refresh.py::test_refresh_without_a_local_config_folder_is_a_no_op`: lock whose account config_dir doesn't exist → `refresh_scope_claude_md(...) is False`, no exception. |
| 878 | gap-low | Same as 877-878. | Same |
| 889 | gap-low | Output only. | G2 variant without claude_md |
| 894 | gap-low | Template deleted after a first run (CLAUDE.md exists): falls through, backs the file up, then `path.write_text(None)` raises TypeError: traceback after the ❌. On a fresh folder it prints a contradictory `↷ CLAUDE.md: already rendered` after the ❌ (which is why test_a_missing_scope_template… passes). | Extend test_a_missing_scope_template_fails_bootstrap_and_doctor_with_the_fix: run once first, then delete the template → exit 1, the ❌ line, no `↷ CLAUDE.md`, CLAUDE.md unchanged, no new .bak. |
| 897 | gap-low | Output only. | G2 |
| 899 | gap-low | Output only: a dry run says nothing about CLAUDE.md. | G2 (dry run) |
| 902 | gap-low | Output only + CLAUDE.md missing from `Changed:`. | G2 |
| 917 | gap-low | Output only. | G2 |
| 919 | gap-low | Output only (dry run). | G2 |
| 922 | gap-low | Output only + settings missing from `Changed:`. | G2 |
| 933-935 | gap-low | Reachable only if access.lock changes between run_scope's `approved_scope` (777) and this reload (a concurrent pull or approve); then `deny_rules` gets a LockProblem and crashes. Deletable if `step_scope_deny` takes the lock run_scope already loaded. | Refactor (pass the lock in) rather than test; or a test that swaps the lock via monkeypatched `access.load_lock` second call → "❌ deny: …". |
| 937-944 | gap-high | `--dry-run --scope` calls `denyrules.regenerate_account`, which writes the account's settings.json and the deny record under `.erudition/` (denyrules 198, 202): a dry run changes files. test_scope_dry_run_says_what_it_would_link checks only the skills folder. | `test_bootstrap_scope.py::test_scope_dry_run_changes_nothing`: run once, strip deny rules from settings.json, snapshot home + vault, `--dry-run` → snapshot equal, `"• deny: would add" in out`. |
| 940-943 | gap-low | Output only: dry run prints no deny line. | G2 (dry run) |
| 941 | gap-low | Output only. | G2 |
| 944 | gap-high | `return` → `pass`: the dry run falls through to `regenerate_account` and writes, as 937-944. | Same as 937-944 |
| 950-954 | gap-low | Output only + deny missing from `Changed:`. | G2 |
| 952 | gap-low | Output only. | G2 |
| 954 | gap-low | Output only. | G2 |
| 962 | gap-low | Cosmetic: no blank line before "Next steps". | G2 |
| 963 | gap-low | Output only: header line. | G2 |
| 968-969 | gap-low | Output only: the T3 Code step (test_next_steps_printed checks only line 965/967's content). | G2 |
| 970 | gap-low | Output only: `3. Check it: erudition doctor --scope <name>`. | G2 |
| 1003-1004 | gap-low | A path that isn't a folder (a file, or missing) is still refused, but with "has neither … nor .obsidian/: not a vault" instead of "is not a folder". Message only, on a ❌ line the user reads. | `test_review_fixes.py::test_not_a_vault`: `not_a_vault(tmp_path / "missing") == f"{tmp_path / 'missing'} is not a folder"`. |
| 1025 | dead | Last statement of `vault_manifest`, in the except branch; implicit None. | Delete line 1025. |
| 1033 | gap-low | Output only: a step the manifest doesn't enable prints nothing. | G1 variant with `mcp = false` |
| 1075 | gap-low | Cosmetic: no blank line before the summary. | G1 |
| 1077 | equivalent-ish (subprocess) | Pinned by test_bootstrap.py::test_the_erudition_command_runs_bootstrap (subprocess, asserts "Dry run: nothing was changed."), which coverage can't see. | none (G1 would also pin it in-process) |
| 1079 | gap-low | Output only: no `Changed: …` line after a run that changed things. | G1 |

Tally, bootstrap.py (74 rows): dead 5 (101, 190, 423, 610, 1025) / gap-high 8 / gap-low 56 /
equivalent-ish 4 (646-647, 647 performance; 767 Windows CI; 1077 subprocess) / timeout (caught) 1 (204).

## erudition/cli.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 29-30 | equivalent-ish (performance) | With CLAUDE_CONFIG_DIR unset, `access.current_account` returns PERSONAL_IDENTITY at its own `env is None` check (access 960-962), so the function still returns None; the guard only skips `load_config` and `load_lock`. (A NUL in `--vault` could make `load_lock` raise ValueError, but argv can't carry a NUL.) | Could be deleted; keep for cost. |
| 30 | equivalent-ish (performance) | Same as 29-30. | Same |
| 35 | gap-high | Without the import, `load_config` raises NameError, swallowed by `except Exception`, so the vault is `Path(".")`. With CLAUDE_CONFIG_DIR set to a lock-recorded personal folder other than `~/.claude` (the case test_access_account::test_lock_recorded_custom_personal_folder_is_personal covers) and no `--vault`, run from outside the vault: no lock found, the folder is foreign, `erudition doctor/bootstrap/lint/pending/upgrade` is wrongly refused. A work account's refusal also names "foreign" instead of its id. | `tests/test_cli.py::test_account_refusal_reads_the_configured_vault` (in-process): vault whose lock records `[accounts.personal] config_dir = <tmp>/my-claude`, `ERUDITION_VAULT_PATH=<vault>`, `CLAUDE_CONFIG_DIR=<tmp>/my-claude`, chdir to tmp → `cli.account_refusal("erudition doctor", []) is None`. |
| 41-42 | gap-high | Every shell with CLAUDE_CONFIG_DIR set is refused, including the personal account with `CLAUDE_CONFIG_DIR=~/.claude` or its lock-recorded folder (account_refusal's own docstring allows those). The canary only checks that work accounts are refused; no test runs a personal account with CLAUDE_CONFIG_DIR set. | `tests/test_cli.py::test_the_personal_account_with_config_dir_set_is_not_refused`: `HOME=<tmp>`, `CLAUDE_CONFIG_DIR=<tmp>/.claude` → `cli.account_refusal("erudition doctor", ["--vault", str(vault)]) is None`. |
| 73-77 | equivalent-ish (subprocess) | No args → `args[0]` IndexError instead of starting the server. Pinned by the stdio clients that launch bare `python -m erudition`: test_canary.py (StdioServerParameters at 550), test_server_scope.py::test_unknown_scope_refuses_to_start, test_concurrency_accounts.py. | none |
| 79-83 | equivalent-ish (subprocess) | `--version` would exit 2 as unknown. Pinned by test_upgrade.py::test_version_prints_and_exits_without_starting_the_server. | none |
| 86-88 | equivalent-ish (Windows CI, subprocess) | Only matters where the pipe's default encoding can't encode ✅/↷ (cp1252 on Windows). Pinned on Windows CI by test_bootstrap.py::test_the_erudition_command_runs_bootstrap and test_git_sync.py::test_the_real_command_can_print_a_warning_to_a_pipe (both strip PYTHONIOENCODING/PYTHONUTF8 and run the real command). | none |
| 87-88 | equivalent-ish (Windows CI, subprocess) | Same as 86-88. | none |
| 88 | equivalent-ish (Windows CI, subprocess) | Same as 86-88. | none |
| 89-91 | equivalent-ish (subprocess) | `--help` would exit 2 as unknown. Pinned by test_cli.py::test_help_lists_the_commands_and_exits_0. | none |
| 92-94 | equivalent-ish (subprocess) | An unknown command would hit `RUNNERS[command]` KeyError (exit 1, traceback). Pinned by test_cli.py::test_an_unknown_first_argument_exits_2_naming_the_commands_without_starting_the_server (asserts exit 2 and one stderr line). | none |
| 98 | equivalent-ish (subprocess) | Silent refusal. Pinned by test_doctor_json.py::test_a_work_account_running_doctor_json_is_refused_in_plain_text and test_upgrade.py::test_a_work_account_is_refused (exact stdout). | none |

Tally, cli.py (11 rows): dead 0 / gap-high 2 (35, 41-42) / gap-low 0 / equivalent-ish 9
(29-30, 30 performance; 73-77, 79-83, 89-91, 92-94, 98 subprocess; 86-88, 87-88, 88 Windows CI subprocess).

## gap-high list

- bootstrap.py 128-130 and 130: no-hosts manifest → `--yes` run fails, or an empty `[hosts.<key>]` table is written into the vault.
- bootstrap.py 143-145: `--dry-run` with a missing host key asks and writes machines.toml.
- bootstrap.py 463: on Windows the default vault_rule is `/D:/…`, so work-account deny rules miss the vault.
- bootstrap.py 689-690 and 690: scope PreToolUse hooks lose their matchers; ticket-gate blocks Read/Grep in the work account.
- bootstrap.py 937-944 and 944: `--dry-run --scope` writes the account's settings.json deny rules and the deny record.
- cli.py 35: without the import, a personal account with a custom config folder is refused outside the vault.
- cli.py 41-42: every CLAUDE_CONFIG_DIR shell is refused, the personal account included.
