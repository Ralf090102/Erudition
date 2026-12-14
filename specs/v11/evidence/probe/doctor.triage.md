# Triage: doctor group (doctor, gate, git_utils, gitsource, guard, denyrules)

Survivors from `<module>.survivors.tsv`, lines at HEAD 440a32d. Verdicts: **dead** (delete it), **gap-high** / **gap-low**
(user-visible change no test pins; add the test), **equivalent** (performance, unread wording, or pinned by a
subprocess test), **caught** (timeout).

Facts the verdicts lean on:
- `hooks._run_pre_tool_use` (hooks.py:1093-1097) turns any exception from a PreToolUse hook into exit 0 (allow), and
  `hooks._git_guard` (hooks.py:950-954) does the same for `guard.check`. So a crash in `gate.check` or
  `guard.dangerous` **fails open**. A crash in `guard.account_block` is caught at hooks.py:965-967 and **fails closed**
  (BLOCK "couldn't check this command").
- `cli.account_refusal` (cli.py:23-43) refuses `erudition doctor` for a non-personal account before `doctor.run` runs
  (pinned by `test_doctor_json.py::test_a_work_account_running_doctor_json_is_refused_in_plain_text`).
- `doctor` is a diagnostic: a doctor gap gives a false ✅ or a crash, never a wrong write. They are all low.

**Bug found while triaging (denyrules 188-189):** the fingerprint (`denyrules.fingerprint`, line 146) holds the lock,
the repos' folder names and origins, the live hints and `RULES_VERSION`, but not the vault path. After the vault moves,
the record (which moves with it) still matches, every old rule is still in `settings.json`, so `regenerate_account`
returns `[]` and the new vault path is never denied. Reproduced in a scratch test: `repo_world.build`, `refresh`, copy
the vault to a new folder, `refresh(new)` → `changes == []` and `Read(<new vault>/**)` is not in the deny list.
Deleting the short-circuit would fix it; the better fix is to put `str(vault)` (and the resolved projects_root) into the
fingerprint.

## erudition/doctor.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 91-92 | dead | Invariant check no input reaches: every `r.fail(...)` in doctor.py passes a fix (38 calls), `ok`/`warn`/`info` never pass one, `bootstrap.vault_manifest` calls `fail` with 3 args, and line 803 builds `Record("scope", "fail", None, refusal, fix)` with a fix. `status` only comes from the four partialmethods (119-122) and line 803. | Delete lines 91-92 (keep 89-90, pinned by `test_recording_an_unregistered_id_raises`). |
| 277-279 | gap-low | `claude mcp get` exiting non-zero falls through: `_fields("")` is empty, so it fails `eru comes from an unknown scope, not user scope` instead of `no eru server (<git line>)`. Still ❌, wrong reason. | `test_doctor.py::test_a_missing_mcp_server_says_so`: fake `claude` that exits 1 printing `No MCP server found` → `"❌ mcp: no eru server (No MCP server found)" in out`. |
| 297 | gap-low | A missing `~/.claude/CLAUDE.md` records nothing: no ❌, exit 0. | `test_doctor.py::test_a_missing_claude_md_fails`: delete it from the healthy home → `"❌ CLAUDE.md: " in out and "is missing" in out`, exit 1. |
| 302-304 | gap-low | `skills_dir` missing from the vault → `source.iterdir()` raises `FileNotFoundError`: doctor crashes with a traceback instead of one ❌ line. | `test_doctor.py::test_a_skills_dir_not_in_the_vault_fails`: remove the folder → `"❌ skills: <rel> is not in the vault"`, no traceback. |
| 343 | gap-low | A missing or non-JSON `~/.claude/settings.json` records nothing (the return still skips the compare): exit 0. | `test_doctor.py::test_a_missing_settings_json_fails`: delete it → `"❌ settings: " in out and "is missing" in out`. |
| 356-358 | gap-low | Without the `which git` check, `run_git` raises `FileNotFoundError`, caught at 361 → ⚠️ `can't list tracked files` instead of ❌ `git not found`; exit 1 becomes 0. | `test_doctor.py::test_untracked_without_git_fails`: `check_untracked` listed, `PATH` without git → `"❌ untracked: git not found → install git"`. |
| 357 | gap-low | Same input: the branch returns with no record, so a listed `check_untracked` is silently skipped. | Same test. |
| 358 | gap-low | Same input: the ❌ is recorded, then `run_git` raises and a second ⚠️ `can't list tracked files` line (and JSON record) follows. | Same test, plus `out.count("untracked:") == 1`. |
| 364-366 | gap-low | `git ls-files` failing (vault not a git repo) falls through with empty stdout → ✅ `<paths> not tracked`, a false pass. | `test_doctor.py::test_untracked_in_a_vault_that_is_no_repo_warns`: vault without `.git`, `check_untracked = [".obsidian/workspace.json"]` → `"⚠️ untracked: can't list tracked files"`. |
| 400-401 | gap-low | `doctor --scope` stops warning that the approved lock and the live `[access]` table differ (`access table changed: …`). | `test_doctor_json.py::test_a_scope_run_warns_of_an_unapproved_change`: change the manifest's access after `approve` → `"⚠️ access: access table changed" in out`. |
| 401 | gap-low | Same as 400-401. | Same test. |
| 413 | gap-low | A scope run against a missing/broken lock prints only `Vault: …`, records nothing, exits 0, and (personal shell) caches `failed: false` for the account, so the session-start brief shows it healthy. | `test_doctor_json.py::test_a_scope_run_without_a_lock_fails`: delete `access.lock` → `"❌ scope: " in out`, exit 1. |
| 416-418 | gap-low | An approved account with no `config_dir` crashes with `TypeError` (`None / "CLAUDE.md"` or `None / "settings.json"`) instead of ❌ `has no config_dir`. | `test_doctor_json.py::test_a_scope_without_config_dir_fails`: account without `config_dir`, approve → `"❌ scope: account acme has no config_dir"`, no traceback. |
| 432 | gap-low | The scope's missing or non-JSON `settings.json` records nothing; the hooks and deny checks are skipped too, so a work account with no settings (no deny rules, no scoped hooks) passes. | `test_doctor_json.py::test_a_scope_without_settings_fails`: delete `<config>/settings.json` → `"❌ settings: " in out`, exit 1. |
| 434 | gap-low | A `settings.json` that is a JSON array or string reaches `settings.get(...)` → `AttributeError` crash. | `test_doctor_json.py::test_a_scope_settings_that_is_no_object_does_not_crash`: write `[]` → no traceback, a `hooks` ❌. |
| 442-445 | gap-low | Deleting the `elif` drops its `else` too: a missing or wrong MCP entry in the scope's `.claude.json` records nothing. | `test_doctor_json.py::test_a_scope_without_its_mcp_entry_fails`: remove the server → `"❌ mcp: no eru server in"`. |
| 443 | gap-low | Same input: the missing-entry branch records nothing. | Same test. |
| 451 | dead | `run_scope`'s return value is discarded: its only caller is line 797 (`run_scope(r, vault, manifest, scope)`), and `run` exits on `r.failed` (830). `bootstrap.run_scope` and `access_cli.run_scope` are other functions. | Delete the return and make `run_scope` return None (also drop `return 1` at 414/418 to bare `return`). |
| 487-488 | gap-low | No `gh` on PATH → `bootstrap.capture([None, …])` raises `TypeError`, not in `(OSError, SubprocessError)`: `doctor --scope` crashes on a machine without gh. | `test_doctor_json.py::test_a_scope_run_without_gh_reports_not_logged_in`: PATH without gh → `"gh login: not logged in (or gh not found)"`, no traceback. |
| 493 | gap-low | `_gh_login` always returns None: `gh login` always reads "not logged in" and the `identity` ⚠️ for a work gh login equal to the personal one never fires. | `test_doctor_json.py::test_the_same_gh_login_warns`: fake `gh auth status` printing `Logged in to github.com account me` for both → `"⚠️ identity: gh login me is the personal one"`. |
| 504-512 | gap-low | No repo is ever picked: identity is read from the global config (`global; no granted repo here`) even when the account has a writable repo whose `user.email` differs. | `test_doctor_json.py::test_identity_is_read_in_the_first_writable_repo`: writable repo with its own `user.email` → `git email: <repo email> (in <repo>)`. |
| 507-512 | gap-low | Same as 504-512. | Same test. |
| 508 | dead | `assert root is not None` is for the type checker: the loop body only runs when `repo_folders(root)` returned folders, and `repo_folders` returns `[]` for `root is None` (denyrules.py:77-78). | Delete line 508 (if mypy needs it, narrow with `if root is not None` around the loop instead). |
| 510-512 | gap-low | Same as 504-512: no folder is ever chosen. | Same test. |
| 511 | gap-low | Same as 504-512: the matching folder is never assigned, `repo` stays None. | Same test. |
| 512 | gap-low | Without `break`, the last writable repo wins instead of the first (sorted order), so the identity shown comes from another repo. | Same test with two writable repos (`a-repo`, `b-repo`, different emails) → `in a-repo`. |
| 543 | gap-low | A scope with no `claude_md` loses its ✅ line (text and JSON). | `test_doctor_json.py::test_a_scope_without_claude_md_says_so`: account without `claude_md` → `"✅ CLAUDE.md: the scope sets no claude_md"`. |
| 548 | gap-low | After ❌ `<rel> is not in the vault`, execution continues; with no CLAUDE.md in the config folder `current == wanted == None`, so a contradictory ✅ `matches <rel>` follows. | `test_doctor_json.py::test_a_missing_scope_claude_md_source_is_one_fail`: `claude_md` naming a missing note → exactly one `claude_md` record, status fail. |
| 554 | gap-low | A missing `<config>/CLAUDE.md` records nothing. | `test_doctor_json.py::test_a_missing_scope_claude_md_fails`: delete it → `"❌ CLAUDE.md: " in out and "is missing"`. |
| 562 | gap-low | A scope with no skills loses its ✅ `none listed` line. | `test_doctor_json.py::test_a_scope_without_skills_says_none_listed`. |
| 564-566 | gap-low | `skills_dir` unset with scope skills listed → `vault / None` `TypeError` crash instead of ❌ `the manifest has no [bootstrap] skills_dir`. | `test_doctor_json.py::test_scope_skills_without_skills_dir_fails`. |
| 621-623 | gap-low | Unreachable from `run_scope` while 413 stays (an unapproved lock returns there first), but reachable when the lock breaks between the two reads; then `lock.projects_root` raises `AttributeError`. Called directly it crashes. | `test_denyrules.py::test_check_scope_deny_with_a_broken_lock_fails`: call `doctor.check_scope_deny` with a corrupt `access.lock` → one `deny` fail record. (Or delete together with a decision that 413 covers it.) |
| 638-639 | gap-low | No `claude` on PATH → `capture([None, …])` raises `TypeError`, not caught (`OSError, TimeoutExpired, ValueError`): `doctor --scope` crashes. | `test_doctor_json.py::test_a_scope_run_without_claude_reports_it`: PATH without claude → `"ℹ️ login: claude not found"`. |
| 645-646 | gap-low | A failing `claude auth status` reads `not logged in` instead of `unknown (claude auth status failed)`. | `test_doctor_json.py::test_a_failing_auth_status_is_unknown`: fake claude exiting 1 for `auth status`. |
| 740-741 | gap-low | Defence in depth: the CLI already refuses a work account (cli.py:96-100). It differs only when `cli.account_refusal` judged a different vault than `_find_vault` picks (no `--vault`, cwd is another vault) or `doctor.run` is called directly; then a work account writes `.erudition/doctor/<host>/<account>.json` into the vault and overwrites what the personal brief shows. | `test_doctor_json.py::test_a_work_account_never_caches`: monkeypatch `access.current_account` to a work account → `doctor.cache_account(vault, None) is None`. |
| 766-767 | gap-low | `read_cached` stops rejecting odd names: `ERUDITION_HOST=..` or an account `-x` (`access._NAME` allows a leading `-`) reads another file under `.erudition/` instead of `unreadable`. Read-only, but the brief would show another host's or account's result. | `test_doctor_brief.py::test_a_host_or_account_name_with_a_path_is_unreadable`: `read_cached(vault, "..", "personal") == "unreadable"` with a valid doc planted at `.erudition/personal.json`. |

Tally: dead 3 (91-92, 451, 508) / gap-high 0 / gap-low 33 / equivalent 0.

## erudition/gate.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 50 | **gap-high** | `_case_insensitive()` returns None: on macOS a path spelled in another case than `projects_root` (`~/github/App/x.py` vs `~/GitHub`) is outside the root, so it passes ungated, and `Specs/` stops matching the planning prefix. Windows is pinned by `test_gate.py::test_windows_paths_match_the_root_in_any_case`, which is skipped off Windows; darwin is pinned by nothing. | `test_gate.py::test_macos_paths_match_the_root_in_any_case`: monkeypatch `sys.platform = "darwin"`, project with no plan → `_gate(capsys, str(project / "app.py").lower())[0] == 2`. |
| 66-67 | **gap-high** | A file directly in `projects_root` (`~/GitHub/notes.md`) becomes project `notes.md` with `rel ""`: no plan → BLOCK "notes.md has no version plan yet". A wrong refusal. `hooks._repo_of` (hooks.py:702) would also read a session started in `projects_root` as a repo named `x`. | `test_gate.py::test_a_file_directly_in_projects_root_passes`: `_gate(capsys, machine / "notes.md") == (0, "")`. |
| 84 | **gap-high** | Without the sort, the "latest" version is whatever glob returns last. `test_gate.py::test_v10_is_newer_than_v2` survives only because it creates `v2` before `v10` and the directory listing kept that order. With v10 listed first, `{"v2": "done", "v10": "planning"}` reads v2 as latest and done, so edits to existing files pass while v10 is unsigned. | Strengthen `test_v10_is_newer_than_v2`: create `v10` before `v2` (or monkeypatch `gate.glob.glob` to return reversed order) and keep the `App2 v10 is still planning.` assertion. |
| 94-95 | gap-low | A missing/non-string path crashes later (`Path(None)`), which `hooks._run_pre_tool_use` turns into exit 0: same verdict, plus a `failed (allowing)` stderr line; pinned by `test_never_blocks_on_its_own_bad_input`. The one changed verdict is `file_path: ""`: `os.path.abspath("")` is the hook's cwd, so with cwd in a subfolder of a gated project the empty path is BLOCKed. | `test_gate.py::test_an_empty_path_passes_from_inside_a_project`: `monkeypatch.chdir(project / "src")`, stdin `{"tool_input": {"file_path": ""}}` → exit 0, stderr empty. |
| 95 | gap-low | Same as 94-95. | Same test. |

Tally: dead 0 / gap-high 3 (50, 66-67, 84) / gap-low 2 / equivalent 0.

## erudition/git_utils.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 66-67 | gap-low | A failed `git add` (an ignored path, a bad pathspec) goes on to `git commit`, which commits whatever else is staged under the message `erudition: <action> <path>`, or warns `git commit failed (nothing added…)` instead of `git add failed`. | `test_git_utils.py::test_commit_write_stops_when_add_fails`: stage an unrelated file, `.gitignore` the written note → warning starts `auto-commit skipped: git add failed` and `HEAD` is unchanged. |
| 67 | gap-low | Same as 66-67. | Same test. |
| 70-71 | gap-low | A failed commit (a rejecting pre-commit hook, no identity) returns None: the tool reports success with no `auto-commit skipped` warning. | `test_git_utils.py::test_a_rejected_commit_is_a_warning`: `.git/hooks/pre-commit` that exits 1 → result starts `auto-commit skipped: git commit failed`. |
| 72 | dead | `return None` at the end of the `try`; falling off the function returns None too. | Delete line 72. |
| 94-95 | caught | Timeout: without the exit test the loop never ends. | None. |
| 95 | caught | Timeout, same. | None. |
| 96 | equivalent | Without the sleep the lock retry spins `git` back to back for 5 s instead of every 0.2 s: same results, more processes. | None (performance only). |
| 160-161 | gap-low | Every changed file is scanned, not only Dailies: an `(auto:…)` line that trips a redaction rule in a project note now holds the Stop commit. (The `"D" in code` half is redundant: a deleted file's diff has no `+` lines and an unreadable one hits 168.) | `test_git_sync.py::test_only_daily_notes_hold_the_commit`: automation on, a non-Daily note with `- x (auto:session) <secret>` → `unsafe_daily_lines(...) == []`. |
| 161 | gap-low | Same as 160-161. | Same test. |
| 296-297 | gap-low | A relative path walks `.git` up from the process cwd (`"src/x.py"` → `src`, `.`). Every in-tree caller passes an absolute path (gate: Claude Code's `file_path`; hooks.py:702 joins `cwd`; guard places paths absolute; digest/transcript use transcript cwds), so it changes only a relative `file_path`, which in a linked worktree is then judged under the main checkout. | `test_git_utils.py::test_a_relative_path_is_no_worktree`: `monkeypatch.chdir(worktree)`, `linked_worktree("src/x.py") is None`. |
| 297 | gap-low | Same as 296-297. | Same test. |
| 301-302 | gap-low | A plain clone nested inside a linked worktree (`<wt>/vendor/lib/.git` is a folder) keeps walking up to `<wt>/.git` and is mapped to the outer repo's main checkout; the gate then judges it by the outer project. | `test_git_utils.py::test_a_repo_inside_a_worktree_is_its_own`: `git init` inside a worktree → `linked_worktree(<inner>/a.py) is None`. |
| 302 | gap-low | Same as 301-302. | Same test. |
| 305 | dead | `return None` at the end of the function; falling off returns None. | Delete line 305. |
| 332-333 | gap-low | Only a malformed `.git` file (no `gitdir:` prefix) reaches it; the slice then drops 7 characters and the `commondir` read nearly always fails into `except OSError` → None anyway. The result differs only if `<folder>/<line[7:]>/commondir` exists. Contrived, but not provably dead. | `test_git_utils.py::test_a_git_file_without_gitdir_is_no_worktree`: `.git` file `xxxxxxx.` plus `<folder>/commondir` naming a real `.git` → `linked_worktree(...) is None`. |
| 339-340 | gap-low | A worktree of a bare repo (`commondir` → `proj.git`) maps to `proj.git`'s parent as "main checkout": its files are judged as if they sat in the folder holding the bare repo (the gate gates them under the wrong project name). The docstring promises None. | `test_git_utils.py::test_a_worktree_of_a_bare_repo_is_not_linked`: `git clone --bare`, `git worktree add` → `linked_worktree(<wt>/a.py) is None`. |

Tally: dead 2 (72, 305) / gap-high 0 / gap-low 11 / equivalent 1 / caught 2.

## erudition/gitsource.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 99-100 | dead (one of the pair) | `commits` has one caller, `git_lines` (line 233), which passes `email=email` only after `if not email: … continue` (228-231). Mutually redundant with 231: delete one, not both. | Delete 99-100 and keep 231 (the caller's skip also records `no user.email`), or the reverse. |
| 109-110 | gap-low | With no commit by this user, `_patch_ids(repo, [])` runs `git log --no-walk --stdin` with empty input, which defaults to `HEAD` (checked: exit 128 `does not have any commits yet` in an empty repo). An empty repo with `user.email` set is then skipped as `patch-id failed` in the digest report instead of quietly giving nothing; in other repos it is one wasted patch-id of HEAD (60 s timeout on a huge commit). | `test_gitsource.py::test_an_empty_repo_gives_nothing_and_is_not_skipped`: `git init`, set `user.email`, allowlist it → `report.skipped == {}` and no drafts. |
| 110 | gap-low | Same as 109-110. | Same test. |
| 231 | dead (one of the pair) | After the `skipped` entry, `commits(repo, start, email=None)` calls `user_email(repo)` again, gets None, and returns `[]` at 99-100: nothing counted. Redundant only while 99-100 stays. | See 99-100. |
| 243 | gap-low | Two commits with the same key in one run (a cherry-pick onto another local branch keeps author date, subject and patch-id) are both counted: `2 commits` for one piece of work. Across runs the day files dedupe it, within a run only this line does. | `test_gitsource.py::test_a_cherry_pick_in_the_same_run_counts_once`: commit on `main`, `git cherry-pick` onto `feat` → one draft `1 commit`. |
| 244 | gap-low | A GitHub squash merge whose `* ` lines are commits counted in the same run is counted too (subjects only come from earlier day files): `3 commits` for two plus their squash. | `test_gitsource.py::test_a_squash_of_this_runs_commits_is_skipped`: commits `a`, `b`, then a commit by `noreply@github.com` titled `PR (#1)` with body `* a\n* b` → `2 commits`. |

Tally: dead 2 (99-100 or 231: one deletion, not both) / gap-high 0 / gap-low 4 / equivalent 0.

## erudition/guard.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 79 | dead | `return None` at the end of `dangerous`; falling off returns None. | Delete line 79. |
| 90 | caught | Timeout: `i` never advances. | None. |
| 91-92 | **gap-high** | `_judge([])` reaches `args[i]` → `IndexError`. `hooks._git_guard` catches it and **allows** (fail open), and the crash ends the scan, so a later destructive command in the same Bash call passes: `echo git; git push --force`, or any path ending in `/git` (`cd ~/src/git && git push --force`, since `_is_git` takes the last path part). | `test_guard.py::test_a_bare_git_word_does_not_end_the_scan`: `dangerous("echo git; git push --force") == "git push --force"` and `dangerous("cd ~/src/git && git reset --hard") == "git reset --hard"`. |
| 118 | dead | `return None` at the end of `_judge`. | Delete line 118. |
| 173 | dead | `return False` at the end of `_climbs_above_drive`; both callers (190, 191) only test truthiness, and None is falsy. | Delete line 173. |
| 193 | dead | `target = native` on win32: for a relative target `native == target`, because 181 already rejected backslashes and `_GIT_BASH_DRIVE` only rewrites `/`-rooted paths, which are absolute after the rewrite and return at 190. | Delete line 193. |
| 195-196 | **gap-high** | `_place(None, "/abs")` returns None, so `git -C /abs/repo commit` only places the repo when `here` is known. With `here` unknown (`cd $X && git -C /srv/code/work commit`, no `cwd` in the hook input) a work account is refused "can't tell which repo" for an absolute `-C` it could judge. Wrong refusal (fails closed). | `test_guard_repos.py::test_an_absolute_dash_c_places_the_repo_from_an_unknown_folder`: `account_block("cd $X && git -C {work} commit -m x", None, …)` → `can_write` asked for `work`, reason None. |
| 196 | **gap-high** | Same as 195-196. | Same test. |
| 201-202 | **gap-high** | A bare `cd` (home) with a known `here` reaches `_place(here, None)` → `"$" in None` `TypeError` → `account_block` crashes → BLOCK. Every Bash call holding a bare `cd` segment (`cd && ls`) is refused for a work account. Wrong refusal (fails closed). | `test_guard_repos.py::test_a_bare_cd_goes_home`: `account_block("cd && git status", str(work), …) is None`. |
| 203-204 | **gap-high** | `cd -` is placed at `<here>/-` instead of unknown. `cd {personal} && cd {work} && cd - && git commit -m x` is judged in `work/-` (inside `work`, writable) while git runs in `personal`: a bypass. | `test_guard_repos.py::test_cd_dash_leaves_the_repo_unknown`: that command → reason contains `can't tell which repo`. |
| 204 | **gap-high** | Same as 203-204. | Same test. |
| 232-233 | **gap-high** | `env -C <dir> git commit` keeps `here` at the hook's cwd: `env -C {personal} git commit -m x` started in a writable repo is judged as that repo. Bypass; the module docstring lists `env -C` as unplaceable and no test covers it. | `test_guard_repos.py::test_env_chdir_leaves_the_repo_unknown`: add `"env -C {code}/JAT git commit -am x"` and `"env --chdir={code}/JAT git push"` to `test_a_repo_the_guard_cant_follow_blocks_commit_and_push`. |
| 234 | **gap-high** | `after_git` is never reset per segment. First segment: `UnboundLocalError` on a `cd` word → fail-closed BLOCK (why `(cd …); git push` still passes its test). Later segments inherit a stale `True`: `git status; (cd {personal} && git commit -m x)` from a writable cwd leaves `here` at cwd, so the commit in `personal` is allowed. Bypass. | `test_guard_repos.py::test_a_subshell_cd_after_a_git_command_is_unknown`: that command → `can't tell which repo`. |
| 240 | **gap-high** | `after_git` stays False, so a `cd` word that is git's argument (`git commit -m "cd docs" && git push`) marks the repo unknown and the push is refused. Wrong refusal (fails closed). | `test_guard_repos.py::test_cd_inside_a_git_message_keeps_the_repo`: that command from `work` → None. |
| 245 | dead | `return None` at the end of `account_block`. | Delete line 245. |
| 277 | caught | Timeout. | None. |
| 278-279 | **gap-high** | `_git_block([])` → `IndexError` → BLOCK for a work account on any command whose last word in a segment is `git` or a path ending in `/git` (`which git`, `brew upgrade git`, `cd ~/src/git && ls`). Wrong refusal (fails closed). | `test_guard_repos.py::test_a_bare_git_word_is_not_refused`: `account_block("which git", str(work), …) is None`. |

Tally: dead 5 (79, 118, 173, 193, 245) / gap-high 10 (91-92, 195-196, 196, 201-202, 203-204, 204, 232-233, 234, 240, 278-279) / gap-low 0 / equivalent 0 / caught 2 (90, 277). Of the gap-highs, 91-92, 203-204, 204, 232-233 and 234 fail open (bypass); the rest fail closed (wrong refusal).

## erudition/denyrules.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 71-72 | **gap-high** | Without the `.git` check, `git -C <folder> remote get-url origin` answers for a parent repo or for the folder itself when it is a bare repo (`proj.git` has no `.git`). A plain folder under a `projects_root` that sits inside a repo (a home folder under git) takes the parent's origin, so `repo_zone` judges it by the wrong remote and its deny rules change. | `test_denyrules.py::test_a_folder_without_git_has_no_origin_even_inside_a_repo`: `git init` + `remote add origin …` on the parent of `Code/`, plain `Code/notes/` → `origin_of(...) is None`; and a bare `Code/x.git` → None. |
| 72 | **gap-high** | Same as 71-72. | Same test. |
| 77-78 | **gap-high** | `repo_folders(None)` → `None.iterdir()`. `regenerate` calls `survey(table.projects_root(host))` (221) for any host whose approved lock has no `projects_root` (the case doctor warns about at 625) or whose root doesn't exist: `refresh` raises, so no work account on that host gets even the vault's `Read`/`Edit` rules. `doctor.account_identity` (507) crashes too. | `test_denyrules.py::test_a_host_without_projects_root_still_denies_the_vault`: lock without this host's `projects_root` → `refresh(...)` writes `_rules(world.vault)`. |
| 96 | **gap-high** | A manifest that won't load leaves `manifest` unbound: 98's `UnboundLocalError` is swallowed, then 102 raises it uncaught. `live_hints` runs in `fingerprint`, so every `refresh` raises while `machines.toml` is broken: newly approved rules and new personal repos never get deny rules. (By design the rules come from the lock, so a broken live manifest should not stop them.) | `test_denyrules.py::test_a_broken_manifest_still_regenerates_from_the_lock`: write invalid TOML to `machines.toml` after approve → `refresh` adds the rules. |
| 100 | **gap-high** | A note interface that fails to load (A24: a broken access table now raises out of `load_interface`) leaves `interface` unbound → `UnboundLocalError` at 101: same effect as 96. | `test_denyrules.py::test_a_broken_interface_still_regenerates`: break the interface file → `refresh` adds the rules and `notes == DEFAULT_PROJECTS_NOTES`. |
| 131-132 | dead | With `root is None`, `survey(None)` is `[]` (77-78) and every caller that passes `repos` passes `survey(table.projects_root(host))` for the same table and host (176-177, 221), also `[]`: the loop adds nothing and `dict.fromkeys` of the two vault rules is the same list. Costs one extra `live_hints` read. Valid only while 77-78 stays. | Delete lines 131-132. |
| 132 | dead | Same as 131-132. | Same. |
| 166-167 | gap-low | A `settings.json` or record that is valid JSON but not an object (`[]`) gets `.get` → `AttributeError`, which `regenerate` doesn't catch (it catches `DenyRulesError`): the run stops and the accounts after it in sorted order get no update, against the docstring's "the others still get their rules". | `test_denyrules.py::test_a_settings_file_that_is_a_list_skips_only_that_account`: two work accounts, first one's `settings.json` = `[]` → stderr names it, the second gets its rules. |
| 188-189 | **gap-high** | Deleting it changes behaviour, for the better: the fingerprint omits the vault path, so after the vault moves the short-circuit returns `[]` and the new vault is never denied (reproduced, see the top of this file). On unchanged inputs it is a performance skip (no `deny_rules`, no record rewrite). Keep the short-circuit; fix the fingerprint. | `test_denyrules.py::test_a_moved_vault_gets_its_rules`: refresh, copy the vault elsewhere, refresh from the copy → `Read(<new vault>/**)` in the deny list. Fails today. |
| 189 | **gap-high** | Same as 188-189. | Same test. |
| 215-216 | **gap-high** | `account_config_dir(table, "personal", host)` defaults to `~/.claude` (access.py:289-290), so the personal account gets `Read`/`Edit` denied on its own vault and on the work repos it doesn't hold a grant to. | `test_denyrules.py::test_the_personal_account_gets_no_rules`: after `refresh`, `~/.claude/settings.json` (the fixture home) has no `permissions.deny` and no `deny-personal.json` record exists. |
| 216 | **gap-high** | Same as 215-216. | Same test. |
| 220-221 | equivalent | `regenerate_account` surveys itself when `repos is None` (176-177): one `git remote get-url` per folder per account instead of once. Same rules. | None (performance only). |
| 221 | equivalent | Same as 220-221. | None. |

Tally: dead 2 (131-132, 132) / gap-high 9 (71-72, 72, 77-78, 96, 100, 188-189, 189, 215-216, 216) / gap-low 1 / equivalent 2.

## Totals (rows)

| module | dead | gap-high | gap-low | equivalent | caught |
|---|---|---|---|---|---|
| doctor | 3 | 0 | 33 | 0 | 0 |
| gate | 0 | 3 | 2 | 0 | 0 |
| git_utils | 2 | 0 | 11 | 1 | 2 |
| gitsource | 2 (one deletion) | 0 | 4 | 0 | 0 |
| guard | 5 | 10 | 0 | 0 | 2 |
| denyrules | 2 | 9 | 1 | 2 | 0 |
