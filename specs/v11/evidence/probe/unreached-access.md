# Unreached statements: access group

Branch `v11/unreached-access` from c779cc5. Modules `erudition/access_cli.py`, `erudition/access.py`,
`erudition/denyrules.py`, `erudition/refusals.py`, `erudition/suggest.py`. Inputs
`specs/v11/evidence/probe/unreached/<module>.tsv` (lines at 4936cc1); the "base" column is the same statement at
c779cc5.

Gap branches merged between 4936cc1 and c779cc5 already pinned many rows. I re-measured at c779cc5 with coverage's
subprocess patch (Python 3.11, macOS) over the access, scope, prescan, suggest, refusals, denyrules and lock tests, and
named the pinning test with per-test contexts (in-process) or by the message it asserts (subprocess). Those rows are
"pinned at base".

Every bite below was run by `scratchpad/acc/bite.py`: replace the statement with `pass` (or drop the exception from
its `except` where `pass` would fall through to the same `None`), run the named test, restore. Every mutation compiles;
every one made its test fail.

## access_cli.py

| lines (4936cc1 → base) | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 105 → 104-105 | gap-high | a broken note interface makes `_interface` None; export/purge then refuse | `test_access_cli.py::test_export_into_the_vault_refuses` (export with an unparseable `System/note-interface.toml`: exit 1, exact refusal, nothing written). Bite: drop the `except` → InterfaceError text instead, fails |
| 119 → 118-119 | gap-low | a row inside a multi-line array of arrays (`  [1, 2]`) matches the header regex but is no TOML key | `test_zone_grant_and_revoke_edit_only_the_account_table` (an `[extra]` table with `matrix = [\n  [1, 2]\n]` survives grant/revoke). Bite: NameError, fails |
| 162 → 162 | gap-high | `zone grant` on an account table holding a TOML date: the table can't be rewritten | `test_zone_grant_with_an_unknown_action_changes_nothing`: exit 1, `can't write datetime.date(2024, 1, 1) to the manifest`, manifest unchanged. Bite fails |
| 185 → 184-185 | gap-high | `zone add` on a manifest that isn't TOML | same test: exit 1, `Can't read System/machines.toml: …`, file unchanged. Bite fails |
| 226-229 → 226-229 | dead | `if original is None` in `_write_manifest`'s restore: with no manifest the written text holds only tables `set_table` built from `""` (`[access]`, `[zones.*]`, `[accounts.*]`); `_checked_table` already ran `load_access` on that exact text, and `load_manifest`'s other checks (`hosts`, `automation`, legacy keys) read keys the text doesn't have | deleted: now `if original is not None:` restore |
| 227 → 227 | dead | same (`path.unlink()`) | deleted |
| 229 → 229 | pinned at base | restore of the old manifest | `test_zone_grant_with_an_unknown_action_changes_nothing` ("Nothing changed, manifest restored") |
| 230 → 230 | pinned at base | same | same |
| 246 → 246 | gap-high | `access show personal` | `test_show_lists_zones_lock_and_the_path_decision` asserts the "Zones: every zone …" line. Bite fails |
| 309 → 309 | pinned at base | projects_root diff line | `test_approve_with_nothing_changed_says_so` |
| 370 → 370 | external | `write_lock` refusing after `_require_personal` passed needs the lock to change between the two reads (another process); user-visible refusal | monkeypatch `access.write_lock` to raise in `test_approve_calls_regenerate_once_with_the_lock_hash`: exact "Refused: … (current account: tuncarp)", no lock, no deny-rule regeneration. Bite fails |
| 371 → 371 | external | same | same |
| 417 → 416-417 | gap-high | a link in a zone to a file outside the vault (`relative_to` raises ValueError) must not be exported | `test_export_skips_a_link_out_of_the_zone` adds a link to `tmp/outside.md`: not copied, its text absent. Bite: `pass` reuses a stale path and exports it, fails |
| 434 → 434 | pinned at base | phone candidate that isn't a phone | `test_prescan.py::test_the_shared_notes_repo_names_and_account_ids_are_not_personal_terms` |
| 442 → 442 | pinned at base | file over 1 MB not read | same test (context) |
| 445 → 444-445 | external | `stat`/`read_bytes` failing (permission, file gone mid-scan); result is an unscanned file, no message | left: a test would fake an OS failure to assert the absence of hits. Noted for ticket 12 as a possible mask: an unreadable file in a zone about to be shared is silently not scanned |
| 447 → 447 | pinned at base | binary file not scanned | same prescan test (context) |
| 490, 491 → 490, 491 | pinned at base | repo that isn't a git repository | `test_prescan.py::test_a_missing_repo_is_reported_not_skipped` |
| 562 → (gone) | dead (deleted at base) | the unknown-zone guard in `_accepted_text` | removed by a9c88f2 |
| 613 → 611 | pinned at base | "No suggestions for …" | `test_suggest.py::test_access_suggest_without_a_terminal_lists_and_exits_0` |
| 625 → 623 | pinned at base | zone already exists | `test_zone_grant_with_an_unknown_action_changes_nothing` |
| 646 → 644 | gap-high | `zone grant personal …` | `test_zone_grant_with_an_unknown_action_changes_nothing`: exit 1, exact text, manifest unchanged. Bite fails |
| 648 → 646 | gap-high | unknown account | same. Bite fails |
| 670 → 668 | gap-high | unknown zone | same. Bite fails |
| 706 → 704 | gap-high | `zone revoke` with no grant: exit 0, "nothing changed" | same. Bite fails (`None.get`) |
| 724 → 721-722 | gap-high | `scope add` without `Templates/Project.md` writes the minimal note | `test_scope_add_writes_tables_that_validate` removes the template and asserts the note's bytes. Bite fails |
| 814 → 811-812 | external | reading a `.md` fails (permission) while listing `touched_by` | left: needs a faked OS failure; the note is then neither exported as touched nor purged, with no message |
| 822 → 819-820 | external | `Path.resolve()` raising OSError for the export target | left: needs a faked OS failure; `False` lets the next check (`exists`/`mkdir`) report |
| 828 → 826 | gap-high | export/purge refuse without a note interface | `test_export_into_the_vault_refuses` (exact text). Bite fails |
| 846 → 844 | pinned at base | unknown zone on export | `test_export_into_the_vault_refuses` |
| 897-900 → 895-898 (`try`/`except ValueError`) | dead | git's `%aI` is strict ISO 8601, which `datetime.fromisoformat` reads on 3.11+; no other text reaches `stamps` | deleted (the `try`, `except ValueError: pass`) |
| 898 → 896 | gap-high | purge's cut-off date from the commit that added the lock | `test_purge_reports_and_changes_nothing`: vault made a git repo with `GIT_AUTHOR_DATE=2020-01-02…`, report says "before 2020-01-02: 0". Bite fails |
| 906 → 903-904 | gap-high | no git history and no lock | same test, lock removed: "before the first approval (no lock found): 0". Bite (OSError not caught) fails |
| 913 → 911 | external | `_drop_name` on a note whose frontmatter vanished between the report and the write (the confirm prompt sits between them) | left: race only; `_touched` already required frontmatter with `touched_by` |
| 920 → 918 | pinned at base | block-list `touched_by` | `test_purge_apply_removes_the_tags_and_keeps_every_note` |
| 924 → 922 | external | same race, or a `touched_by` key the line regex can't see (an NBSP-indented key) | left: the note is left as is |
| 934 → 932 | pinned at base | purge personal | `test_purge_reports_and_changes_nothing` |
| 976 → 974 | gap-high | purge `--apply` answered "n" at a terminal | `test_purge_apply_without_a_terminal_exits_2`, in-process with a tty and `ask` → "n": exact "Not purged; nothing changed.", tree unchanged. Bite fails |

## access.py

| lines (4936cc1 → base) | verdict | why / evidence | test or deletion |
|---|---|---|---|
| 196 → 194 | platform (Python 3.13) | from 3.13 `resolve()` returns a link loop unresolved instead of raising | reached by `test_access.py::test_a_symlink_loop_is_refused_not_raised` on CI's 3.13 legs. Bite on 3.13: fails; on 3.11: passes (`bite313.py`) |
| 278 → 273 | gap-high | a project note that isn't UTF-8 is no project, so nothing logs to it | `test_account_view_folders_and_projects` writes `Tuncarp.md` with `\xff`: `projects() == []`. Bite fails |
| 287 → 282 | pinned at base | unknown account → None | `test_account_config_dir_per_host` |
| 339 → 332 | external | `ssh -G` exiting non-zero | left: a failing ssh prints no `hostname` line either, so the alias resolves to None both ways |
| 387 → 379-380 | gap-low | a repo path that is a link loop (3.11 raises RuntimeError) | one line in `test_a_symlink_loop_is_refused_not_raised`: `repo_zone(…, loop, None, elsewhere) is None` on both versions. Bite (3.11) fails |
| 529, 540, 543 → 522, 533, 536 | pinned at base | grant validation messages | `test_invalid_access_raises_naming_the_entry` |
| 558 → 551 | gap-low | a `[hosts]` entry that isn't a table | left: `load_manifest` crashes on it first (bug below); only a hand-edited lock reaches the skip, and pinning that would encode the inconsistency |
| 621 → 614 | pinned at base | | `test_invalid_top_level_raises` |
| 633, 639, 645 → 626, 632, 638 | pinned at base | | `test_invalid_access_raises_naming_the_entry` |
| 676 → 669 | pinned at base | `.git` stripped from a remotes prefix | `test_folder_name_claim_beats_remote_claim` |
| 774 → 764-765 | windows | `_folder_key` raising ValueError: on Windows `ntpath.normcase` calls `_winapi.LCMapStringEx`, which refuses an embedded NUL on 3.11 (`ntpath.abspath` catches its own ValueError; read from the stdlib source). POSIX never raises here | reached on Windows CI by `test_access_lock.py::test_a_nul_byte_path_is_never_inside_and_never_crashes` (`same_folder(tmp/"a\x00b", tmp)`). Not run here |
| 786 → 776-777 | gap-low | `inside()` on a link loop: 3.11 raises (→ False), 3.13 resolves to the loop itself (→ True) | left: no single assertion holds on both CI versions, and a transcript path is never a loop |
| 873 → 861-862 | external | the lock read refused by the OS (Windows sharing violation); `transient=True` makes `LockCache` retry | `test_a_transient_read_failure_is_retried_not_cached` now also runs the real `load_lock` with `Path.read_text` raising PermissionError for the lock: `LockProblem("unreadable", …, transient=True)`. Bite fails |
| 875 → 863-864 | gap-high | a lock that isn't UTF-8 | new `("binary", "unreadable")` case of `test_each_lock_problem_fails_closed_with_the_one_refusal_text`. Bite fails |
| 891 → 880 | pinned at base | | `test_each_lock_problem_…[unversioned]` |
| 1011 → 999-1000 | dead | `approval_line`'s `except ManifestError` around `manifest.access`: every caller passes a `load_manifest` result; `load_manifest` evaluates (and caches) `.access` whenever `[access]`/`[accounts]`/`[zones]` exist, and without them `load_access` returns the personal-only table before any check that could raise | deleted. `oracle.py strings` shows exactly its two string pieces gone |
| 1057 → 1046 | pinned at base | | `test_account_view_folders_and_projects` |
| 1069 → 1058 | gap-low | `projects()` with no project notes | left: the early return is equivalent (the walk then yields `[]`); no test can tell them apart |
| 1094 → 1082-1083 | external | an unreadable note's H1 for the personal-term list | left: needs a faked OS failure; falls back to the file name, no message |

## denyrules.py, refusals.py, suggest.py

| lines (4936cc1 → base) | verdict | why / evidence | test or deletion |
|---|---|---|---|
| denyrules 78 → 78 | pinned at base | | `test_rules_come_from_the_lock_when_the_live_hints_or_the_root_are_missing[host]` |
| denyrules 167 → 168 | pinned at base | | `test_one_unreadable_settings_file_does_not_stop_the_others[[]]` |
| refusals 91 → 89 | pinned at base | | `test_bootstrap_scope.py::test_doctor_scope_reports_refusals` |
| refusals 95 → 92-93 | gap-low | a log line that is JSON but has no valid `ts` | two lines in `test_refusals.py::test_unreadable_lines_are_skipped`: `summary(...)[0] == 2`. Bite (stale `when` counted) fails |
| suggest 165 → 163 | pinned at base | | `test_suggest.py::test_a_frontmatter_property_link_counts` |
| suggest 192 → 189-190 | external | a zone note unreadable between the file listing and the read | left: needs a faked OS failure; its links are then not offered, no message |

## Counts (68 rows)

| verdict | rows |
|---|---|
| gap-high, pinned here | 16 |
| gap-low, pinned here | 3 |
| external, pinned with a monkeypatch | 3 |
| external, left | 8 |
| gap-low, left | 3 |
| dead, deleted here | 4 (access_cli 226-229, 227, 897-900; access 1011) |
| dead, already deleted at base | 1 |
| platform (Windows 1, Python 3.13 1), reached on CI | 2 |
| pinned at base by earlier gap work | 28 |

New test functions: none. Extended: `test_access_cli.py` (`test_approve_calls_regenerate_once_with_the_lock_hash`,
`test_show_lists_zones_lock_and_the_path_decision`, `test_scope_add_writes_tables_that_validate`,
`test_export_into_the_vault_refuses`, `test_purge_reports_and_changes_nothing`,
`test_purge_apply_without_a_terminal_exits_2`, `test_zone_grant_and_revoke_edit_only_the_account_table`,
`test_zone_grant_with_an_unknown_action_changes_nothing`, `test_export_skips_a_link_out_of_the_zone`), `test_access.py`
(`test_account_view_folders_and_projects`, `test_a_symlink_loop_is_refused_not_raised`), `test_access_lock.py` (one
parametrize case, `test_a_transient_read_failure_is_retried_not_cached`), `test_refusals.py`
(`test_unreadable_lines_are_skipped`). No existing assertion changed.

## Bug found (outside this group)

`erudition/manifest.py` `load_manifest`: `hosts={key: dict(values) …}` raises an uncaught `TypeError: 'int' object is
not iterable` for a `[hosts]` entry that isn't a table (`[hosts]\nbox = 1`), so every command crashes instead of
reporting a ManifestError. Pre-existing (same line at 5a35ca2). Not fixed: manifest.py is not in this group.

## Gates

```
env -u CLAUDE_CONFIG_DIR uv run pytest -q          1960 passed, 8 skipped, 1 deselected in 378.20s
uv run ruff check erudition tests scripts specs/v11  No issues found
uv run mypy erudition                              Success: no issues found in 35 source files
oracle.py check                                    oracle: identical
oracle.py strings (diff against the same command at c779cc5):
  > -1	'): fix System/machines.toml, then '
  > -1	'access table unreadable ('
  both pieces of the dead approval_line message deleted above
measure.py --files (code lines, tokens)            access_cli.py 894 / 8463 (raw 1075 → 1070)
                                                   access.py 823 / 7543 (raw 1130 → 1126)
                                                   denyrules 156, refusals 71, suggest 175: unchanged
```
