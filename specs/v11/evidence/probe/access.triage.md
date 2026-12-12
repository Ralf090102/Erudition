# Triage: surviving statement deletions, group "access"

Modules `erudition/access.py` and `erudition/access_cli.py`, HEAD 440a32d.

Method. Each row was read against its callers. On top of that, every survivor was re-run here against the tests
that run erudition in a subprocess, which coverage could not attribute (four scratch copies of the repo, same
`pass` substitution as `specs/v11/delete_probe.py`):

- `access_cli.py`: tests/test_access_cli.py, test_scope_cli.py, test_prescan.py, test_suggest.py,
  test_claude_md_refresh.py, test_readme_examples.py.
- `access.py`: test_access_cli.py, test_scope_cli.py, test_canary.py, test_canary_v6.py, test_server_scope.py,
  test_digest_hooks.py, test_doctor.py, test_doctor_json.py, test_doctor_brief.py, test_bootstrap_scope.py,
  test_concurrency_accounts.py, test_portable_hooks.py, test_claude_md_refresh.py, test_upgrade.py, test_git_sync.py.

A row those runs kill is "equivalent-ish: pinned by <subprocess test>". All 97 `access_cli.py` rows were rerun.
The `access.py` rerun was stopped partway (about 6 minutes a row): rows 161-162, 162, 167, 195-196, 213-214, 214,
237-238, 238, 239, 265, 286-287 and 289-290 were rerun and all survived; every later `access.py` row keeps the
probe's verdict plus the reading below, so a subprocess test could still pin one of them. No rerun disagreed with
the probe's "survived" (the probe's stale-.pyc bug didn't change any of these rows). The one probe "timeout"
(access_cli 144) was killed outright in the rerun. Behaviour claims marked "(run)" were
checked by loading `access.py` with the statement turned into `pass` and calling it on the input named.
The probe ran on Python 3.11; CI also runs 3.13 (and Windows), which matters for 195-196 and 780-781.

## erudition/access.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 161-162 | equivalent-ish | `allowed` can't change: with `first` refused, 166-167 returns `first`, 169-170 returns a refusal, 171 returns `first`, and 164-165 refuses. Only the `rule` text differs for a refused path that is also a link ("… (through a link)" or "link leads outside the vault" instead of the first rule), as seen in the refusal log and `access show --path`, plus one `resolve()` per refusal. | delete if the refusal-log rule for linked paths doesn't matter; otherwise keep |
| 162 | equivalent-ish | Same as 161-162. | as above |
| 166-167 | dead | With `resolved == clean`, 168 calls `_judge` on the same arguments as 160 (a pure function of the table and path), so `second == first` and 171 returns `first`. Saves one `_judge` call. | delete 166-167 |
| 167 | dead | Same as 166-167. | delete with 166 |
| 195-196 | equivalent-ish | On 3.11 a link loop makes `resolve()` raise RuntimeError (caught at 198), so the probe couldn't see it. On 3.13 `resolve()` returns the loop unresolved and only this check refuses it: with 195-196 deleted on a 3.13 copy, tests/test_access.py::test_a_symlink_loop_is_refused_not_raised fails (run). Pinned by the 3.13 CI leg. | none; keep |
| 199 | dead | `return None` as the last statement of the function; falling off the end returns None too. No code shrinks (the except body still needs a statement). | spelling only |
| 213-214 | dead | No caller passes the personal account: `decide_log` is called only from server.py:690/785/812 with `view.account`, and an `AccountView` is never built for personal (`run_as` returns None for personal, access.py:988-989; server.py:86-87, digest.py:403-408). `decide` keeps its own personal branch (155). | delete 213-214 (or keep as a guard on a public function) |
| 214 | dead | Same as 213-214. | delete with 213 |
| 237-238 | gap-low | Empty and `/` are dead (no stem is empty or holds `/`, line 240). A backslash isn't: on POSIX a project folder named `a\b` has stem `a\b`, and `decide` (via `normalise`, 121) then judges `01-Projects/a/b/a/b.md`, a different path and possibly another zone. | test_access.py::test_project_note_rejects_a_backslash_name (skip on Windows): folder `01-Projects/a\b/a\b.md`; assert `project_note(…, "a\\b") is None` |
| 238 | gap-low | Same as 237-238. | same test |
| 239 | dead | Every caller passes a Path: `decide_log` from server.py (`VAULT_PATH`) and `repo_zone` from denyrules.py:109/135 and digest.py:219 (vault: Path). | delete 239 |
| 265 | gap-low | Without it, dot folders are walked (`.trash`, `.obsidian`, `.git`) and order is unsorted. Input: `01-Projects/Acme/Acme.md` (granted zone) plus `.trash/Acme.md`: `project_note` gives None and `decide_log` refuses Acme (run). Also slower on `.git`. | test_access.py::test_a_dot_folder_copy_does_not_block_a_project_name: assert `decide_log(table, "a", "Acme", vault).allowed` |
| 286-287 | gap-low | An account not in the table crashes with AttributeError instead of returning None (run). Current callers pass IDs from the same table, except `bootstrap.scope_claude_md_path`, which re-reads the lock: a lock that drops the account between the two reads crashes `approve`'s CLAUDE.md refresh. | test_access.py::test_account_config_dir_of_an_unknown_account_is_none |
| 289-290 | gap-high | The personal account's folder then defaults to None, so `_validate` (594-606) no longer sees `~/.claude` as taken. Input: `[hosts.h] account_config_dir = { work = "~/.claude" }`: today refused ("share the config folder"); deleted, it loads, and with CLAUDE_CONFIG_DIR=~/.claude `current_account` names `work` (run). Deny rules and the work CLAUDE.md would then be written into the personal folder. | test_access.py::test_a_host_override_onto_the_personal_folder_is_refused: assert ManifestError |
| 290 | gap-high | Same as 289-290. | same test |
| 311-312 | dead | An empty string has no `://` and fails the regex at 318, which needs at least one host character, so 319-320 returns None. | delete 311-312 |
| 312 | dead | Same as 311-312. | delete with 311 |
| 349 | dead | Last statement of the function; falling off the end returns None. | delete 349 |
| 371 | dead | Last statement; implicit None. | delete 371 |
| 424 | dead | Last statement; implicit None. | delete 424 |
| 456 | gap-low | Unknown non-table keys under `[accounts]` (a typo like `skill = […]`) are then accepted silently instead of refused. | test_access.py::test_an_unknown_accounts_default_is_refused: `[accounts] skill = ["x"]` raises ManifestError |
| 528-529 | gap-low | `grants = 5` raises TypeError instead of ManifestError (run); `doctor`, hooks and the server expect ManifestError. A table (`grants = {}`) is accepted as no grants. | test_access.py::test_grants_that_are_not_a_list_are_a_manifest_error |
| 535-536 | equivalent-ish | Still refused: `personal` is never a zone ID (zone IDs are `<kind>/<name>`, 470-472), so 537-538 raises "unknown zone 'personal'" (run). Message only. | delete if the message doesn't matter |
| 536 | equivalent-ish | Same as 535-536. | as above |
| 539-540 | gap-low | Two grants on one zone are then merged last-wins without a word: `[{read},{write}]` loads as write only (run). | test_access.py::test_two_grants_on_one_zone_are_refused |
| 542-543 | gap-low | A missing `allow` crashes with TypeError (run); `allow = []` loads as a grant with no actions. | test_access.py::test_a_grant_needs_a_non_empty_allow_list: both inputs raise ManifestError |
| 557-558 | gap-low | The manifest path never sees a non-table host section (`load_manifest` runs `dict(values)` first, manifest.py:127), but `parse_lock` does: a lock with `[hosts] h = 1` raises AttributeError out of `load_lock` (run) instead of a LockProblem (today hash_mismatch). | test_access_lock.py::test_a_lock_with_a_non_table_host_is_a_lock_problem |
| 589-593 | gap-high | Input: `[accounts.personal] config_dir = "/elsewhere"` and `[accounts.work] config_dir = "~/.claude"`: today refused; deleted, it loads (run), since the shared-folder check compares against `/elsewhere`. The work account then owns `~/.claude`: deny rules and the work CLAUDE.md are written there, and CLAUDE_CONFIG_DIR=~/.claude identifies as work. | test_access.py::test_a_non_personal_account_on_the_default_folder_is_refused: assert ManifestError |
| 590-593 | gap-high | Same as 589-593. | same test |
| 591-593 | gap-high | Same as 589-593. | same test |
| 598-599 | gap-low | Two non-personal accounts without `config_dir` both map to the folder "None" and the manifest is refused: "accounts.a and accounts.b share the config folder None" (run). A valid manifest wrongly refused; `scope add` always sets config_dir, so only hand-written manifests hit it. | test_access.py::test_two_accounts_without_config_dir_load |
| 599 | gap-low | Same as 598-599. | same test |
| 620-621 | gap-low | Non-table values crash instead of ManifestError: `access = 2` gives TypeError (run), `zones = []` AttributeError. | test_access.py::test_a_non_table_access_is_a_manifest_error |
| 632-633 | gap-low | `config_dir = 5` gives AttributeError; `config_dir = ""` loads as an empty string (run). | test_access.py::test_an_empty_config_dir_is_refused |
| 638-639 | gap-low | `skills = "abc"` loads as skills `a`, `b`, `c` (run); empty names pass. | test_access.py::test_skills_must_be_a_list |
| 644-645 | gap-high | `deny = "Private"` loads as deny prefixes `P`,`r`,`i`,`v`,`a`,`t`,`e` (run): `Private/` is not denied, and the account can read it if a grant covers it. A string `notes` likewise claims single-letter paths. | test_access.py::test_a_string_deny_is_refused: assert ManifestError |
| 652-653 | gap-low | A non-string entry (`deny = [5]`) gives AttributeError instead of ManifestError (run). Empty and blank strings are still refused at 660-661. | test_access.py::test_a_non_string_deny_entry_is_a_manifest_error |
| 653 | gap-low | Same as 652-653. | same test |
| 675-676 | gap-low | `remotes = ["github.com/acme/repo.git"]` keeps `.git` (run), while `normalise_remote` strips it from the origin (323-324), so the prefix never matches and the repo is unjudged (None) instead of in the zone. | test_access.py::test_a_remote_prefix_ending_in_dot_git_matches: `repo_zone` gives the zone |
| 766-767 | dead | Differs only when both paths hold a NUL and are spelled the same (run: then True). No caller has a NUL on both sides: the env-var side can't hold NUL (hooks.py:188, access.py:963, bootstrap.py:608), and upgrade.py:490 compares `sys.prefix` paths. A single NUL makes `samefile` raise ValueError and the keys differ. tests/test_access_lock.py:170 pins the one-sided case. | delete 766-767 |
| 767 | dead | Same as 766-767 (falls through to `samefile`, same results). | delete with 766 |
| 780-781 | equivalent-ish | On POSIX `resolve()` raises ValueError on a NUL on 3.11, 3.13, 3.14 and 3.15 (run), caught at 785. Windows `resolve()` wasn't checked here; tests/test_access_lock.py:169 (NUL transcript path) runs in the Windows CI leg and would catch a difference there. | delete if Windows CI stays green |
| 781 | equivalent-ish | Same as 780-781. | as above |
| 860 | dead | No caller uses the return value: access_cli.py:368 and scripts/make_snapshot.py:422 both ignore it. | delete 860 (and make the return type None) |
| 881-882 | equivalent-ish | Every conflict-marker line (`<<<<<<< x`, `=======`, `>>>>>>> x`) is invalid TOML, so 884-886 returns `LockProblem("unreadable", …)` anyway (run): same kind, other detail text. | delete if the "git conflict markers" detail isn't wanted |
| 882 | equivalent-ish | Same as 881-882. | as above |
| 890-891 | gap-low | A lock with no top-level `schema` (or `schema = 1`) whose sha256 matches is then accepted instead of "unreadable" (run). Writing a lock takes the personal account (HARD_DENY), so this is a check on hand-edited or old locks. | test_access_lock.py::test_a_lock_without_schema_is_unreadable |
| 952 | gap-high | Without the sort, personal is tried first. Input: a work account whose config folder is inside `~/.claude` (`~/.claude/work`); its transcript is then inside the personal folder too, and `current_account` returns personal instead of work (run): the work session gets the personal account's full access. | test_access_lock.py::test_a_work_folder_nested_in_the_personal_one_names_work: assert `current_account(vault, "<home>/.claude/work/projects/x.jsonl", lock=table).id == "work"` |
| 1004 | gap-low | A personal-only vault (no `[access]`, no lock) then shows "access.lock missing: run erudition access approve" in `doctor` and at personal session start (run). | test_access_lock.py::test_approval_line_is_none_for_a_personal_only_vault |
| 1014 | dead | Last statement; implicit None. | delete 1014 |
| 1056-1057 | gap-low | A folder argument that leaves the vault (`../x`) then crashes `covers_folder` with AttributeError (run) instead of "outside", so `list_notes`/`search_notes` in a scoped session raise instead of returning a logged refusal. | test_access.py::test_covers_folder_outside_the_vault_is_outside |
| 1058-1059 | gap-high | A readable subfolder of a granted zone is then "outside" (`W/Sub` with zone notes `W`: inside, outside after deletion; run), and server.py:153 refuses `list_notes`/`search_notes` on it. Wrong refusal. | test_access.py::test_covers_folder_inside_a_readable_zone: assert `view.covers_folder("W/Sub") == "inside"` |
| 1059 | gap-high | Same as 1058-1059. | same test |
| 1068-1069 | dead | With no candidates the comprehension at 1074-1080 is empty anyway; only the vault walk is saved. | delete 1068-1069 (one vault walk more for an account with no projects) |
| 1071-1072 | gap-high | Without `by_stem`, `projects()` drops the cross-zone name check. Input: `01-Projects/Acme/Acme.md` in the account's zone and a personal `02-Areas/Acme.md`: `projects()` gives `['Acme']` and `project_named("acme")` gives `Acme` (today `[]`, None; run). `recent_log` (server.py:810-814), pending (server.py:762, pending.py:152) and the digest then show Log lines tagged `[[Acme]]` that may be about the personal note: the leak v5's collision rule blocks. | test_access.py::test_projects_leaves_out_a_name_another_zone_holds: assert `view.projects() == []` |
| 1072 | gap-high | Same as 1071-1072. | same test |

Tally, access.py (56 rows): dead 16; gap-high 11 (289-290, 290, 589-593, 590-593, 591-593, 644-645, 952,
1058-1059, 1059, 1071-1072, 1072); gap-low 20; equivalent-ish 9 (195-196 is pinned only on the 3.13 CI leg;
780-781 rests on the Windows CI leg).

## erudition/access_cli.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 142-144 | gap-low | Without the trim, `set_table` replacing `[accounts.x]` swallows the blank and `# comment` rows that sit above the next header, against the module docstring ("keep every other row byte for byte"). Input: `[accounts.a]…\n\n# zones below\n[zones."x"]`, then `zone grant a …`. | test_access_cli.py::test_zone_grant_keeps_the_comment_above_the_next_table: the comment row is still in the manifest after `zone grant` |
| 143-144 | gap-low | Same as 142-144 (the loop is the whole effect). | same test |
| 144 | equivalent-ish | Probe: timeout (infinite loop). Subprocess run: killed by test_access_cli.py::test_approve_prints_one_line_per_change. | none |
| 156-157 | equivalent-ish | Pinned by test_readme_examples.py::test_every_access_command_runs_as_shown (subprocess). | none |
| 186-189 | equivalent-ish | Pinned by test_access_cli.py::test_a_command_on_a_0_6_x_manifest_is_refused_and_changes_nothing (subprocess). | none |
| 187 | equivalent-ish | Same test as 186-189. | none |
| 218 | gap-low | Without the pre-check an invalid table is written, then `load_manifest` (224) refuses it and the old file is restored: the result is the same, but the message changes ("Nothing changed, manifest restored" instead of "Nothing changed:") and a crash between 222 and 229 leaves an invalid manifest on disk (crash safety). | test_access_cli.py::test_zone_grant_on_an_invalid_result_never_writes_the_manifest: patch `dailynote.write_atomic` to count calls; assert 0 calls when the new table is invalid |
| 223-230 | gap-low | The post-write check only differs from 218 when a non-access section is invalid (`load_manifest` parses `[automation]` etc., `table_of` does not). Input: manifest with a bad `[automation]` value, then `zone add`: today refused and restored; deleted, the change is written and reported as done. | test_access_cli.py::test_zone_add_on_a_manifest_load_manifest_refuses_restores_it: bad `[automation]`, `zone add shared/x`, assert exit 1 and manifest bytes unchanged |
| 224 | gap-low | Same as 223-230. | same test |
| 242-243 | equivalent-ish | Pinned by test_scope_cli.py::test_show_unknown_account_fails (subprocess). | none |
| 264-267 | equivalent-ish | Pinned by test_access_cli.py::test_show_lists_zones_lock_and_the_path_decision. | none |
| 265 | equivalent-ish | Pinned by test_access_cli.py::test_show_without_a_lock_says_nothing_is_approved. | none |
| 267 | equivalent-ish | Pinned by test_show_lists_zones_lock_and_the_path_decision. | none |
| 269 | equivalent-ish | Pinned by test_show_lists_zones_lock_and_the_path_decision. | none |
| 270 | equivalent-ish | Pinned by test_access_cli.py::test_show_counts_refusals_by_rule_and_path. | none |
| 271-272 | equivalent-ish | Pinned by test_show_counts_refusals_by_rule_and_path. | none |
| 272 | equivalent-ish | Pinned by test_show_counts_refusals_by_rule_and_path. | none |
| 273-277 | equivalent-ish | Pinned by test_show_lists_zones_lock_and_the_path_decision. | none |
| 293-294 | gap-low | `None` then prints as `None` instead of `none` in the approve diff (a projects_root, config_dir or claude_md that appears or goes). | test_access_cli.py::test_approve_diff_shows_none_for_an_added_claude_md: add `claude_md` to an approved account; assert `~ claude_md tuncarp none -> …` in stdout |
| 294 | gap-low | Same as 293-294. | same test |
| 297-298 | gap-low | `host_config_dirs` then prints as a Python dict repr (`{'h': '~/x'}`) instead of `h=~/x`. | test_access_cli.py::test_approve_diff_shows_a_host_config_dir_as_key_value: add `[hosts.h] account_config_dir.tuncarp`; assert `host_config_dirs tuncarp none -> h=` |
| 298 | gap-low | Same as 297-298. | same test |
| 299 | gap-low | Every string value then prints as `None`: the diff the user approves reads `~ config_dir tuncarp None -> None`, so a changed config folder can't be seen before approving. | test_access_cli.py::test_approve_diff_names_the_old_and_new_config_dir: change config_dir; assert `~ config_dir tuncarp ~/.claude-a -> ~/.claude-b` |
| 306-309 | gap-high | With no `~ projects_root` line, a change to only `[hosts.<h>] projects_root` gives `diff_lines` = [] and `approve` (343-347) answers "already approved; nothing changed" without writing the lock: the change can never be approved, repo zones keep the old root, and `approval_line` reports "access table changed" forever. Wrong refusal of an access change. | test_access_cli.py::test_approve_writes_a_projects_root_change: approve, edit only projects_root, approve --yes; assert `~ projects_root` in stdout and the lock's canonical equals the live table |
| 308-309 | gap-high | Same as 306-309. | same test |
| 313-315 | equivalent-ish | Pinned by test_access_cli.py::test_approve_prints_removed_zones_grants_and_accounts_in_order. | none |
| 316-317 | equivalent-ish | Pinned by test_approve_prints_one_line_per_change. | none |
| 317 | equivalent-ish | Same. | none |
| 324-327 | equivalent-ish | Pinned by test_approve_prints_one_line_per_change. | none |
| 326-327 | equivalent-ish | Same. | none |
| 391-392 | gap-low | Personal is harmless either way (`approved_scope` refuses personal, bootstrap.py:666, so nothing is rendered). An account whose config folder is not on this host is no longer skipped, and `missing_scope_template` (400) then prints "CLAUDE.md: x has no template at …" for an account this machine doesn't hold. | test_claude_md_refresh.py::test_approve_says_nothing_about_an_account_not_on_this_host: account with a missing claude_md template and no folder here; assert no "CLAUDE.md:" line |
| 392 | gap-low | Same as 391-392. | same test |
| 433-434 | gap-low | Every phone-regex match becomes a hit, including 7+ digit runs with no separator (IDs, version strings): more false hits in `zone add shared/…` / `zone grant` prescans, which then ask or need `--yes`. | test_prescan.py::test_a_bare_digit_run_is_no_phone_hit: note containing `12345678`; assert no `phone` hit |
| 441-442 | gap-low | Files over 1 MB get read and scanned (memory, time, and hits that are skipped today). | test_prescan.py::test_a_file_over_a_megabyte_is_not_scanned: 1.1 MB file holding an email; assert no hit for it |
| 446-447 | gap-low | Binary files (NUL in the first 8 KiB) get decoded with replacement and scanned: false email/phone/term hits from binaries. | test_prescan.py::test_a_binary_file_is_not_scanned: file `b"\x00" + b"a@b.com"`; assert no email hit |
| 489-491 | gap-low | A zone repo folder that isn't a git repository crashes the prescan (`None.split`, AttributeError, traceback) instead of the hit "not a git repository; not scanned". | test_prescan.py::test_a_repo_folder_without_git_is_reported_not_scanned: assert that hit line |
| 561-562 | dead | `raw` is always a dict: the offer's `source_zone` comes from `suggest.classify` on the table `_checked_table(text)` built from the same `text` (572/597), and `load_access` only accepts a zone that is a TOML table (access.py:478 via `_table`). | delete 561-562 |
| 563 | gap-low | A zone written inline or with dotted keys gets a second `[zones."x"]` header appended; the TOML is then invalid and `_checked_table` at 597 (outside the try at 592-596) aborts the whole command with "Nothing changed: …" instead of printing "not applied" and offering the rest. Interactive path only. | test_suggest.py::test_an_inline_zone_offer_is_skipped_and_the_rest_offered (fake `ask` answering y, isatty patched): assert "not applied" in output and later offers still asked |
| 574-575 | gap-low | "Links not offered:" and its report lines disappear from `approve`, `zone grant` and `access suggest` output. | test_suggest.py::test_suggest_prints_links_not_offered: a link to a never-grantable path; assert "Links not offered:" in stdout |
| 575 | gap-low | Same. | same test |
| 586 | gap-low | Interactive only: the user is asked "N hit(s) in X. Share it anyway?" without seeing the hits. | test_suggest.py::test_a_personal_offer_prints_its_hits_before_asking: patched tty and `ask`; assert the hit line precedes the question |
| 596 | gap-low | Interactive only: an offer that fails to apply is counted as accepted (598), so `suggest` says "Accepted 1" and `approve` rewrites the manifest and tells the user the lock wasn't written. | test_suggest.py::test_an_offer_that_fails_to_apply_is_not_counted |
| 605 | gap-high | `access suggest` then runs in a non-personal account: it prints link targets in personal zones ("Links not offered", the offer list) to a work session, and with a terminal can write the manifest. | test_access_cli.py::test_suggest_refuses_a_non_personal_account: run with CLAUDE_CONFIG_DIR = the tuncarp folder after approve; assert exit 1, "only the personal account", manifest unchanged |
| 608-610 | equivalent-ish | Pinned by test_suggest.py::test_access_suggest_refuses_anything_but_a_shared_zone (subprocess). | none |
| 612-613 | gap-low | Output only: "No suggestions for X." becomes "No suggestion accepted; nothing changed." | test_suggest.py::test_suggest_with_nothing_to_offer_says_so: assert "No suggestions for" |
| 622 | gap-high | `zone add` then runs in a non-personal account: it edits `System/machines.toml`, and for a `shared/…` zone the prescan prints hits made of personal note titles to that session. | test_access_cli.py::test_zone_add_refuses_a_non_personal_account: CLAUDE_CONFIG_DIR = tuncarp folder; assert exit 1 and manifest bytes unchanged |
| 624-625 | gap-high | `zone add` on an existing zone replaces its whole table (`set_table`): the old label, notes, repos and remotes are lost and the command reports success. Data loss in the manifest. | test_access_cli.py::test_zone_add_an_existing_zone_refuses: `zone add shared/kioku --notes X`; assert exit 1, "already exists", manifest unchanged |
| 636-637 | equivalent-ish | Pinned by test_access_cli.py::test_zone_grant_with_an_unknown_action_changes_nothing. | none |
| 645-646 | equivalent-ish | Still refused, other wording: an `[accounts.personal]` table gets grants that `load_access` rejects (access.py:503-508) via `_checked_table`, or with no such table 647-648 says "Unknown account". | delete only with a message change; or keep for the clearer message |
| 647-648 | equivalent-ish | Still refused: with no `[accounts.<id>]` header `_require_plain` (658) raises before `dict(raw)`; only the message changes. | as above |
| 668 | equivalent-ish | `_with_grant` at 672 calls `_account_raw` again through `_grant` (687) before anything is written; only the error order changes (an unknown zone or bad actions are reported before an unknown account). | delete 668 if the error order doesn't matter |
| 669-670 | equivalent-ish | Still refused: the grant on an unknown zone fails `_checked_table` in `_write_shared` (504, access.py:537-538) before any write; the message changes to "Nothing changed: accounts.x.grants: unknown zone". | delete only with a message change |
| 678-679 | gap-low | `zone grant … read` with no offer accepted then rewrites the same manifest and prints "Accepted 0 suggestion(s)." before the result line. | test_access_cli.py::test_zone_grant_read_without_suggestions_prints_only_the_grant: assert stdout starts with "Granted" |
| 679 | gap-low | Same. | same test |
| 688 | gap-low | An account table with no `grants` key (hand-written) crashes `zone grant`/`revoke` with KeyError at 689. | test_access_cli.py::test_zone_grant_to_an_account_without_grants: `[accounts.x] config_dir = …` only; `zone grant x shared/kioku read`; assert exit 0 and the grant written |
| 801-802 | equivalent-ish | Pinned by test_access_cli.py::test_export_takes_the_zone_its_log_and_notes_the_account_touched. | none |
| 802 | equivalent-ish | Same. | none |
| 819-822 | equivalent-ish | Pinned by test_access_cli.py::test_export_into_the_vault_refuses. | none |
| 820 | equivalent-ish | Same. | none |
| 827-828 | gap-low | Export into a vault with no note interface copies the files, then crashes in `read_log_lines` (traceback, partial export left behind) instead of refusing first. | test_access_cli.py::test_export_without_an_interface_refuses_before_copying: no `[notes] interface`; assert exit 1 and `out` not created |
| 845-846 | gap-low | Unknown zone: KeyError traceback at 847 instead of "Unknown zone … Known zones: …". | test_access_cli.py::test_export_an_unknown_zone_lists_the_known_ones |
| 848 | gap-low | A quoted `~/out` (no shell expansion) becomes a literal `~` folder under the cwd. | test_access_cli.py::test_export_expands_a_tilde: run with `"~/exp"` as an argv element and HOME set; assert files under HOME/exp |
| 849-850 | equivalent-ish | Pinned by test_access_cli.py::test_export_into_the_vault_refuses. | none |
| 851-852 | equivalent-ish | Pinned by test_scope_cli.py::test_export_into_a_non_empty_folder_refuses. | none |
| 857-860 | equivalent-ish | Pinned by test_export_takes_the_zone_its_log_and_notes_the_account_touched. | none |
| 858-860 | equivalent-ish | Same. | none |
| 861 | gap-low | Redundant when anything is copied (864 makes the parents), but a zone with no files crashes at 872 (`Log.md` into a folder that doesn't exist, FileNotFoundError). | test_access_cli.py::test_export_of_an_empty_zone_writes_log_and_readme: zone whose notes folder is empty; assert exit 0 and `Log.md` exists |
| 862-865 | equivalent-ish | Pinned by test_export_takes_the_zone_its_log_and_notes_the_account_touched. | none |
| 865 | equivalent-ish | Same. | none |
| 870-871 | equivalent-ish | Pinned by test_scope_cli.py::test_export_with_no_log_lines. | none |
| 882 | equivalent-ish | Pinned by test_export_takes_the_zone_its_log_and_notes_the_account_touched. | none |
| 883 | gap-low | The command then prints `None` instead of "Exported X to …: N file(s), …" (exit 0 either way). | test_access_cli.py::test_export_prints_its_summary: assert "Exported professional/" in stdout |
| 896-900 | gap-low | The first-commit date is replaced by the current lock's `approved_at`, which moves with every re-approval: purge's "Untagged Log lines … before <date>" count and date grow. | test_access_cli.py::test_purge_dates_untagged_lines_from_the_first_lock_commit: commit the lock, re-approve later; assert the reported date is the first commit's |
| 901-906 | equivalent-ish | Pinned by test_access_cli.py::test_purge_reports_and_changes_nothing. | none |
| 904 | equivalent-ish | Same. | none |
| 912-913 | dead | `_drop_name` is only called (990) on notes where `_touched_names` found the account, which needs `parse_frontmatter` to see frontmatter, and that requires `lines[0].strip() == "---"` (lint.py:127): the same condition as 912, so the early return never fires. | delete 912-913 |
| 915-923 | equivalent-ish | Pinned by test_access_cli.py::test_purge_apply_removes_the_tags_and_keeps_every_note. | none |
| 916-917 | equivalent-ish | Same. | none |
| 917 | equivalent-ish | Same. | none |
| 919-920 | gap-low | A block-list `touched_by:\n  - a\n  - b` keeps its item rows after the rewritten line, so the account stays in `touched_by` (parse_frontmatter appends the leftovers) while purge reports it dropped. Erudition writes the inline form; the block form is hand-written (server.py:276-284 reads both). | test_access_cli.py::test_purge_apply_drops_the_account_from_a_block_list: assert `_touched_names` no longer has it |
| 922 | equivalent-ish | Pinned by test_purge_apply_removes_the_tags_and_keeps_every_note. | none |
| 923 | equivalent-ish | Same. | none |
| 932 | gap-high | `purge` then runs in a non-personal account, and `--apply --yes` needs no terminal: a work session can delete Log lines and rewrite notes' frontmatter. The report also lists the notes it touched, personal zone included. | test_access_cli.py::test_purge_refuses_a_non_personal_account: CLAUDE_CONFIG_DIR = tuncarp folder, `purge tuncarp --apply --yes`; assert exit 1 and the Daily notes unchanged |
| 933-934 | gap-low | `purge personal` then reports (and with `--apply` removes) lines tagged `(personal)` instead of refusing. Personal lines are normally untagged, so it's mostly a wording change. | test_access_cli.py::test_purge_personal_refuses: assert exit 1 and "nothing to purge" |
| 953-956 | equivalent-ish | Pinned by test_purge_reports_and_changes_nothing. | none |
| 955-956 | equivalent-ish | Same. | none |
| 956 | equivalent-ish | Same. | none |
| 971-973 | equivalent-ish | Pinned by test_purge_reports_and_changes_nothing. | none |
| 974 | gap-low | With `--apply`, the report is not printed before the confirm question. | test_access_cli.py::test_purge_apply_prints_the_report: assert "Purge report for" in stdout |
| 987-990 | equivalent-ish | Pinned by test_purge_apply_removes_the_tags_and_keeps_every_note. | none |
| 988 | equivalent-ish | Same. | none |
| 989 | equivalent-ish | Same. | none |
| 990 | equivalent-ish | Same. | none |
| 991 | gap-low | Prints `None` instead of the "Purged X: removed N Log line(s)…" summary. | test_access_cli.py::test_purge_apply_prints_what_it_did: assert "Purged tuncarp" |
| 1042-1043 | equivalent-ish | Pinned by test_access_cli.py::test_approve_without_a_terminal_exits_2_and_writes_nothing. | none |
| 1047 | equivalent-ish | Pinned by test_approve_prints_one_line_per_change. | none |
| 1075 | equivalent-ish | Pinned by test_approve_without_a_terminal_exits_2_and_writes_nothing. | none |

Tally, access_cli.py (97 rows): dead 2; gap-high 6 (306-309, 308-309, 605, 622, 624-625, 932); gap-low 35;
equivalent-ish 54 (50 pinned by subprocess tests the probe couldn't see; 4 are changes to refusal wording or
error order).
