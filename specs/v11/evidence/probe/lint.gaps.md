# Gaps: lint group (lint)

Branch `v11/gaps-lint` from 9a62a4a (`erudition/lint.py` there is identical to 440a32d, the probe's line numbers).
Triage: `lint.triage.md`. Bite runs: each row's statement replaced by `pass` in `erudition/lint.py`, then
`pytest -q tests/test_lint.py`, then the file restored; every listed run failed exactly the named test (1 failed,
50 passed) and passes on the real code.

## Rows

| lines | final state |
|---|---|
| 127-128 | pinned by `test_frontmatter_subset` (`parse_frontmatter("# T\nkey: v\n---\nbody") == ({}, 0)`); bite: 1 failed |
| 128 | pinned by `test_frontmatter_subset` (same assertion); bite: 1 failed |
| 133 | pinned by `test_frontmatter_subset` (`parse_frontmatter("---\n  x: 1\nstatus\nlinks:\n  - https://x\n---")[0] == {"links": ["https://x"]}`); bite: 1 failed (UnboundLocalError) |
| 139-140 | pinned by `test_frontmatter_subset` (same assertion); bite: 1 failed (KeyError) |
| 145 | pinned by `test_frontmatter_subset` (same assertion); bite: 1 failed |
| 147-148 | pinned by `test_frontmatter_subset` (same assertion); bite: 1 failed |
| 167 | deleted: every `parse_note` caller already hands over text without `\r\n` (`scan_vault` and `suggest` read with `Path.read_text`, universal newlines; `hooks._project_note` replaces it first). Checked: a CRLF file through `scan_vault` gives `\n`-only text, the same headings and frontmatter. |
| 175 | pinned by `test_log_lines` (a `~~~` fenced block in `## Log`; findings list unchanged); bite: 1 failed |
| 223-224 | pinned by `test_l7_link_forms` (`[[/01-Projects/Alpha/Alpha]]`, `[[./01-Projects/Alpha/Alpha]]`); bite: 1 failed |
| 225-226 | left (gap-low): differs only when the vault holds a file named exactly `.md` and a link's target is empty after stripping (`[[/]]`); pinning it needs such a file in a fixture for no realistic case. |
| 226 | left (gap-low): same as 225-226. |
| 238 | left (equivalent): `None` vs `[]` is invisible to both callers; `mypy erudition` fails on the mutant (missing return). |
| 279 | pinned by `test_l13_project_folder_without_its_note` (`lint.child_folders(scan, "01-Projects/", depth=1) == ["Alpha", "Legacy"]`, the unstripped value `render.build_model` passes); bite: 1 failed |
| 290 | pinned by `test_archive_exempt_and_rendered_files_produce_nothing` (interface with `archive = "04-Archive/"` still lints nothing in the archive); bite: 1 failed |
| 344 | pinned by `test_l7_link_forms` (`[[Missing Note]]` twice, one L7); bite: 1 failed |
| 398-399 | pinned by `test_l11_threads` (a one-line 4200-byte threads file gets no L3); bite: 1 failed |
| 399 | pinned by `test_l11_threads` (same); bite: 1 failed |
| 631-633 | pinned by `test_cli_with_a_broken_interface_exits_2` (`--vault <missing>` → exit 2, `Not a folder` on stderr); bite: 1 failed |

Counts: 14 pinned, 1 deleted, 3 left (2 gap-low, 1 equivalent), 0 bugs.

Tests: 7 existing tests in `tests/test_lint.py` extended (assertions or list entries; no existing assertion changed),
no new test functions.

## Noted for ticket 12

`hooks._project_note` (hooks.py:734) still replaces `\r\n` after `Path.read_text`, which already did it; same
redundancy as lint 167, outside this group's files.

## Gates

- `env -u CLAUDE_CONFIG_DIR uv run pytest -q`: `1892 passed, 8 skipped, 1 deselected in 491.04s`
- `uv run ruff check erudition tests`: `No issues found`
- `uv run mypy erudition`: `Success: no issues found in 35 source files`
- `env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check`: `oracle: identical`
- `uv run python specs/v11/oracle.py strings`: `431 gone or fewer, 339 new or more`, byte-identical to its output with
  9a62a4a's `lint.py` (the lines are earlier v11 work; this branch adds or removes none: the `"\r\n"` literal is
  still used in other modules)
- `uv run python specs/v11/measure.py --files`: `erudition/lint.py` code 481 → 480, tokens 5013 → 5003
