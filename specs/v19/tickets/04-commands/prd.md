# 04 commands

Shell commands in the thread's Story (D6, D7).

## Behaviour

1. `sessions.story` emits a `command` event for each Bash or PowerShell tool call of the session itself: `{kind: "command", at, said, failed}`. A subagent's commands (`isSidechain`) are left out, as its other events are. **The viewer decides** what `said` holds, as `Shown` and `sessions.story(view)` go by the viewer: the personal account (`view is None`) sees rule 2; any other account rule 3.
   - `at` is the time of the call, not of its result.
   - The command's text stays in the record in memory. Nothing of it is written under `.erudition/`.
2. **Personal:** the command's first line that isn't blank, through `redact.redact` (its secret masking) and only then cut at 200 characters with "…", so a secret at the cut is still recognised. A command of several lines gets "…" too. Of a longer line only the first 1,000 characters are read, and a word that reaches past them is left out whole: the masking takes 20 seconds for a file of 60,000 hex digits on one line, and no secret may be shown in part.
3. **Any other account: known tools only** (D6, as amended in the critic round; `commands.py`). Every word of `said` comes from the lists below; `a script` and `a command` stand for the rest.
   - **Reading.** A line ending in `\` is joined with the next; a quoted text over several lines isn't, so a word in it can be taken for the program (only a listed one is ever said by name). The lines are read in turn, blank ones and ones starting `#` skipped, until one names a program. A line is split with `shlex` (POSIX, `punctuation_chars=True`, `whitespace_split`, no comment characters); at an unclosed quote the words before it stand. A word made only of `( ) ; & |` ends a part, and the first part that names a program answers. When none does: `a command`.
   - **A part** is read past `NAME=value` words, the shell words `if then else elif while until do ! { time nohup`, and the `SHELL_WRAPPERS` with their flags, the values of those in `WRAPPER_VALUE_FLAGS`, and `timeout`'s duration. A part that is then empty or starts with `cd export set unset source . read wait trap true false : test [ [[ fi done } esac case in for select function return exit` names none.
   - The next word is the program; a path to a program counts by its file name. On `KNOWN_TOOLS` it is said by name: `git gh uv uvx python python3 pip pytest ruff mypy node npm npx pnpm yarn bun deno cargo rustc go make docker kubectl helm terraform erudition claude ls cat head tail grep rg find sed awk wc sort cut tr echo printf mkdir rm cp mv touch chmod ln curl wget jq tar unzip zip diff open which pwd date sleep ps kill ssh scp rsync brew sqlite3 psql`. Anything else is `a script`.
   - A known program with a `SUBCOMMANDS` list adds its next word that isn't a flag when that word is on the list. Skipped with their values on the way: git `-C -c --git-dir --work-tree`, gh `-R --repo`, kubectl `-n --namespace --context`, docker `-H --context`, uv `--project --directory`. Python's flags before `-m` are skipped too.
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
   - Programs that run another one: `uv run X`, `uvx X`, `npx X`, `pnpm exec X`, `pnpm dlx X`, `npm exec X`, `python -m X`, `python3 -m X`. Flags are skipped, and for `--with`, `--from`, `--python`, `-p`, `--package`, `--group`, `--extra`, `--project`, `--directory` their value too; `-m` ends them (`uv run -m X` → `uv run a script`). `X` is read as a part of its own, and when it names no program the runner is said alone; at most three programs that run one another are named: `uv run pytest` → `uv run pytest`, `npx @acme/deploy` → `npx a script`, `uv run acme_job.py` → `uv run a script`.
4. `failed`: true when the tool result is an error (`is_error`), which includes a call the user refused; false when it isn't. Absent when no result has come, and for a command started in the background (`run_in_background`), whose result only says that it started. The result replaces the event in the record's list: a snapshot handed out before it doesn't change.
5. In `threadpage._story`, command events are taken out before the `STORY_LIMIT` slice: the newest 200 are kept as `commands`, with `commands_more: N` for the rest. They don't count toward Story's "Show more" or its "All N". Events and commands are sorted by their times, which a transcript doesn't always hold in order, and what has no time is left out.
6. The thread page's Story shows a "Show commands" toggle when there are any, collapsed at first. Open, the command lines interleave with the other events by time, each: time, the command in mono, "failed" in muted text when failed; a shown command ends a folded run of reads (the runs before and after it fold apart).
   - Rows are folded and cut to the number shown without commands, so the toggle never hides an event; the commands then go in between and split the runs of reads shown. While "Show more" is there, only commands newer than the oldest event shown are drawn; the older ones come with their events. Once every event is shown, so is every command, and "N earlier commands" ends the list when `commands_more` is set.
   - Closed, Story is as before. The choice is kept for the tab (`sessionStorage`).
7. The Log view's Story is unchanged.

## States

- No commands: no toggle.
- Commands and no other events: the toggle, and Story's empty words while it is closed.
- Night and day, 400 to 1280 px.

## Non-goals

Output, rerunning, commands on the Log view, any red.

## Files

**May touch:** `erudition/commands.py` (new, with rules 2 and 3 and their lists), `erudition/sessions.py`, `erudition/threadpage.py`, `erudition/ui_static/story.js`, `erudition/ui_static/thread.js`, `erudition/ui_static/thread.css`, `erudition/ui_static/server.js` (its storage helpers exported), `tests/test_commands.py` (new), `tests/test_sessions.py`, `tests/test_threadpage.py`, `tests/test_page_data.py`, `tests/test_canary_v6.py` (its own section), `tests/page_world.py` (Bash calls in a thread), `tests/fixtures/page/*.json`, `scripts/ui_checks/thread.py`.
**Must not touch:** `ui.py`, `log.js`, `redact.py`. `sessions._program` stays as it is: the context items' labels use it. The two lists of wrappers it reads moved to `commands.py`.

## Depends on

01 (both rewrite the page fixtures and add to the canary sweep).
