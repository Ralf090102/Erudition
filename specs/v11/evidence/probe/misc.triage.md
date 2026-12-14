# Probe triage: misc (installed, interface, launch)

Survivors from `specs/v11/evidence/probe/{installed,interface,launch}.survivors.tsv` (clean rerun), line numbers at c1a7094.
Current behaviour of the installed.py rows was checked by rendering a scratch home (hidden dir, plain file, SKILL.md
without frontmatter, description after the frontmatter, a non-table MCP server, v1-shaped and non-dict plugin installs).

## erudition/installed.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 80-81 | gap-low | Without it a dot-folder in `~/.claude/skills` (e.g. `.git` when the skills folder is a repo) renders as a skill row. | `test_render_installed.py::test_vault_public_and_broken_skills`: add `skills/.hidden/SKILL.md`; assert `.hidden` not in the section. |
| 84 | dead | A broken link reaches 84 only when `not entry.exists()` (line 82); `Path.is_dir()` follows the link and is False for a missing target, so line 85 `if not entry.is_dir(): continue` skips it the same way (also a broken Windows junction: `is_dir` stats the target). | Delete line 84. |
| 85-86 | gap-low | Without it a plain file in the skills folder (`notes.txt`) gets a row `\| notes.txt \| public \| – \|` (`_description` on `notes.txt/SKILL.md` hits OSError and returns ""). | Same test: add a file `skills/notes.txt`; assert no `notes.txt` row. |
| 100-101 | gap-low | A SKILL.md with no frontmatter but a body line `description: in body` would render "in body"; today "–". | `test_block_scalar_and_long_descriptions`: add a skill `nofm` without frontmatter; assert row `\| nofm \| public \| – \|`. |
| 103-104 | gap-low | Frontmatter without a description, body line `description: after` would render "after"; today "–". | Same test: skill `late` with `---\nname: late\n---\ndescription: after`; assert `\| late \| public \| – \|`. |
| 131-132 | gap-low | `mcpServers: {"junk": "x"}` makes `spec.get` raise AttributeError: Installed.md is not rendered (SessionStart warns). Today the entry is skipped. | `test_every_section_from_a_fixture_home`: add `"junk": "x"` to mcpServers; assert `junk` not in the MCP section. |
| 162 | gap-low | A v1-shaped install (`{"old@m": {"version": "0.9", "scope": "user"}}`) would iterate the dict's keys and render two `\| old@m \| – \| – \|` rows instead of `\| old@m \| 0.9 \| user \|`. | Same test: add the v1 entry; assert its row. |
| 164 | gap-low | A non-dict install (`"odd@m": ["x"]`) makes `install.get` raise AttributeError (no Installed.md). Today `\| odd@m \| – \| – \|`. | Same test: add it; assert its row. |
| 215 | gap-low | Without `proc.kill()` a hung `--version` is left running after "timed out" is returned (one stray process per SessionStart per hung CLI). Output text identical. | `test_a_hanging_version_is_cut_at_the_timeout`: fake CLI writes its pid; after the call assert the pid is gone (POSIX: `os.kill(pid, 0)` raises). |
| 216-219, 217 | equivalent-ish | The reap after kill: without it the killed child is a zombie until Popen's `_active` cleanup or GC; output and timing unchanged (the timeout test still passes). Resource only. | None. |

Tally: dead 1, gap-high 0, gap-low 8, equivalent 1 (rows 216-219 and 217 counted once).

## erudition/interface.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 141-142 | gap-low | Every lint caller filters exempt paths first (`lint.is_linted` at lint.py:316, 401), but `render._action_line` (render.py:397) calls `note_type` for memory notes, which `size_kind` classifies before `is_linted`. So an exempt path matched by a location gets a type: only visible in CURRENT's "spill" hint for an exempt `Memory/` note declared `type: project` under a `**` location. Public method contract ("None when the path is exempt") is otherwise only pinned for paths no location matches (fixture exempt folders don't overlap locations). | `test_interface.py::test_is_exempt_covers_the_folder_itself`: `dataclasses.replace(interface, exempt=("03-Resources/",)).type_for("03-Resources/Top.md") is None`. |
| 167 | dead | `return None` in the `except` is the last statement of `daily_date`: replaced by `pass`, the function falls off the end and returns None. | No shrink possible: the `except` needs a body; `contextlib.suppress` would save one line at the cost of an import. Leave. |
| 195 | gap-low | `[types]\nproject = 1` would raise AttributeError (`spec.get`), which `load_interface` does not wrap: lint exits with a traceback instead of `⚠️ Note interface …: types.project must be a table` (exit 2); the MCP server's `_vault_interface` catches only InterfaceError. | `test_wrong_shapes_raise_one_line_error_with_path`: parametrize case `("[types]\nproject = 1\n", "types.project must be a table")`. |
| 206 | gap-low | `[tiers]\nnote = 1`: without it the TypeError from `1["ideal"]` is still wrapped, but the message says "'int' object is not subscriptable" instead of naming `tiers.note`. | Same test: case `("[tiers]\nnote = 1\n", "tiers.note must be a table")`. |
| 280-281 | gap-low | A `{folder}` segment matched at the top level (location `"**/{folder}.md"`, path `top.md`) would call `re.sub` with `parent=None`: TypeError, lint crashes. Today None. | `test_folder_names_with_glob_characters_match_literally`: add location `"**/{folder}.md"`; assert `type_for("top.md") is None`. |

Tally: dead 1, gap-high 0, gap-low 4, equivalent 0.

## erudition/launch.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 47 | gap-low | Without `_trim(log)` `.erudition/digest.log` grows without bound; `test_trim_keeps_last_lines` tests `_trim` directly, nothing checks that launching trims. | `test_review_fixes.py::test_launch_passes_the_vault`: prefill the log with 300 lines; after launch assert 200 lines. |
| 68 | equivalent-ish | `Popen` keeps only the fd, not the file object, so CPython closes `out` when the function returns (refcount); only a ResourceWarning differs. | None. |

Tally: dead 0, gap-high 0, gap-low 1, equivalent 1.

## Totals

dead 2 (installed 84 deletable; interface 167 left, no shrink), gap-high 0, gap-low 13, equivalent 2.
