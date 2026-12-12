# Probe triage: render group (render, suggest, refusals, upgrade)

Survivors from `specs/v11/evidence/probe/<module>.survivors.tsv` (clean rerun). Line numbers refer to 4936cc1
(`erudition/` identical to 440a32d). "timeout" rows hung their tests: counted as caught. Claims marked "(run)"
were checked by loading the module with the statement replaced by `pass` and calling it.

Verdicts: **dead** (no observable change on any input; delete), **gap-high** / **gap-low** (user-visible change
no test pins), **equivalent** (performance, a type-checker requirement, or pinned by a subprocess test coverage
can't see), **caught** (timeout).

## erudition/render.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 195-196 | gap-low | `blocked: [a, b]` (or a list `status`) parses to a list (`parse_frontmatter`, run); without the join the cell reads `['a', 'b']`. | `test_render_dashboard.py::test_blocked_cell_and_empty_values`: a project with `blocked: [vendor, legal]` shows `vendor, legal` in its Blocked cell. |
| 229-230 | gap-low | A relative `repo:` on a host with no `projects_root`: without the `if`, `Path(repo)` is resolved against the cwd, `is_dir()` is False and the project shows `– open` instead of its task count. | `test_render_dashboard.py::test_repo_forms`: `_attach_board(Entry(repo="Plain"), None)` leaves `repo_missing False`, `repo_path None`. |
| 230 | gap-low | Without the `return`, `Path(None) / repo` raises TypeError (run): CURRENT and the Dashboard fail to render. | same assertion as 229-230. |
| 253-254 | gap-low | A board whose last `## ` section has no table (`## Notes` prose): `_board_rows` returns None and the loop iterates None, TypeError escapes `_attach_board` (it catches only OSError/UnicodeDecodeError): the render fails. | `test_render_current.py::test_parse_board_all_done_and_garbage`: `parse_board(BOARD + "## Notes" table-less and non-ticket-table sections) == parse_board(BOARD)`. |
| 257 | equivalent | Runtime no-op (implicit `return None`), but mypy's `[return] Missing return statement` fires for a `-> Board | None` function without it (checked on a scratch file): the mypy gate needs it. | keep |
| 262-263 | gap-low | Same trailing table-less section: `cells` is `[]`, `cells[0]` raises IndexError; a header-only table would give a `Board(open=0)` instead of falling back to the older section. | same assertion as 253-254. |
| 265-266 | gap-low | A later `## ` section holding a non-ticket table: `header.index("ticket")` raises ValueError, the render fails. | same assertion as 253-254 (the added text includes a non-ticket table). |
| 379-380 | gap-low | Without it a Recent line is cut mid-word (`… word15 word…`, run). The existing test asserts only `startswith("word")`, which the stub `word` passes. | `test_render_current.py::test_recent_cuts_long_lines_at_a_word`: the last word before `…` is one of the written words. |
| 380 | gap-low | same as 379-380. | same. |
| 423 | dead | `_write_view`'s return value: its only callers `write_current`/`write_dashboard` return it, and their only callers (`hooks.py:245, 301, 309`) discard it; no test, script or README reads it (grep). | delete; `_write_view`, `write_current`, `write_dashboard` return None. |
| 532-533 | equivalent | With no projects: `read_json` returns `{}` on a missing or bad file, `missing` is empty, nothing is written, `[]` is returned. Only saves reading `.erudition/hotspots.json`. | keep (performance) |
| 533 | equivalent | same. | keep |
| 543 | gap-low | The only signal that a repo's hot-spot lookup raised; without it the Dashboard shows `–` and nobody is told (CLAUDE.md: hook problems go to stderr). | `test_render_dashboard.py::test_hot_spot_failure_renders_a_dash`: stderr holds `erudition: dashboard git lookup failed for <repo>: git broke`. |
| 544 | dead | Last statement of `lookup`'s `except` block; falling off the end returns None. `lookup` is unannotated, so mypy does not check it. | delete |

Tally: dead 2, gap-high 0, gap-low 9, equivalent 3.

## erudition/suggest.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 149-150 | dead | The personal account never has grants: `access.py:503-512` builds it with only `config_dir`/`github` and refuses any other key, `PERSONAL_ACCOUNT` (`access.py:89`) has `grants=()`; the lock goes through the same `load_access`. The loop body below iterates `account.grants`, empty for it. | delete |
| 150 | dead | same. | delete |
| 161-162 | gap-low | A note with no frontmatter: without the check, the first `---` in the body (a horizontal rule) is taken as the frontmatter end and a body line starting `aliases:` before it is blanked, losing its link (run: `"# A\nx\naliases: [[L]]\n---"` loses `[[L]]`). `not rows` itself can never be true (`split` returns at least one item). | `test_suggest.py::test_counted_link_forms`: parametrize case `x\naliases: [[Linked]]\n---\ny` → `Notes/Linked.md` personal. |
| 162 | gap-low | same. | same. |
| 164-165 | gap-high | A note opening with `---` and never closing it: `while i < end` compares int with None, TypeError (run). `access approve` scans before writing the lock (`access_cli.py:353` before `:368`), so one such note in a widened zone makes approve crash and the lock is never written: every non-personal account stays refused. | `test_suggest.py::test_a_frontmatter_property_link_counts`: a note `---\nSee [[Linked]]\n` still yields `Notes/Linked.md` personal. |
| 169 | caught | timeout. | – |
| 170 | gap-low | Without `continue`, the line after every non-`aliases` frontmatter line is blanked (run): `title: x` then `related: "[[L]]"` loses the property link. | `test_suggest.py::test_a_frontmatter_property_link_counts`: frontmatter with a `type:` line before `related: "[[Linked]]"` still counts. |
| 171 | gap-low | Without it an inline `aliases: ["[[Linked]]"]` is kept and counted as a link (run): a false "widens into personal" offer. | `test_suggest.py::test_frontmatter_aliases_are_not_links`: inline form gives `{}`. |
| 175 | gap-low | Without it only the first block-list alias is blanked (the inner loop stops on the line it just blanked); a second item `- "[[Linked]]"` is counted (run). | `test_suggest.py::test_frontmatter_aliases_are_not_links`: two items, the link second, gives `{}`. |
| 222-223 | gap-low | A target in the source zone that a reader's `deny` blocks: without the skip it is reported `denied` (shared zone; the docstring says own-zone targets are skipped). | `test_suggest.py::test_own_zone_and_reachable_targets_are_skipped`: with `deny = ["Shared/Alpha/Other.md"]` on acme, `[[Other]]` still gives `{}`. |
| 223 | gap-low | same. | same. |
| 238 | gap-low | ZoneOffer `sources` stays empty: the prompt's `linked from` line (`access_cli.py:538`) and the `--yes` list (`:528`) lose the source notes. | `test_suggest.py::test_two_targets_in_one_shared_zone_are_one_prompt_unioned_with_a_log_grant`: prompt holds `  linked from Shared/Alpha/Alpha.md`. |

Tally: dead 2, gap-high 1, gap-low 8, caught 1.

## erudition/refusals.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 45 | dead | `vault_lock` is `file_lock(<vault>/.erudition/log.lock)`, and `file_lock` runs `dailynote.ensure_workdir(path.parent)` (`logline.py:444`) on that same `.erudition` folder before the block runs. | delete (and the now unused import) |
| 47 | dead | CPython's `FileIO` seeks to the end when it opens in append mode (`_io/fileio.c`, "explicitly seek to the end of file"), on every platform, so `tell()` already reports the size. | delete |
| 80 | dead | Last statement of the loop body. Deleting it leaves an `except` with no body; `pass` is the same size, so nothing shrinks. | leave |
| 90-91 | gap-low | `summary(vault, a)` would count every account's refusals: `doctor --scope a` and the personal doctor's per-account counts (`doctor.py:392, 402`) and `access show a` mix accounts. | `test_bootstrap_scope.py::test_doctor_scope_reports_refusals`: one refusal recorded for another account; the line still says `2 in the last 7 days`. |
| 98-99 | equivalent | Pinned by `test_access_cli.py::test_show_counts_refusals_by_rule_and_path` (`top paths: …`), which runs `erudition access show` in a subprocess. | keep |
| 99 | equivalent | same. | keep |

Tally: dead 3, gap-high 0, gap-low 1, equivalent 2.

## erudition/upgrade.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 110 | equivalent | Implicit `return None` at runtime; mypy `[return]` needs it for `-> str | None`. | keep |
| 145 | equivalent | same (`_install`). | keep |
| 155 | equivalent | same (`_save_shim`). | keep |
| 169-170 | gap-low | Only the wording changes: `os.rename` onto an existing `.prev` fails by itself on Windows (the child's path) and on POSIX when it is non-empty ("couldn't move … aside; nothing changed"); the POSIX parent discards `.prev` just before (`:682-684`). An empty POSIX `.prev` would be replaced, harmlessly. | `replace_install` with `.prev` present returns `still exists; nothing changed` (needs a new scenario). |
| 182 | equivalent | same as 110 (`restore_failure`, annotated). | keep |
| 247-250 | caught | timeout. | – |
| 251 | equivalent | Without the sleep the Windows child busy-polls for up to `WAIT_SECONDS`: CPU only, same result (tests inject `sleep`). | keep |
| 347 | caught | timeout. | – |
| 450-451 | gap-high | No vault found (`--vault` absent, cwd not a vault, no user config): `load_manifest(None)` raises TypeError (run), so `upgrade --to X` outside a vault crashes with a traceback instead of installing. Wrong refusal of a valid command. | new `test_upgrade.py` test: `upgrade.run(["--to", PIN], host)` from a non-vault cwd installs, runs one doctor without `--vault`, prints `✅ upgrade: … installed`. |
| 455-456 | gap-low | Unreadable manifest without `--to`: the refusal would say "the vault pins no erudition_version" instead of the manifest error. | `test_upgrade.py::test_to_with_an_unreadable_manifest_proceeds_as_no_pin`: without `--to` it refuses with the manifest error. |
| 473 | gap-low | `command` is read only on the failure paths: `uv tool dir` failing raises NameError, a traceback instead of the refusal. | `test_upgrade.py::test_uv_missing_is_refused`: a `uv` whose `tool dir` exits 2 refuses with `` `uv tool dir` failed (<stderr>) ``. |
| 478-479 | gap-low | `uv tool dir` exiting non-zero or printing nothing: the tools dir becomes `Path("")` (the cwd), `.prev`/log paths land in the cwd, and the run ends in a different refusal ("not a uv tool install"). | same as 473. |
| 562-563 | gap-high | No vault: after a good POSIX install `_scoped_accounts(None)` calls `access.load_lock(None)`, TypeError (run): traceback after the install, no doctor, no result line. | the same new no-vault test as 450-451. |
| 568-569 | gap-high | A vault with no approved lock (a personal-only vault): `load_lock` returns a `LockProblem`, `table.accounts` raises AttributeError after the install: the documented success path crashes. | the same new test, parametrized with the lock file removed: one doctor (no `--scope`), `✅ upgrade: … installed`. |
| 703-704 | gap-low | A good install whose `.prev` or `.prev-shim` couldn't be deleted: the `⚠️ upgrade: couldn't delete …` line goes missing. | needs a scenario where deletion fails after the install; none exists. |

Tally: dead 0, gap-high 3, gap-low 5, equivalent 5, caught 2.

## Totals

| module | dead | gap-high | gap-low | equivalent | caught |
|---|---|---|---|---|---|
| render | 2 | 0 | 9 | 3 | 0 |
| suggest | 2 | 1 | 8 | 0 | 1 |
| refusals | 3 | 0 | 1 | 2 | 0 |
| upgrade | 0 | 3 | 5 | 5 | 2 |

Gap-high: `suggest.py:164-165`, `upgrade.py:450-451`, `upgrade.py:562-563`, `upgrade.py:568-569`.
