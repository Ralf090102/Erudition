# Probe triage: transcript group (transcript.py, summarise.py, redact.py)

Survivors from `specs/v11/evidence/probe/<module>.survivors.tsv`; line numbers refer to 4936cc1 (erudition/ identical to 440a32d).
No row in this group was a timeout. Frozen and untouched: `PROMPT`, its sha256 lock (`tests/test_summarise.py::V13_SHA256`), `DEFAULT_SUMMARIZER` (`erudition/manifest.py:45`).

## erudition/transcript.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 79 | gap-low | `parse` is typed `str \| Path`; without `Path(path)` a str argument crashes on `path.stem` (AttributeError). `digest.py:130` passes a Path, so only the documented str form is unpinned. | `test_transcript.py`, new `test_parse_tolerates_odd_records`: `parse(str(path))` returns the session. |
| 90 | gap-low | `continue` after a JSON error: with `pass` the loop falls through with `record` still bound to the previous line, so a bad line after a user prompt takes that prompt twice; a bad first line raises UnboundLocalError (`record` unbound). The fixture's `"{not json"` follows a sidechain record, which `_take` drops, so no test sees it. | Fixture line `"{not json"` before a user prompt; assert `prompts` lists it once. |
| 100 | dead | After the `ai-title` branch, line 101 returns for any `kind` not in `("user", "assistant")`, and `"ai-title"` is not, so the explicit `return` is redundant. | Delete line 100. |
| 109-110 | gap-low | A user/assistant record whose `message` is missing or not a dict: without the guard `message.get` raises AttributeError and the whole transcript fails to parse (module docstring: unknown shapes are ignored). | odd-records test: `{"type": "user"}` line, parse still succeeds. |
| 120 | gap-low | Without the `return` a user record with list content runs the assistant loop: a user `text` block becomes `session.final`. A session whose last record is a user prompt then reports the user's words as the final reply. | odd-records test: session ending in a user text-block prompt has `final == ""`. |
| 121-122 | gap-low | Assistant `content` that is not a list: `None` makes `for block in content` raise TypeError (a str would iterate chars and be skipped). | odd-records test: assistant record with `message: {}`. |
| 124-125 | gap-low | A non-dict block in assistant content: `block.get` raises AttributeError. | odd-records test: assistant content `["x"]`. |
| 134-135 | gap-low | A user list holding a `tool_result` and a `text` block (both rows): without the early `""` the text block becomes a prompt, so tool-result turns count as user prompts and as work. | odd-records test: `[tool_result, text "noise"]` adds no prompt. |
| 139-140 | gap-low | User `content` that is neither list nor str (missing): `re.search` on None raises TypeError. | odd-records test: `{"type": "user", "message": {}}` (also bites 172-173, which runs first). |
| 150-151 | gap-low | `block.get("input") or {}` lets a non-empty non-dict input through; for `Edit` `tool_input.get` raises AttributeError. | odd-records test: `Edit` tool_use with `input: "x"`. |
| 172-173 (both rows) | gap-low | `_log_results` with `content` None iterates None: TypeError (a str iterates chars and is skipped). | Same record as 139-140. |
| 187-188 | gap-low | A `tool_result` whose `content` is a plain string `"Logged to …"`: without the str branch `_result_text` is `""`, so the confirmed log is not counted and the digest drafts a second line for a session that logged itself. Every `test_digest_logged.py` result uses list content. | odd-records test: log call + string result, `logged_projects == ["WidgetApp"]`. |
| 229 | equivalent | Final `return ""`: with `pass` the function returns None, which the only caller (`_heredoc_message(rest) or _argument_message(rest)`, line 207) treats like `""`. Needed for the `-> str` contract (mypy), so not deleted. | none |
| 236 | gap-low | Without `whitespace_split` shlex splits words on punctuation: `-m fix:typo` reads as `fix`. | `test_commit_messages` case `-m fix:typo` -> `["fix:typo"]`. |
| 240-241, 241 | gap-low | Without the stop at a shell operator the words run on into the next command: `commit -F msg.txt && tag -a v1 -m 'Release'` reports `Release` as a commit. | `test_commit_messages` case -> `[]`. |
| 250-251 | gap-low | The attached form `-m"Fix it"` (shlex: `-mFix it`) is read only by this branch; without it no commit is found. | `test_commit_messages` case -> `["Fix it"]`. |
| 252 | equivalent | Same as 229: the last `return ""`, None is falsy for the caller (line 207) and `_first_line` is not reached; kept for the `-> str` type. | none |
| 261-262 | gap-low | Linux keeps case (case-sensitive filesystems). Without the branch Linux casefolds, so `/users/me/github/widget` maps to the `Widget` project of `/Users/me/GitHub`. The probe ran on macOS, where the body never runs; `test_project_for_ignores_case_on_windows_and_mac` is skipped on Linux and asserts the other direction. | `test_project_for_posix_paths`: with `sys.platform` patched to `linux`, a case-changed cwd is None. |
| 282-283 (both rows) | gap-low | Not dead: with cwd `""`, `in_projects_root("")` looks at `Path("")` = the digest's own process cwd; if that is a linked worktree under projects_root the session is attributed to that checkout's project. With a plain cwd the result is None either way (that is the `("", None)` test case, which is why it survived). | Pin needs the test process cwd inside a linked worktree under projects_root; see gaps report. |
| 286-287 (both rows) | gap-high | The vault rule (docstring: "dropped: cwd in the vault"). Survives because line 291 also drops a vault that sits under projects_root. Unpinned case: projects_root inside the vault (vault `/Users/me`, root `/Users/me/GitHub`): without the check, a session in the vault folder tree is summarised and drafted into a project's log. Access rule, so high. | `test_project_for_posix_paths`: vault `/Users/me` -> None. |
| 291-292 | gap-high | Same rule from the other side: a project folder that holds the vault (vault `/Users/me/GitHub/Widget/notes`, cwd `/Users/me/GitHub/Widget/app`) is dropped. The `D:\Code\Notes` cases are caught by 286 first. | `test_project_for_posix_paths`: that vault -> None. |
| 303 | gap-low | `_cut` collapses whitespace: a multi-line prompt, commit or final reply stays one `- ` line in the summariser's record. Without it raw newlines enter the record. | `test_record_for_llm_limits`: prompt `"two\nlines"` -> `"- two lines"` in the record. |
| 316 | gap-low | The `User prompts:` header of the summariser input; no test asserts it. | `test_record_for_llm_limits`: `"\nUser prompts:\n- prompt 0"` in text. |
| 319 | gap-low | The `Files changed:` header; unasserted. | same test: `"Files changed:\n- src/login.py"`. |
| 327-329, 328, 329 | gap-low | The whole `Commits:` section is unasserted: without it the summariser never sees commit subjects, which `PROMPT` relies on as evidence of done work. | same test: `"Commits:\n- Fix login redirect\n- Add login test"`. |

Tally transcript.py (32 tsv rows): dead 1 / gap-high 3 / gap-low 26 / equivalent 2.

## erudition/summarise.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 98 | dead | Every caller passes text `logline.neutralise` already made one line (`neutralise` -> `_one_line` = `" ".join(text.split())`, logline.py:285; its later replacements add no whitespace): `summarise.py:163` (`neutralise(redact(...))`), `:200` (`what, outcome` from `neutralise`, line 194), `gitsource.py:261` (`"latest: " + neutralise(...)`). | Delete line 98; the docstring says the input is one line already. |
| 111-112 | equivalent | Windows only (`shlex.split(posix=False)` keeps the quotes round a quoted exe). Pinned on Windows CI: the `fake` fixture quotes `sys.executable`, so without the strip `shutil.which` fails and `test_summarise.py::test_json_reply` gets a "summarizer not found" fallback. | none |
| 154-155 | gap-low | `isinstance(data, dict)` cannot be false (the regex match starts with `{` and ends with `}`, so a successful `json.loads` gives a dict). The `what` check is live: a reply `{"outcome": "x"}` raises KeyError out of `summarise` instead of a "reply unreadable" fallback. | `test_fallback_uses_title` case: fake mode printing `{"outcome": "x"}` -> reason "unreadable". Simplify the condition to the `what` check. |
| 176 | dead | `deny_terms` is iterated once on every path: each return in `summarise` follows exactly one consumer (`fallback` -> `redact`, or `scan` -> `redact`), so a one-shot iterator gives the same result without the copy. | Delete line 176. |
| 210-211 | equivalent | Windows only: `CREATE_NO_WINDOW` stops a console window flashing open; nothing in a test can observe a window. | none |
| 229-232, 230 | equivalent | After the tree kill, `communicate(timeout=5)` reaps the child and drains its pipes. Without it `TimeoutExpired` is raised at once and the Popen is reaped by GC; the fallback, its reason and the return value are the same. Process hygiene only. | none |
| 251-254, 252 | gap-low | `proc.kill()` is the second try when the tree kill fails (`killpg`/`taskkill` raising). On POSIX the group kill already kills the leader, so it only matters when that fails; then the summarizer is left running after the fallback. | Needs `os.killpg` patched to raise plus a check that the child is gone; see gaps report. |

Tally summarise.py (9 tsv rows): dead 2 / gap-high 0 / gap-low 3 / equivalent 4.

## erudition/redact.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 46-47, 47 | gap-low | The `author`/`tokens` exclusion only matters for a name that also holds a secret word (`auth_tokens_model`, `author_key`): without it those values are redacted. Removing it redacts more, never less, so no secret gets through. | `test_benign_text_is_untouched` cases `auth_tokens_model = cl100k_base`, `author_key = jane-doe-2026`. |
| 68-69 | gap-low | Without the digit-count/date check every phone-regex match is redacted, e.g. the 9-digit `ticket 12 345 6789` and `room (12) 345 678`. Over-redaction only: no secret gets through. | `test_benign_text_is_untouched` case `ticket 12 345 6789`. |

Tally redact.py (3 tsv rows): dead 0 / gap-high 0 / gap-low 3 / equivalent 0.

## Group tally

dead 3 / gap-high 3 / gap-low 32 / equivalent 6 (44 rows). gap-high: transcript.py 286-287 (two rows) and 291-292 (the "session in the vault is dropped" rule, when projects_root sits inside the vault or a project folder holds the vault). No redact.py row lets a secret through.
