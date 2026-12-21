# 04 commands

Shell commands in the thread's Story (D6, D7).

## Behaviour

1. `sessions.story` emits a `command` event for each Bash or PowerShell tool call in the transcript: `{kind: "command", at, said, failed}`. **The viewer decides** what `said` holds, as `Shown` and `sessions.story(view)` go by the viewer: the personal account (`view is None`) sees rule 2; any other account rule 3.
2. **Personal:** the command's first line, through `redact.redact` (its secret masking), cut at 200 characters with "…"; a multi-line command or heredoc keeps its first line and gets "…".
3. **Any other account: known tools only** (D6, as amended in the critic round). The command is split with `shlex` (POSIX); one it can't split, or with nothing left, is `a command`. Past `cd …`, `NAME=value` words and the `SHELL_WRAPPERS` (with their flags), the first program before `&&`, `||`, `;` or `|` is taken; a path to a program counts by its file name.
   - A program on `KNOWN_TOOLS` (kept in `sessions.py`): `git gh uv uvx python python3 pip pytest ruff mypy node npm npx pnpm yarn bun deno cargo rustc go make docker kubectl helm terraform erudition claude ls cat head tail grep rg find sed awk wc sort cut tr echo printf mkdir rm cp mv touch chmod ln curl wget jq tar unzip zip diff open which pwd date sleep ps kill ssh scp rsync brew sqlite3 psql`. Anything else is `a script`.
   - A known program with a `SUBCOMMANDS` list adds its next non-flag word when that word is on the list:
     - git: `status diff log add commit push pull fetch switch checkout branch merge rebase stash show worktree tag restore reset remote clone`
     - gh: `pr issue run repo api release workflow auth`
     - uv: `run sync add remove lock pip tool venv build publish`
     - npm: `install ci run test exec publish view ls update audit`
     - pnpm: `install add run test exec build dlx`
     - yarn: `install add run test build`
     - cargo: `build test run check clippy fmt add publish`
     - docker: `build run compose ps exec logs pull push images stop`
     - kubectl: `get describe apply delete logs exec rollout port-forward config`
     - erudition: `ui doctor bootstrap upgrade lint render hook access zone digest`

     A word not on the list is dropped (`npm run acme-build` → `npm run`).
   - Wrappers that run another program: `uv run X`, `uvx X`, `npx X`, `pnpm exec X`, `pnpm dlx X`, `npm exec X`, `python -m X`. Flags are skipped, and for `--with`, `--from`, `--python`, `-p`, `--package` their value too; `X` follows the known-tools rule: `uv run pytest` → `uv run pytest`, `npx @acme/deploy` → `npx a script`, `uv run acme_job.py` → `uv run a script`.
4. `failed`: true when the tool result is an error (`is_error`), false when not, absent when no result has come.
5. In `threadpage._story`, command events are taken out before the `STORY_LIMIT` slice: the newest 200 are kept as `commands`, with `commands_more: N` for the rest. They don't count toward Story's "Show more".
6. The thread page's Story shows a "Show commands" toggle when there are any, collapsed at first. Open, the command lines interleave with the other events by time, each: time, the command in mono, "failed" in muted text when failed; a shown command ends a folded run of reads (the runs before and after it fold apart). "N earlier commands" sits at the end of the list when `commands_more` is set. Closed, Story is as before. The choice is kept for the tab (`sessionStorage`).
7. The Log view's Story is unchanged.

## States

- No commands: no toggle.
- Night and day, 400 to 1280 px.

## Non-goals

Output, rerunning, commands on the Log view, any red.

## Files

**May touch:** `erudition/sessions.py`, `erudition/threadpage.py`, `erudition/ui_static/story.js`, `erudition/ui_static/thread.js`, `erudition/ui_static/thread.css`, `tests/test_sessions.py`, `tests/test_page_data.py`, `tests/test_canary_v6.py` (its own section), `tests/page_world.py` (Bash calls in a thread), `tests/fixtures/page/*.json`, `scripts/ui_checks/thread.py`.
**Must not touch:** `ui.py`, `log.js`, `redact.py`.

## Depends on

Nothing.
