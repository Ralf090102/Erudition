# 06 summarise

## Behaviour
New module `erudition/summarise.py`:

- `summarise(record_text, project, spec) -> Summary(what, outcome, by)`: runs `spec.summarizer` (split with `shlex`, plus `--output-format text` and tools disallowed: `--disallowedTools Bash Edit Write Read Glob Grep WebFetch WebSearch`) with the prompt on stdin, env `ERU_AUTOMATION=1`, cwd = a fresh temp dir, timeout 60 s. The prompt asks for one JSON object `{"what": …, "outcome": …}`: past tense, ≤ 90 chars for what, ≤ 60 for outcome (may be empty), no names of people or companies, no secrets, no file contents, no markdown links. `by = "llm"`.
- The reply is parsed as the first `{…}` JSON object in stdout; values are one-lined, cut at a word to the limits, and run through `redact.scan` with the deny terms. A scan hit → `SummaryRefused(rules)`.
- Fallback (`by = "fallback"`) on non-zero exit, timeout, missing executable, unparseable reply: what = the session title, else its first prompt (redacted), cut to 80 chars; outcome empty.
- `record_text` passed in is already redacted; `summarise` never sees raw transcript text.

## Non-goals
Calling the Anthropic API directly (the user's Claude Code login already works headless; no API key to manage); batching several sessions in one call.

## Data / state
None.

## UI states
n/a (library). Every fallback reason is returned so the digest can count it.

## Edge cases
`claude` not on PATH (fresh machine) → fallback. Reply wrapped in ```json fences → parsed. Windows: resolve the executable with `shutil.which` (it's a `.cmd`/`.exe`). The temp cwd guarantees the child's own transcript (if persistence were on) lands outside `projects_root`.

## Files
May touch: `erudition/summarise.py` (new), `tests/test_summarise.py` (new: a fake summarizer script via `spec.summarizer = "<python> fake.py"`).
Must not touch: anything else.

## Depends on
01, 02, 03
