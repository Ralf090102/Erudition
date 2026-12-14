# Probe gaps: misc (installed, interface, launch)

Branch `v11/gaps-misc` from c1a7094 (the task's base; the gap brief's 84f7b7e predates the clean rerun's survivor files).
Triage: `specs/v11/evidence/probe/misc.triage.md` (0 gap-high, so every row below is gap-low, dead or equivalent).

Bite proof: a scratch harness replaced the row's lines with `pass` (same line count, as the probe did), ran the named
tests with `-x`, and restored the file. "CAUGHT" = the test failed on the mutant; every test passes on the real code.

## Rows

### erudition/installed.py (line numbers at c1a7094; bites run before the line-84 deletion)

| lines | final state | bite run |
|---|---|---|
| 80-81 | pinned by `test_render_installed.py::test_vault_public_and_broken_skills` (`.hidden` skill folder not listed) | CAUGHT (1 failed) |
| 84 | deleted: line 85 `if not entry.is_dir(): continue` skips a broken link the same way (`is_dir()` is False when the target is missing) | SURVIVED before deletion, as expected; file green after |
| 85-86 | pinned by the same test (`notes.txt` file not listed) | CAUGHT |
| 100-101 | pinned by `test_block_scalar_and_long_descriptions` (skill `nofm`, no frontmatter, body `description:` ignored: `\| nofm \| public \| – \|`) | CAUGHT |
| 103-104 | pinned by the same test (skill `late`, `description:` after the closing `---` ignored) | CAUGHT |
| 131-132 | pinned by `test_every_section_from_a_fixture_home` (`"junk": "x"` server skipped) | CAUGHT |
| 162 | pinned by the same test (v1-shaped install `old@market` renders `\| old@market \| 0.9 \| user \|`) | CAUGHT |
| 164 | pinned by the same test (non-dict install `odd@market` renders `\| odd@market \| – \| – \|`) | CAUGHT |
| 215 | pinned by `test_a_hanging_version_is_cut_at_the_timeout` (fake CLI writes its pid; after "timed out" `os.kill(pid, 0)` raises ProcessLookupError; POSIX only, since a Windows `.cmd` shim's python grandchild outlives the shim's kill) | CAUGHT |
| 216-219, 217 | triaged equivalent-ish, but pinned by the same assertion: without the reap the killed child stays a zombie, which `os.kill(pid, 0)` still finds | CAUGHT, CAUGHT |

### erudition/interface.py

| lines | final state | bite run |
|---|---|---|
| 141-142 (and 142) | pinned by `test_interface.py::test_is_exempt_covers_the_folder_itself`: an exempt folder a location also maps (`exempt=("03-Resources/",)`, `03-Resources/Top.md`) has no type | CAUGHT, CAUGHT |
| 167 | left (dead): `return None` at the end of `daily_date`'s `except` is what falling off the end returns, but the `except` needs a body; `contextlib.suppress` saves one line for an import and reads worse | n/a |
| 195 | pinned by a `test_wrong_shapes_raise_one_line_error_with_path` case `[types]\nproject = 1` → `types.project must be a table` (mutant raises AttributeError, unwrapped) | CAUGHT |
| 206 | pinned by a case `[tiers]\nnote = 1` → `tiers.note must be a table` (mutant's message is "'int' object is not subscriptable") | CAUGHT |
| 280-281 | pinned by `test_folder_names_with_glob_characters_match_literally`: added location `"**/{folder}.md"`, `type_for("top.md") is None` (mutant: TypeError from `re.sub` with `parent=None`) | CAUGHT |

### erudition/launch.py

| lines | final state | bite run |
|---|---|---|
| 47 | pinned by `test_review_fixes.py::test_launch_passes_the_vault`: a 300-line `digest.log` is 200 lines after the launch | CAUGHT |
| 68 | left (equivalent): `Popen` keeps only the fd, so CPython closes `out` on return; only a ResourceWarning differs | SURVIVED (`-k launch` over test_review_fixes and test_hooks_scope) |

## Counts

Pinned 15 rows (13 gap-low plus the two equivalent-ish reap rows, caught by the same assertion), deleted 1 (installed 84),
left 2 (interface 167 dead without a shrink, launch 68 equivalent), bugs 0.

## Tests

No new test functions. Extended: `test_render_installed.py` (`test_every_section_from_a_fixture_home`,
`test_block_scalar_and_long_descriptions`, `test_vault_public_and_broken_skills`, `test_a_hanging_version_is_cut_at_the_timeout`),
`test_interface.py` (two parametrize cases in `test_wrong_shapes_raise_one_line_error_with_path`, one assertion each in
`test_folder_names_with_glob_characters_match_literally` and `test_is_exempt_covers_the_folder_itself`, `import dataclasses`),
`test_review_fixes.py::test_launch_passes_the_vault`. Existing assertions untouched; one fixture input line in
`test_folder_names_with_glob_characters_match_literally` gained a second location (its two earlier assertions still hold).

## Gates

- `env -u CLAUDE_CONFIG_DIR uv run pytest -q`: `1894 passed, 8 skipped, 1 deselected in 613.55s`
- `uv run ruff check erudition tests`: `No issues found`
- `uv run mypy erudition`: `Success: no issues found in 35 source files`
- `env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check`: `oracle: identical`
- `uv run python specs/v11/oracle.py strings`: `431 gone or fewer, 339 new or more`, all from earlier v11 work against its
  baseline; this branch removes no string literal (the only code change deletes a bare `continue`).
- `uv run python specs/v11/measure.py --files` (code / tokens, c1a7094 → now): installed.py 165/1611 → 164/1610,
  interface.py 189/1814 unchanged, launch.py 40/307 unchanged.
