# Triage: hooks group (hooks)

Survivors from `hooks.survivors.tsv` (clean rerun), lines at c1a7094 (`erudition/` identical to 440a32d). Verdicts:
**dead** (delete it), **gap-high** / **gap-low** (user-visible change no test pins; add the test), **equivalent**
(performance, unread wording, pinned by a subprocess test, or kept only because mypy needs it).

Every row was rerun in a copy of the tree against the hook test files the probe used plus the subprocess and stress
tests it could not see (`test_hooks`, `test_hooks_scope`, `test_digest_hooks`, `test_claude_md_refresh`,
`test_denyrules`, `test_guard_repos`, `test_guard`, `test_portable_hooks`, `test_doctor_brief`, `test_stress`). Only
630-631 and 631 were caught there, by a subprocess test; every other row survived again.

Facts the verdicts lean on:
- The hook's stderr and `systemMessage` are its only failure report (CLAUDE.md: hooks fail open and say so;
  `_personal_stop`'s docstring: Claude Code hides the stderr of a hook that exits 0, so `systemMessage` is what the
  user sees). A fail-open line that goes missing is a user-visible change: those rows are gaps, not equivalent.
- mypy runs with its default `warn_no_return`: a function typed `-> X | None` or `-> list[str]` that can fall off
  its end is an error. Measured by replacing each line with `pass` and running `mypy erudition/hooks.py`.
- `access.run_as` (access.py:966-995) only returns an account the lock it was given holds, so `_load_scope`'s
  refusal (541-546) is reached only when `load_config()` reads a different vault or lock than `_access_vault()`.

**Bug found while triaging (408, pre-existing at 5a35ca2):** `_session_end`'s docstring says "Config from the
user-level file, never $CLAUDE_PROJECT_DIR (this fires in every repo)", and the digest follows it, but the deny-rule
refresh on line 408 uses `_hook_config()`, which ranks `$CLAUDE_PROJECT_DIR` above the user-level file. With the vault
configured in `~/.config/erudition/erudition.toml` (the bootstrap default), a personal session ending in any other repo
runs `denyrules.refresh(<that repo>)`. Reproduced: `test_session_end_ignores_project_dir` with the user-level file and
a spy on `denyrules.refresh` records the project folder, not the vault.

**Bug found while triaging (541-546, pre-existing at 5a35ca2, reported only):** `_load_scope`'s docstring says "The
vault comes from ERUDITION_VAULT_PATH or the user config, never the project folder", but `load_config()` reads
`erudition.toml` from the working folder before the user-level file, while `_active_scope` judged the account by
`configured_vault_path()`, which never reads the working folder. A scoped hook run in a repo holding an `erudition.toml`
runs on the vault that file names. Reproduced: user config → vault, `./erudition.toml` → an empty folder, scoped
session-start prints `access not approved for this account: ask the user (tuncarp: missing)` and writes the refusal
log into the empty folder. With a hash-consistent lock there, the scoped hooks (deny-rule refresh, CLAUDE.md refresh,
lint, commit) would run against it.

## erudition/hooks.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 83 | gap-low | `session_start_payload(vault, note)` with no `lines` and a note that can't be read (a folder): without the copy `lines` is None and 90's `append` raises AttributeError instead of the ⚠️ line. | `test_hooks.py::test_session_start_payload_reports_a_note_it_cannot_read`: call without lines → context starts `"\n⚠️ {note}: "`. |
| 92-93 | gap-low | A note with no trailing newline plus status lines gives `"note\nline"` instead of `"note\n\nline"`: the first status line runs into the note's last paragraph. | `test_hooks.py::test_session_start_payload_reads_configured_note`: note `"Where we left off."`, lines `["status line"]` → `"Where we left off.\n\nstatus line\n"`. |
| 103-104 | gap-low | A hook run by hand from a terminal: without the check `sys.stdin.read()` waits for typing (and `None` stdin raises AttributeError, not caught by 106). | `test_hooks.py::test_run_hook_cli_unknown_subcommand_returns_empty_payload`: a fake tty stdin whose `read` raises → still `{}`. |
| 174 | gap-low | The memory mirror's check names a manifest it can't parse on stderr; fail-open reporting (fallback-audit fix 5). | `test_hooks.py::test_the_memory_mirror_refuses_a_v6_accounts_config_folder`: break the manifest → stderr starts `scope config folders unknown: `. |
| 178 | gap-high | Without it the approved lock's accounts are never judged: with the manifest unparseable and a valid lock, a mirror target inside a work account's config folder is allowed (the personal vault's memory written into a work account's folder). | Same test: break the manifest, target under `~/.claude-acme/.claude` → refusal names `account acme`. |
| 193 | equivalent | Falling off the end also returns None, but mypy needs it (`Missing return statement` at 163). | Keep. |
| 200-201 | gap-low | With the digest off, the scan would still run: a broken interface then holds every commit (`⚠️ Daily scan could not run`), and every Stop pays a `git status`. | `test_digest_hooks.py::test_stop_without_a_declared_interface_still_commits`: digest off, interface broken → Stop still commits. |
| 201 | gap-low | Same as 200-201 (the body alone). | Same test. |
| 264 | dead | The nested `attempt` has no return annotation; falling off the end after `say(...)` returns None the same. mypy passes without it. | Delete line 264. |
| 408 | gap-high | Without it no deny-rule refresh runs at a personal SessionEnd, the one hook that fires in every repo; work accounts keep stale rules until the next vault session. Also the bug above. | `test_digest_hooks.py::test_session_end_ignores_project_dir`: spy on `denyrules.refresh` → called once with the configured vault. |
| 430 | gap-low | The ⚠️ line for a digest that couldn't start at session start is the only report in the session context; fail-open reporting. | `test_portable_hooks.py::test_session_start_warns_instead_of_failing_on_a_broken_manifest`: `"\n⚠️ digest skipped: " in context`. |
| 432-433 | gap-low | Digest on, no interface declared: without the return the backfill is launched against a vault it can't write, and the nudges fail into a ⚠️ line. | `test_digest_hooks.py::test_session_start_without_automation_adds_nothing`: parametrize "digest on, no interface" → no launch, no digest line. |
| 537 | gap-high | Only the refusal branch (543) uses `refusals`; without the import a scope the lock no longer approves crashes with NameError: no refusal logged, generic "failed: NameError" line, `{}` printed. Wrong refusal. | `test_hooks_scope.py::test_a_refused_hook_is_logged`: `_active_scope` faked to return the account after the lock went away → `(0, "", "erudition hook stop: access not approved … (tuncarp: missing)\n")`, refusal logged with surface `stop`. |
| 541-546 | gap-high | The second lock check: without it an account the lock at `load_config()`'s vault doesn't approve runs scoped (AccountView over a LockProblem, or over a table without the account). Reachable (see the bug above) and on a lock that changes mid-hook. | Same test. |
| 572 | dead | `age` is read only in `build`, and only when `result` is neither "missing" nor "unreadable" (593-597), which leaves the dict branch that sets it on 580. `doctor.read_cached` (doctor.py:767-783) returns only a dict, "missing" or "unreadable"; mypy passes without it. | Delete line 572. |
| 603 | dead | The inner `range(min(len(shown), 3), -1, -1)` always yields 0, so `line` is assigned before 609 on every path; mypy passes without it. | Delete line 603. |
| 623 | equivalent | Falling off the end returns None, but mypy needs it (612). | Keep. |
| 630-631 | equivalent | Pinned by a subprocess test: `test_claude_md_refresh.py::test_session_start_re_renders_after_a_pulled_lock` fails on the deletion (rerun). | Keep. |
| 631 | equivalent | Same subprocess test. | Keep. |
| 636 | gap-low | The scoped brief's failure line on stderr (and its refusal-log entry): fail-open reporting, the settled keep in fallback-audit. | `test_hooks_scope.py::test_a_scoped_brief_that_cannot_be_built_is_the_header_alone` (new): broken interface → stderr `scope brief skipped: <CONFIG_ERROR>`. |
| 637 | gap-low | Without the header fallback `brief` is unbound: NameError, the hook prints `{}`, the session gets no context at all. | Same test: context `== "Scope tuncarp\n"`. |
| 662 | gap-low | When no project note is found `blocks` is unbound: NameError → the header-only fallback, losing the doctor line and Recent Log. | `test_hooks_scope.py::test_cwd_outside_projects_root_gets_the_index_note`: delete both project notes → first line `Scope tuncarp · repo <cwd> → [[tuncarp]]`. |
| 683-684 | gap-low | Without the loop an oversized brief is cut mid-section at 4000 bytes instead of losing whole sections from the bottom. | `test_hooks_scope.py::test_oversize_brief_is_capped_and_keeps_the_header`: a 3000-char ready ticket → no "Next ticket", no "Recent Log", ends with the last decision. |
| 700-701 | gap-low | A host with no `projects_root` (or none for this host): `Path(None)` raises TypeError → header-only brief. | `test_hooks_scope.py::test_version_and_host_status` (unknown host): first line `Scope tuncarp · repo Tuncarp-Playground → [[Tuncarp]]`. |
| 701 | gap-low | Same as 700-701 (the return alone). | Same test as 700-701. |
| 715-720 | gap-low | Without the loop the brief names the first project the account may log to (folder order) instead of its own depth-1 professional project. | `test_hooks_scope.py::test_unmapped_repo_gets_the_index_note_brief`: add a shared `Kioku` zone with log (sorts first) → still `→ [[Tuncarp]]`. |
| 716-717 | gap-low | The log-zone filter only matters when a professional zone entry the account can't log to names a project it can log to through another zone (nested zone entries). | Left: needs a contrived nested-zone table; see the gaps report. |
| 717 | gap-low | Same as 716-717. | Left. |
| 719-720 | gap-low | Same as 715-720 (the loop never returns). | Same test as 715-720. |
| 720 | gap-low | Same as 715-720. | Same test. |
| 750 | equivalent | Falling off the end returns None, but mypy needs it (739). | Keep. |
| 790 | equivalent | Without it the function returns None, and the caller's `if items` (671) treats None like `[]`; mypy needs it (781). | Keep. |
| 835 | gap-low | Without the reset a board whose first table is not the ticket table (a legend) glues the next table onto it; `_board_rows` reads the legend's header and finds no ticket column, so "Next ticket" disappears. | `test_hooks_scope.py::test_session_start_brief_for_a_mapped_repo`: prepend a `Status / Meaning` legend table → `Next ticket: 02 login-fix` still there. |
| 850 | gap-high | A scoped Stop no longer refreshes the account's deny rules (access). | `test_hooks_scope.py::test_scoped_stop_mirrors_no_memory`: with the config folder present, its `settings.json` holds `permissions` after the Stop. |
| 866 | gap-low | The scoped lint failure's fixed stderr line (and refusal-log entry): fail-open reporting. | `test_hooks_scope.py::test_scoped_stop_holds_the_commit_when_the_note_interface_cannot_be_loaded`: `f"lint skipped: {CONFIG_ERROR}"` in stderr. |
| 897-898 | gap-high | A `git status` (or `git diff`) that fails with empty stdout reads as "access files unchanged": the scoped Stop commits and pushes access files it can't vouch for. Fallback-audit's "safe answer from an error path" shape. | `test_hooks_scope.py::test_a_manifest_outside_the_vault_never_holds_the_stop`: `_access_hold` on a folder that isn't a repo → `"access"`, stderr `access file check failed: `. |
| 909 | gap-high | A scoped SessionEnd no longer refreshes the account's deny rules (access). | `test_hooks_scope.py::test_scoped_session_end_launches_the_scope_digest_without_config_dir`: `settings.json` holds `permissions` afterwards. |
| 959-960 | equivalent | Performance only: an empty command reaches `_account_guard`, whose `guard.account_block("")` returns None (guard.py:225-245 finds no words), so the result is ALLOW either way. | Keep. |
| 960 | equivalent | Same as 959-960. | Keep. |
| 963 | gap-low | A non-string command (e.g. `7`) for a work account: without the reset `account_block(7)` raises TypeError, so the block message is "couldn't check this command (TypeError …)" plus a refusal-log entry instead of "couldn't read this command". Still blocked. | `test_guard_repos.py::test_an_unreadable_command_is_blocked_for_a_work_account`: parametrize `{"command": 7}`. |
| 980-981 | gap-low | The "account check without a vault" stderr line, fail-open reporting for the non-quiet (session hooks) path. | `test_hooks_scope.py::test_without_a_vault_no_lock_from_cwd_is_trusted`: `"account check without a vault: no vault" in err`. |
| 981 | gap-low | Same as 980-981. | Same test. |
| 1021 | dead | `table is None` exactly when `lock` is not an AccessTable (998), so `lock` is a LockProblem; mypy passes without the assert. | Delete line 1021. |
| 1023 | dead | `table` is not None only when `load_lock(vault)` on 978 returned a table, which assigned `vault` on 977; mypy passes without the assert. | Delete line 1023. |
| 1068-1069 | gap-low | A scoped hook whose own settings can't be updated says so with a fixed line; without it the account hears nothing (the raw stderr is swallowed by design). | `test_denyrules.py::test_one_unreadable_settings_file_does_not_stop_the_others`: `_refresh_deny_rules(vault, "acme")` → stderr is exactly `deny rules for acme not updated: <CONFIG_ERROR>`. |
| 1071-1072 | gap-low | The personal hook's per-rule change lines on stderr. | `test_denyrules.py::test_session_start_regenerates_from_a_newer_lock`: `deny rule removed for tuncarp: Read(<Kioku>/**)` in stderr. |
| 1072 | gap-low | Same as 1071-1072. | Same test. |
| 1097 | gap-low | A crashing PreToolUse hook allows and says so (fallback-audit settled keep, "owed: a test"); 953 is pinned for git-guard, this line is the ticket gate's. | `test_guard.py::test_a_crashing_destructive_check_allows_and_says_so`: `gate.check` raises → exit 0, `erudition hook ticket-gate failed (allowing): …` on stderr. |
| 1177-1179 | gap-high | A ScopeError for an account must print the refusal and nothing on stdout; without it the refusal is reported as a generic failure through `_scoped_error` (an extra refusal-log entry) and `{}` is printed. | Same test as 537. |

Tally (hooks): dead 5 (264, 572, 603, 1021, 1023) · gap-high 8 (178, 408, 537, 541-546, 850, 897-898, 909, 1177-1179) ·
gap-low 28 · equivalent 8 (193, 623, 630-631, 631, 750, 790, 959-960, 960).

Gap-high: 178, 408, 537, 541-546, 850, 897-898, 909, 1177-1179.
