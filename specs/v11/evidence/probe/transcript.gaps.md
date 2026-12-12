# Probe gaps: transcript group (transcript.py, summarise.py, redact.py)

Branch `v11/gaps-transcript` from 4936cc1 (the task message moved the base from 84f7b7e to 4936cc1). Triage: `transcript.triage.md`. Line numbers refer to 4936cc1.

Bite proof for every pinned row: the row's first line replaced by `pass` and the rest of its lines blanked (line count kept, as the probe did), then only the pinning test run, then the file restored. Script: the session scratchpad's `bite.py`; every row below printed `FAILS (bites)`.

## Final state per row

### erudition/transcript.py

| lines | triage | final state |
|---|---|---|
| 79 | gap-low | pinned by `test_parse_tolerates_odd_records` (`parse(str(path))`); bite: 1 failed |
| 90 | gap-low | pinned by `test_parse_tolerates_odd_records` (bad line after a prompt; prompts listed once); bite: 1 failed |
| 100 | dead | deleted (line 101 returns for every kind outside user/assistant) |
| 109-110 | gap-low | pinned by `test_parse_tolerates_odd_records` (`{"type": "user"}`); bite: 1 failed |
| 120 | gap-low | pinned by `test_parse_tolerates_odd_records` (`final == ""` when a user text block ends the session); bite: 1 failed |
| 121-122 | gap-low | pinned by `test_parse_tolerates_odd_records` (assistant `message: {}`); bite: 1 failed |
| 124-125 | gap-low | pinned by `test_parse_tolerates_odd_records` (assistant block `"x"`); bite: 1 failed |
| 134-135, 135 | gap-low | pinned by `test_parse_tolerates_odd_records` (tool_result + text block adds no prompt); bite: 1 failed each |
| 139-140 | gap-low | pinned by `test_parse_tolerates_odd_records` (user `message: {}`); bite: 1 failed |
| 150-151 | gap-low | pinned by `test_parse_tolerates_odd_records` (`Edit` with `input: "x"`); bite: 1 failed |
| 172-173, 173 | gap-low | pinned by `test_parse_tolerates_odd_records` (user `message: {}`); bite: 1 failed each |
| 187-188 | gap-low | pinned by `test_parse_tolerates_odd_records` (string `Logged to …` result counts); bite: 1 failed |
| 229 | equivalent | left: None is falsy for the one caller; kept for `-> str` |
| 236 | gap-low | pinned by `test_commit_messages` case `-m fix:typo`; bite: 1 failed, 7 passed |
| 240-241, 241 | gap-low | pinned by `test_commit_messages` case `commit -F msg.txt && tag … -m 'Release'` -> `[]`; bite: 1 failed, 9 passed each |
| 250-251 | gap-low | pinned by `test_commit_messages` case `-m"Fix it"`; bite: 1 failed, 8 passed |
| 252 | equivalent | left: as 229 |
| 261-262 | gap-low | pinned by `test_project_for_posix_paths` (`sys.platform` patched to `linux`, cwd `/users/me/github/Widget/app` -> None); bite: 1 failed. A first try with an all-lowercase cwd did not bite (the casefolded folder `widget` still misses the case-sensitive allowlist), so the case differs only above the project folder. |
| 282-283 (both) | gap-low | left: differs only when the digest's own process cwd is a linked worktree under projects_root (`in_projects_root("")` reads `Path("")`); pinning needs a chdir into a built worktree for one assertion, and Claude Code writes `cwd` on every user/assistant record |
| 286-287, 287 | gap-high | pinned by `test_project_for_posix_paths` (vault `/Users/me`, projects_root inside it -> None); bite: 1 failed each |
| 291-292 | gap-high | pinned by `test_project_for_posix_paths` (vault `/Users/me/GitHub/Widget/notes` inside the project -> None); bite: 1 failed |
| 303 | gap-low | pinned by `test_record_for_llm_limits` (`"two\nlines"` -> `- two lines`); bite: 1 failed |
| 316 | gap-low | pinned by `test_record_for_llm_limits` (`User prompts:` header); bite: 1 failed |
| 319 | gap-low | pinned by `test_record_for_llm_limits` (`Files changed:` section); bite: 1 failed |
| 327-329, 328, 329 | gap-low | pinned by `test_record_for_llm_limits` (`Commits:` section with both subjects); bite: 1 failed each |

### erudition/summarise.py

| lines | triage | final state |
|---|---|---|
| 98 | dead | deleted; every caller passes `neutralise` output (one line, whitespace collapsed): summarise.py:163, :200, gitsource.py:261. `cut`'s docstring now says so. |
| 111-112 | equivalent | left: Windows CI pins it through `test_json_reply` (the fake summarizer's exe is a quoted path) |
| 154-155 | gap-low | pinned by `test_fallback_uses_title` case `nowhat` (reply `{"outcome": …}` -> "reply unreadable" fallback; without the check a KeyError escapes `summarise`); bite: 1 failed, 1 passed. The always-true `isinstance(data, dict)` half was then deleted (the match starts with `{` and ends with `}`, so a parse gives a dict). |
| 176 | dead | deleted; every path through `summarise` iterates `deny_terms` once (`fallback` -> `redact`, or `scan` -> `redact`) |
| 210-211 | equivalent | left: a console window on Windows, nothing observable in a test |
| 229-232, 230 | equivalent | left: reaping after the tree kill; the fallback and its reason are the same either way |
| 251-254, 252 | gap-low | left: matters only when the tree kill itself fails; pinning needs `os.killpg` patched to raise and a check that the child is gone (an internal seam for a process-hygiene path) |

### erudition/redact.py

| lines | triage | final state |
|---|---|---|
| 46-47, 47 | gap-low | pinned by `test_benign_text_is_untouched` cases `auth_tokens_model = cl100k_base`, `author_key = jane-doe-2026`; bite: 1 failed, 11 passed each |
| 68-69 | gap-low | pinned by `test_benign_text_is_untouched` case `ticket 12 345 6789`; bite: 1 failed, 13 passed |

No redact.py row lets a secret through (both guards only prevent over-redaction), so the group's only gap-high rows are the two vault rules in `project_for`.

## Counts

- Rows: 44 = pinned 31 (gap-high 3, gap-low 28) + deleted 3 (dead; plus the dead half of summarise 154's condition) + left 10 (equivalent 6: transcript 229, 252, summarise 111-112, 210-211, 229-232, 230; gap-low 4: transcript 282-283, 283, summarise 251-254, 252).
- Bugs: none. Every pinned behaviour was checked against the current code before the assertion was written.

## Tests

- New test function (1): `tests/test_transcript.py::test_parse_tolerates_odd_records` (pins 13 rows: the record-shape guards, the bad-line `continue`, the str path, the user-prompt-is-not-final return, the string log result).
- Extended: `test_commit_messages` (+3 cases), `test_project_for_posix_paths` (+3 assertions, takes `monkeypatch`), `test_record_for_llm_limits` (+4 assertions), `test_summarise.py::test_fallback_uses_title` (+1 case, fake mode `nowhat`), `test_redact.py::test_benign_text_is_untouched` (+3 cases).
- No fake secret was added; the new redact cases are benign strings.

## Gates

- `uv run ruff check erudition tests`: `Ruff: No issues found`.
- `uv run mypy erudition`: `Success: no issues found in 35 source files`.
- `env -u CLAUDE_CONFIG_DIR uv run python specs/v11/oracle.py check`: `oracle: identical`.
- `uv run python specs/v11/oracle.py strings`: output byte-identical before (4936cc1 modules) and after (`diff` -> `[ok] Files are identical`); the deletions removed no string.
- `uv run python specs/v11/measure.py --files` code lines: transcript.py 245 -> 244, summarise.py 204 -> 202, redact.py 97 -> 97.
- Full suite (`env -u CLAUDE_CONFIG_DIR uv run pytest -q`, on 4d6d310): `1900 passed, 8 skipped, 1 deselected in 402.28s`.
