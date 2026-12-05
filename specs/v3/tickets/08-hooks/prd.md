# 08 hooks

## Behaviour
1. **`erudition hook session-end`** (global, in the settings fragment): reads the hook JSON (`session_id`, `transcript_path`, `cwd`), returns `{}` within ~100 ms after launching **detached** `erudition digest --session <id> --transcript <path>` followed by `erudition digest --backfill` (one detached child running both in sequence: `erudition digest --session … --then-backfill`). Detached: Windows `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW`, POSIX `start_new_session=True`; stdio to `.erudition/digest.log` (appended, trimmed to the last 200 lines at start). Exits immediately (no launch) when `ERU_AUTOMATION=1`, when the session's cwd is inside the vault, or when automation is off. Never `$CLAUDE_PROJECT_DIR` for config.
2. **Vault SessionStart** (existing `session-start`): when automation is on, launch the detached backfill (same mechanism), and add nudge lines to the injected context: `📝 N pending Log line(s) (dates): review with list_pending / resolve_pending, or in /eru-session-end.` and, when yesterday was a weekday with git or transcript activity in `digest-state.json` but its Daily has no Log lines, `📝 Yesterday's Log is empty.` Reading pending lines is fast (≤ 14 Dailies).
3. **Stop scan** (existing `stop`, before `_git_sync_at_stop`): for each changed or untracked Daily note (`git status --porcelain` paths matching the interface's daily pattern), scan the added **automated** lines (those holding `(auto:`; `git diff` for tracked, whole file for untracked) with `redact.scan` + deny terms. Runs only when automation is on. A hit → skip the commit this turn and print `⚠️ <file>: line(s) match <rules>; not committed. Fix the line, the next Stop commits it.` to stderr and in `systemMessage`. Clean → sync as before.

## Non-goals
A UserPromptSubmit hook; blocking SessionEnd on the digest; scanning non-Daily notes (they are hand-written).

## UI states
Hook failures always fail open: `{}` / exit 0, a line on stderr.

## Edge cases
SessionEnd reasons (`clear`, `logout`, `prompt_input_exit`, `other`): all digest. `/clear` gives a new session id; the old one is digested. The digest child must outlive the Claude process on Windows (verify live). Old Erudition without `session-end` prints `{}` (already the case), so the fragment can ship before the upgrade.

## Files
May touch: `erudition/hooks.py`, `erudition/git_utils.py` (scan before commit), `erudition/digest.py` (`--then-backfill`), tests.
Must not touch: PreToolUse hooks.

## Depends on
07
