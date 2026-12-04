# 04 Gate + guard hooks

## Behaviour
Two PreToolUse hooks move into Erudition as `erudition hook ticket-gate` and `erudition hook git-guard`, so they run on any OS through the `erudition` executable: no Git Bash, no node, no hardcoded root.

**git-guard** (matcher `Bash`): a port of `~/.claude/hooks/block-dangerous-git.sh`. It reads `tool_input.command` and blocks (exit 2, stderr `BLOCKED: '<cmd>' matches dangerous pattern '<p>'. The user has prevented you from doing this.`) when the command matches any of these regexes: `git push`, `git reset --hard`, `git clean -fd`, `git clean -f`, `git branch -D`, `git checkout \.`, `git restore \.`, `push --force`, `reset --hard`. Otherwise it exits 0.

**ticket-gate** (matcher `Edit|Write|NotebookEdit`): a port of `~/.claude/hooks/ticket-gate.py` with identical rules and messages, except:
- `projects_root` comes from the current host's manifest section (`[hosts.<key>] projects_root`). No root configured → allow everything (exit 0).
- The exempt list comes from `[ticket_gate] exempt` in the manifest instead of `ticket-gate-exempt.txt`; the block message points there.
- Path comparison is case-insensitive on Windows and macOS (both default filesystems are) and case-sensitive on Linux.

Both: bad stdin → exit 0 (they never block because of their own failure). The vault holding the manifest is found per ticket 01 through the user config, not `CLAUDE_PROJECT_DIR`, since these hooks run in every project.

## Clarifications while building (2026-12-04)
- PreToolUse hooks return their own exit code from `run_hook_cli` and print nothing to stdout; session hooks still always exit 0.
- No vault configured on the machine → the gate allows everything (same as no `projects_root`).
- Block messages name the project with the case from the path; the old script printed it lowercased on Windows.
- Parity check against the live `~/.claude/hooks` scripts (real exempt list, root `D:\GitHub`): 9 guard commands and 8 gate paths, exit codes identical, guard messages identical.

## Non-goals
- No new gate rules or guard patterns.
- The guard matches the whole command text, so a heredoc whose content mentions a blocked phrase is blocked too (seen 2026-12-04 while writing these specs). Kept as is: same behavior as today. Use the Write tool for such content.
- The old scripts stay in place until ticket 08 switches the settings over.

## Files
May touch: new `erudition/gate.py`, new `erudition/guard.py`, `erudition/hooks.py` (dispatch), new `tests/test_gate.py`, new `tests/test_guard.py`.
Must not touch: `~/.claude/hooks/*` (ticket 08 retires them).
