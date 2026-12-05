# 03 transcript

## Behaviour
New module `erudition/transcript.py`:

- `parse(path) -> Session | None`: reads one Claude Code JSONL. `Session` holds `session_id`, `cwd` (first non-empty), `started`/`ended` (first/last record `timestamp`, aware datetimes), `title` (last `ai-title` record's `aiTitle`), `prompts` (the user's own prompts in order), `files` (paths from `Edit`/`Write`/`NotebookEdit`/`MultiEdit` tool_use inputs, deduped, in order), `commits` (the `-m` message of each `git commit` in a Bash/PowerShell tool_use command), `final` (the last assistant `text` block), `last_record_ts`.
- A user prompt is a `type: user` record, not `isMeta`, not `isSidechain`, whose content is a string or text blocks (never `tool_result`). Text inside `<system-reminder>`, `<local-command-stdout>`, `<local-command-caveat>` is dropped; `<command-name>/x</command-name>` + `<command-args>` become `/x args`. Empty after stripping → skipped.
- Sidechain (subagent) records are ignored throughout.
- `project_for(session, projects_root, spec, vault_path) -> str | None`: the note name when `cwd` is inside `projects_root/<folder>` and `<folder>` is allowlisted; None when cwd is inside the vault, outside `projects_root`, or the folder is unlisted.
- `find_transcripts(transcripts_dir) -> list[Path]`: `*/*.jsonl` (top level of each project folder only; subagent files in nested folders are not sessions).
- `record_for_llm(session, limit=6000) -> str`: the text the summariser sees: title, prompts (each cut to 300 chars, at most the first 12 and last 3), touched files as paths relative to the repo, commit messages, final assistant text cut to 1000 chars; total cut to `limit` chars. Caller redacts it.

## Non-goals
Reading assistant thinking, tool results, or attachment records; resolving `/resume` chains across files (each JSONL is one session id).

## Data / state
Read-only.

## UI states
n/a (library). A malformed line is skipped; a file with no user prompt → `None`.

## Edge cases
- Unknown record types and missing keys ignored (the format changes between Claude Code versions; verified fields: `type`, `isMeta`, `isSidechain`, `message.content`, `cwd`, `timestamp`, `aiTitle`, `sessionId`).
- Windows vs POSIX paths in `cwd`; case-insensitive containment on win/mac.
- Huge files (100 MB total locally): stream line by line, never load whole.
- `git commit -m "$(cat <<'EOF' … EOF)"` heredoc form: take the first line of the message.

## Files
May touch: `erudition/transcript.py` (new), `tests/test_transcript.py` (new), `tests/fixtures/transcripts/` (new, synthetic JSONL built from the verified field names).
Must not touch: hooks, server.

## Depends on
01
