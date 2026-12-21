# 04 commands

Shell commands in the thread's Story (D6, D7).

## Behaviour

1. `sessions.story` emits a `command` event for each Bash or PowerShell tool call in the transcript: `{kind: "command", at, said, failed}`.
   - `said` for the personal account: the command's first line as given (a heredoc or multi-line command keeps its first line, with "…" when cut).
   - `said` for any other account: the program, past `cd`, `NAME=value` and the existing `SHELL_WRAPPERS` (as `_program` does); with `&&`, `||`, `;` or `|`, the first program. Then for the listed programs (`git`, `gh`, `uv`, `npm`, `pnpm`, `yarn`, `cargo`, `docker`, `kubectl`, `erudition`) the next word when it is a word of that program's fixed list (the tickets keep the lists in `sessions.py`, e.g. git: `status`, `diff`, `log`, `add`, `commit`, `push`, `pull`, `fetch`, `switch`, `checkout`, `branch`, `merge`, `rebase`, `stash`, `show`, `worktree`, `tag`, `restore`, `reset`, `remote`, `clone`); a word not on the list is dropped. The wrappers `uv run`, `npx`, `pnpm exec`, `npm exec` name the program they run (`uv run pytest` → `uv run pytest`, `npx vitest` → `npx vitest`), the run program itself by name only. A path to a program (`./deploy`, `/usr/bin/env`) is its file name.
   - `failed`: true when the tool result is an error (`is_error`), false when it isn't, absent when no result has come.
2. The newest 200 command events are kept, with `commands_more: N` for the rest; they don't count toward `STORY_LIMIT`.
3. The thread page's Story shows a "Show commands" toggle when there are any; collapsed at first. Open, the command lines interleave with the other events by time, each: time, the command in mono, "failed" in muted text when failed. Closed again, they go. The choice is kept for the tab (session storage).
4. The Log view's Story is unchanged (no commands there).

## States

- No commands: no toggle.
- Many: "N earlier" after the 200, as text.
- Night and day, 400 to 1280 px.

## Non-goals

Output, rerunning, commands on the Log view, any red.

## Files

**May touch:** `erudition/sessions.py`, `erudition/threadpage.py`, `erudition/ui_static/story.js`, `erudition/ui_static/thread.js`, `erudition/ui_static/thread.css`, `tests/test_sessions.py`, `tests/test_page_data.py`, `tests/test_canary_v6.py`, `tests/page_world.py`, `tests/fixtures/page/*.json`, `scripts/ui_checks/thread.py`.
**Must not touch:** `ui.py`, `log.js`.

## Depends on

Nothing.
