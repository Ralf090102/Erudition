# 02 guard-hook

A work account's shell command is refused whenever Erudition can't judge it, whatever of Erudition is broken or missing (D15).

## Why it isn't so today

Claude Code lets a command through unless its hook ends with exactly 2. Inside Erudition, and behind its launcher since 0.22.0, every failure ends with 2. Three ends don't: a program that isn't there (127), a launcher or an `erudition.exe` whose Python is gone (1, or uv's 103), and an install without the launcher in which a file that loads first is damaged (1, with a traceback): `hooks.py`, `hook_guard.py`, `hook_account.py`, `access.py`, `manifest.py`, `config.py`, `vault.py`, `programs.py`, `git_utils.py`, `cli.py`. Only the command in Claude Code's settings can catch these.

## Behaviour

1. **`git-guard` of a work account:** the command that `bootstrap --scope` writes ends with 0 when the guard says so, and with 2 in every other case. So do all three of its matchers (Bash, PowerShell, the merge tools).
2. **`thread-filter` of a work account:** when Erudition can't answer, the hook prints the note that hides the answer and ends with 0, since Claude Code shows the whole answer otherwise (`launcher/windows.py`). The note is the launcher's own (`e_note`), from one source.
3. **What the agent and the person read** in cases 1's new ends: that Erudition couldn't check the command and refused it, and what to run in one's own terminal: `erudition doctor --scope <name>` (without `--scope` it misses a damaged `hooks.py`), or `uv tool install --force erudition-mcp` when that isn't found (without `--force` uv says "already installed"). One sentence each, no traceback in front of it that hides it.
4. **In every shell Claude Code runs hooks with** on macOS, Linux and Windows. On the PC it is Git Bash, and `|| exit 2` behind a missing program blocks there ([connection.md](../../evidence/connection.md)). What it is without Git Bash, and what each shell makes of the written command, is measured first (`evidence/hook-shells.md`), Windows PowerShell 5.1 without `||` included. If one string can't serve all, `bootstrap` writes the one for its system, and the evidence says why.
5. **Settings of 0.24.1** keep working: the session start and `doctor` take the old command for a right one that lacks the net, as a warning that names `erudition bootstrap --scope <name>`, never a failure (an upgrade stops at a doctor that fails more than the old one's). `bootstrap` puts the new command in the old one's place: no hook runs twice, before or after, also when it is run twice or killed in between.
   - **Going back to 0.24.1** works after `bootstrap` has written the new command. 0.24.1's doctor calls it a missing hook, and `upgrade --back` would stop there: what the older version fails about nothing but the hooks' form doesn't count on the way back. The session start of 0.24.1 then asks for its own `bootstrap`; if someone runs it, the guard stands there twice, which costs time and lets nothing through. README says so.
6. **Whoever compares the string** reads it from one function: `scope_hooks_missing`, `check_scope_hooks`, `_merge_list`'s doubles, `_unscoped_erudition_hook`, `with_merge_guard`, `check_merge_guard`, `doctor._filtered`, `access_cli`'s printed hint.
7. **The personal account's hooks don't change.** Neither do `ticket-gate`, `stop`, `prompt` and the session hooks: they fail open on purpose.
8. A command costs at most 5 ms more on the Mac. On Windows it costs one more `bash.exe`, about 20 ms: the shell can only judge the program's end while it is still there (measured 2026-12-25; any net needs that process, `|| exit 2` too).

## Non-goals

A hook that Claude Code ends for taking too long; hooks turned off in the settings (`disableAllHooks`, backlog); the launcher itself; the guard's rules.

## Files

**May touch:** `erudition/bootstrap.py`, `erudition/doctor.py`, `erudition/hook_start.py`, `erudition/access_cli.py` (the printed hint only), `erudition/launcher/__init__.py` (the note's one source), `erudition/versions.py` (the comparison on the way back only), `tests/test_bootstrap.py`, `tests/test_bootstrap_scope.py`, `tests/test_doctor.py`, `tests/test_doctor_reach.py`, `tests/test_doctor_json.py`, `tests/test_review_policy.py`, `tests/test_threads.py`, `tests/test_hook_net.py` (new), `tests/test_versions.py`, `specs/v22/evidence/hook-shells.md` (new).
**Must not touch:** `erudition/guard.py`, `erudition/hook_guard.py`, `erudition/hooks.py`, `erudition/ui.py`, `erudition/launcher/posix.sh`, `erudition/launcher/windows.py`, `erudition/access_plan.py`.

## Depends on

None.
