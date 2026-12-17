# 07 reach

Doctor says what an account can reach, and fails when that breaks the rules (D9).

## Behaviour

1. The scoped checks `hooks`, `deny` and `mcp` already fail when a hook, a deny rule or the server's account is missing; 04 and 05 extend what they expect. This ticket adds what none of them does.
2. `erudition doctor --scope <account>` gains the check `reach`. It runs the installed `erudition hook thread-filter` on a made-up T3 Code answer with a marker in a closed project. The marker must not come back.
   - It fails when the marker comes back or the command can't run, with the fix `erudition upgrade`, then `erudition bootstrap --yes --scope <account>`.
   - It warns when T3 Code's settings are in a form it doesn't know: the filter then hides every other account's thread.
3. **The detail of a pass** lists, one per line: the zones with their actions; "Threads: its own in full, other accounts' conversations in its projects"; "Page: its own view"; "Not blocked: a shell command that reads files directly."
4. Plain `erudition doctor` ends with one line per non-personal account on this machine that names the `--scope` command. It runs none of them: the home screen already runs both.
5. The health summary publishes `reach` under that account like its other checks, so the home screen shows a failure on every machine.

## Non-goals

Testing with a real model (09 does). A new command. A check of `additionalDirectories` beyond what `bootstrap` strips.

## Edge cases

- `--json`: the same id and fields as other checks.
- T3 Code not installed: the sample runs anyway; the detail says T3 Code wasn't found.

## Files

**May touch:** `erudition/doctor.py`, `erudition/threads.py` (the sample), `tests/test_doctor*.py`, `tests/test_health*.py`.

## Depends on

03, 04, 05.
