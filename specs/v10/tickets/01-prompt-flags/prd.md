# 01 prompt-flags

## Behaviour

1. **Prompt.** `erudition/summarise.py` `PROMPT` becomes the eval's v13 text, byte for byte: the value of `PROMPT` has sha256 `1f1a093eb1f2ffc7dbd9ab139fb40c74ea985ebd5d3ae2d408da144533d69b5f`. The builder reads `~/Evals/digest/prompts/v13.txt` directly (readable from the work account) and puts its whole content between the existing `"""` and `"""`. The file is ASCII with no backslash, no `"""`, no CR and no trailing spaces, and ends `{record}\n` as today's `PROMPT` does, so nothing is escaped or added. Its `{{ }}` are `str.format` escapes, the same as today; the four placeholders `{what}`, `{outcome}`, `{project}`, `{record}` stay. `WHAT_LIMIT` 90 and `OUTCOME_LIMIT` 60 stay. Nothing else in the prompt formatting changes. No eval file is copied into the repo.
2. **Flags.** `erudition/manifest.py` `DEFAULT_SUMMARIZER` becomes `claude -p --model haiku --no-session-persistence --safe-mode --tools=`. `_command`'s behaviour is unchanged, so the argv a default install runs is `<claude> -p --model haiku --no-session-persistence --safe-mode --tools= --output-format text --disallowedTools Bash PowerShell Edit Write Read Glob Grep WebFetch WebSearch NotebookEdit Agent`. A manifest that sets `[automation] summarizer` gets exactly its own string (the opt-out; plan D2).
3. **Shared parsing.** Two public helpers in `summarise.py`, used by both `_command` and doctor:
   - `parse_summarizer(text: str) -> list[str]`: `shlex.split(text, posix=sys.platform != "win32")`, then on Windows strips `"` from each word; raises `ValueError` when the string doesn't parse or is empty.
   - `is_claude(exe: str) -> bool`: `os.path.basename(exe).lower().split(".")[0] == "claude"` (today's rule, moved).
   `_command` keeps returning `None` for both unparsable and not-found, as today.
4. **Doctor.** A new check ID `summarizer` (added to `CHECK_IDS`; schema stays 1), recorded in the personal `erudition doctor` run right after `commands`. A `--scope` run records nothing for it (the CLI binary is the same; the personal run checks it).
   - `[automation]` disabled → no record.
   - `parse_summarizer` raises → `❌ summarizer: can't parse [automation] summarizer → fix [automation] summarizer`.
   - The first word doesn't resolve with `shutil.which` → `❌ summarizer: <word> not found → install Claude Code, or set [automation] summarizer`.
   - It resolves and `is_claude` is false → `✅ summarizer: custom command, not checked`.
   - It is `claude`: run `<claude> --help` through `summarise._run(argv, "", HELP_TIMEOUT_SECONDS, cwd, env)` (a new module constant in `doctor.py`, 15 s; `_run` kills the whole tree on timeout, which a plain `subprocess.run` doesn't do for an npm `claude.cmd`; cwd the summariser's fixed temp folder; env as `check_mcp` builds it, plus `ERU_AUTOMATION=1`).
     - `_run` raises (timeout, `OSError`), the exit code is non-zero, or stdout has no line `Options:` → `⚠️ summarizer: couldn't read claude --help (<reason>)`.
     - Otherwise, each long option in the parsed summarizer (a word starting `--`, compared up to any `=`) is looked up with the multiline regex `^  (?:-\w, |--[\w-]+, )*<opt>(?=[ ,]|$)`: exactly two leading spaces, then any aliases, then the option. (Description lines are indented about 40 spaces, so an option named inside another option's description doesn't count.)
     - All found → `✅ summarizer: <the summarizer string>`.
     - Any of the missing options is one `DEFAULT_SUMMARIZER` passes (`--model`, `--no-session-persistence`, `--safe-mode`, `--tools`; `-p` is short and not checked) → `❌ summarizer: claude has no <--opt>[, <--opt>] (every draft would fall back) → update Claude Code (claude update), or set [automation] summarizer without them`.
     - Only other options are missing → `⚠️ summarizer: claude --help doesn't list <--opt>[, …] (it may be hidden; a draft falls back if claude rejects it)`. Some real options are hidden from `--help` (`--max-turns`, `--append-system-prompt-file`), so these can't fail doctor.
5. **Docstring.** `summarise.py`'s module docstring says the default runs in safe mode with no tools: user, project and plugin customizations (CLAUDE.md, skills, MCP servers, hooks, plugins) don't load; admin-managed policy settings, the hooks of managed plugins and permissions still apply (wording from `claude --help` 2.1.339).

## Non-goals

- Changing the reply parsing, `cut`, the redaction scan, the fallback, the timeout, the cwd or the model.
- A version floor or a `claude --version` comparison.
- Running the summarizer from `doctor` (a model call per doctor run).
- Checking short options (`-p`) or option values (`haiku`).
- The eval harness or any eval case, label or session text in the repo.

## Data, state, persistence

None new. `doctor --json` gains records with ID `summarizer`; the saved doctor document carries them as any other check.

## UI states

- Text doctor: the lines above. `--json`: the same as records. A `❌` makes doctor exit 1 as every fail does; `⚠️` doesn't.
- Digest output is unchanged in shape; only draft wording changes.

## Edge cases

- `--tools=` on Windows: `parse_summarizer` keeps it as one word; the doctor looks up `--tools`.
- `summarizer = ""` → the parse `❌` (today the digest falls back with "summarizer not found"; unchanged).
- `--disallowedTools` and `--output-format` are added by `_command`, not by the summarizer string, so doctor doesn't look for them.
- A `claude` on `PATH` that prints nothing for `--help` → `⚠️` (no `Options:` line), not a `❌` listing every option.

## Files

**May touch:** `erudition/summarise.py`, `erudition/manifest.py`, `erudition/doctor.py`, `tests/test_summarise.py`, `tests/test_manifest.py`, `tests/test_doctor.py` or a new `tests/test_doctor_summarizer.py`, `tests/test_doctor_json.py` (`FROZEN_CHECK_IDS` gains `summarizer`).

**Must not touch:** `erudition/digest.py`, `erudition/redact.py`, `erudition/logline.py`, `tests/fixtures/doctor_golden/*` (they must stay byte-identical: their manifests don't enable automation), `README.md`, `WHY.md`, `erudition/__init__.py`, anything under `specs/` except this ticket's board row and evidence.

## Depends on

–
