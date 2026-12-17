# 04 sessions

What one agent session did with the vault, how full its context is, and what fills it. New module `erudition/sessions.py`, one adapter per provider; no HTTP. Facts 4 and 5 in `evidence/facts.md` are its base.

## Behaviour

1. **The adapter.**
   ```python
   class Provider(Protocol):
       name: str
       def transcripts(self, config_dir: Path) -> list[Path]          # newest first
       def open(self, transcript: Path) -> Reader                     # Reader.read() -> Record
       def split(self, record: Record, config_dir: Path | None, timeout: float) -> Split | None
   PROVIDERS: dict[str, Provider]                                     # {"claude": ClaudeCode()}
   ```
   Nothing outside the Claude class names a Claude field, folder or command. A new provider is one class and one entry. A test registers a toy provider and gets a story from it.
2. **`Record`:** `session, title, cwd, model, entrypoint, started, updated, tokens, window, compactions, growth: [(at, tokens)], events: [Event]`. `tokens` is fact 4's sum; after a compaction with no answer yet, `postTokens`. `window` is None until known. `growth` is thinned to at most 120 points, always keeping each compaction's before and after.
3. **`Reader.read()`** reads only what was added since the last call, keeps a half-written last line for the next one, and starts over when the file shrank or was replaced. Subagent records don't count. A line that doesn't parse is skipped.
4. **Events**, oldest first: `{"kind", "at", ...}`
   - `started`
   - `read` `{"path"}`: a successful `read_note` through any MCP server name, or Claude Code's `Read`, of a file in the vault
   - `changed` `{"path", "created": bool, "parts": [{"before","after"}]}`: a successful `write_note`, `append_to_note`, `str_replace_in_note`, `save_memory`, or `Edit`/`Write`/`MultiEdit` on a file in the vault. Parts come from the call's own input; each side is cut at 2,000 characters with `"cut": true`
   - `logged` `{"project","what","outcome"}`: a confirmed `append_log_line`
   - `compacted` `{"before","after","auto": bool}`
   Success is judged by the result: errors, refusals, "Note not found", a dry run and "Nothing written" give no event. Paths are vault-relative with `/`. `story(record, vault, view=None)` returns the events with what the view may not read left out.
5. **The split.** `Split`: `tokens, window, parts: [{"name","group","tokens"}]`, `group` one of `conversation, notes, setup, reserved, free`. The Claude adapter runs T5's command in the session's `cwd` through `summarise._run`, made public and otherwise unchanged (it kills the process tree; `tests/test_code_rules.py` allows `Popen` nowhere new). `claude` is found with `shutil.which`. The environment drops `T3CODE_*`, `ERUDITION_*` and `CLAUDE*`, then sets that account's `CLAUDE_CONFIG_DIR` (none for personal) and `ERU_AUTOMATION=1`. The session id must be a UUID. It parses fact 5's table: unknown rows go to `setup`, deferred rows are left out. `notes` is an estimate: the text of vault notes read or written since the last compaction, 4 characters a token, taken out of `conversation` and never more than it.
6. `split_for(provider, record, config_dir, cache_dir, timeout=30) -> Split | None`, with `Split.as_json()` giving `{tokens, window, parts}`, caches by session in `cache_dir`: fresh while the tokens moved by less than 2 % of the window and no compaction came in between. It also keeps each model's window, so a new session has a percentage at once. One split runs at a time per process; a second caller for the same session gets the same result. Failure gives None and isn't retried for 60 s.
7. `recent(provider, config_dirs: {account: Path}, limit=12) -> [{"account","session","title","cwd","model","tokens","window","updated","transcript"}]`: newest first, sessions with a prompt by a person, not Erudition's own automation or `-p` runs. It takes tokens, model and title from the file's last 2 MB and the person's prompt from its start, and reads the rest only if one is missing. A 50 MB transcript's first full `read()` stays under 2 s.

## Edge cases

A session with no answer yet; a transcript deleted while open; Windows paths in the record; a model name never seen; `/context` printing another format (None, and the total still shows); clock jumps; an MCP server named anything; a vault path with a symlink.

## Files

**May touch:** `erudition/sessions.py` (new; may become a package `erudition/sessions/` only if `pyproject.toml` needs no change, so prefer one file), `erudition/transcript.py` and `erudition/summarise.py` only to share a helper without changing behaviour, `tests/test_sessions.py` (new), `tests/fixtures/` (new files, made up).
**Must not touch:** anything else.
