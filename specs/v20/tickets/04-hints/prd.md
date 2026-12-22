# 04 hints

A session is told what its project's note declares: the `always:` inputs when it starts, a matched `when` input when a prompt calls for it. Names only; the model reads (D2, D3, D4, D9).

Facts (2026-12-22, a live session, Claude Code 2.1.353): a `UserPromptSubmit` hook gets `session_id`, `transcript_path`, `cwd`, `prompt`, `prompt_id`; what it answers as `hookSpecificOutput: {"hookEventName": "UserPromptSubmit", "additionalContext": …}` reaches the model with that prompt. `SessionStart` fires again after a compaction, with `source: "compact"`.

## Behaviour

1. New module `hook_inputs.py`. The session's folder is `CLAUDE_PROJECT_DIR`, else the hook's `cwd`: `cwd` follows every `cd`, and a hint must not switch project half-way (`hook_repo._in_the_vault` does the same). Its project is found as `threadpage.project_of` finds it, read as the session's account. No repo, no project, no block, or a session in the vault: nothing.
2. **At session start**, for a personal session in any repo (`repo-start`) and a work account's (`session-start`, scoped), after the lines there today:

   ```
   Declared in [[my-app]] for every session, read what you need:
   - [[my-app-Gotchas]]: the traps
   ```
   One line per `always:` input, its targets joined with ", " and its why; at most 5 inputs and 600 bytes, whole lines only, then "- N more in [[my-app]]". Not cut into the scoped brief's 4,000 bytes. In the vault's own `session-start` nothing is added.
3. **At a prompt**, a new hook `erudition hook prompt`: for each `when` input whose word is in the prompt (`inputs.matched`) and that this session hasn't been given:

   ```
   [[my-app]] declares for "planning": `specs/board.md`, `specs/v20/plan.md` (what is decided and open). Read what you need.
   ```
   One line an input (`inputs.hint_line`), at most 3 a prompt, in the note's order; the ones past 3 stay for a later prompt that matches them.
4. **Targets**, for the session's account and checkout (the worktree the session is in):
   - a note it may not read, or that isn't there, isn't named;
   - a repo path that names no file in the checkout isn't named; `vN` as `inputs.versioned`; a `#heading` the file doesn't hold is dropped and the file named;
   - an input with no target left isn't given, and doesn't count as given;
   - **for an account, files of a repo of a zone it may not read aren't named.** Whether it may is judged as everywhere (`roadmap._may_read`, git's own answer on `origin`), and only at the session's start, where git may run: the start keeps the zone it found, with the repo's name, in the session's state file when the account may read it, and writes nothing about a repo it may not. The prompt names files only of that repo, and asks the access table again whether the zone may be read. No kept zone, no repo files.
5. **Once per session**: `.erudition/hints/<hash of the session's id>.json` holds what was given (each input by a hash of its label and targets, so an edited line counts as new). It is written before the answer is printed. A `SessionStart` with `source: "compact"` empties what was given, in both start hooks; any other keeps it. Files untouched for 60 days go, as `threadpage.bind` does it. A session's hooks run one after another, so the file needs no lock.
6. A prompt that is a background task's report (`<task-notification`) gives nothing; a message T3 Code relayed is a prompt like any other. Under `ERU_AUTOMATION=1` nothing runs, as for the other session hooks.
7. **Fails open**: any failure prints `{}` (but an approval that goes while the hook runs, which prints nothing in every scoped hook), goes to stderr (an account's through `scoped_error`), and exits 0. The hook does no git, no network, no render, and reads only the config, the manifest, the interface, the lock, the state file, the few files the targets name, and what finding the project takes: for an account a walk of the vault's file names, and project notes until one's `repo:` matches. A matched input that names a note walks the file names too, for a personal session as well. Only regular files are opened. An account's failure is recorded without a wait for the vault's lock that a person would notice at a prompt (at most 1 s).
8. **Installed** as `UserPromptSubmit`: `erudition hook prompt` with a timeout of 10 s in `bootstrap.REPO_HOOKS`, and `erudition hook prompt --scope <name>` in `SCOPE_HOOKS`. In the vault's folder the personal one answers `{}`. `repo_hooks = false` in the manifest takes it out with its two neighbours, whose docstrings and messages now say what the three do. `doctor`'s `hooks` line and the "out of date" line at a work session's start cover it as they cover the rest.
9. The dispatch (`hooks.py`) gives the event's name to the answer: `session_context` hard-codes `SessionStart`, so the prompt's answer has its own builder in `hook_account`.

## Non-goals

A setting to turn hints off; hinting from the model's own plan; hints for subagents; putting the input's text into the context.

## Files

**May touch:** `erudition/hook_inputs.py` (new), `erudition/hooks.py`, `erudition/hook_account.py`, `erudition/hook_start.py`, `erudition/hook_repo.py`, `erudition/bootstrap.py`, `erudition/doctor.py`, `erudition/manifest.py` (the `repo_hooks` docstring), `erudition/refusals.py` and `erudition/logline.py` (the lock's wait at a prompt), `tests/test_hook_inputs.py` (new), `tests/test_hooks*.py`, `tests/test_syncing.py`, `tests/test_bootstrap*.py`, `tests/test_doctor*.py`, `tests/test_review_policy.py`, `tests/test_canary*.py` (the hook lists and its own section at the end).
**Must not touch:** `erudition/inputs.py`, `erudition/sessions.py`, `erudition/threadpage.py`, `erudition/ui*`, `erudition/project.py`, `erudition/brief.py`, `README.md`.

## Depends on

02, the seam.
