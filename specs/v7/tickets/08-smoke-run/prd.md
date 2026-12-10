# 08 smoke-run

**Goal:** on the installed 0.8.0, on the real vault and both machines, the v7 behaviours hold (Q3).

## Steps

**Mac.** Steps marked (P) run in a personal-account Claude session. Interactive prompts are driven through Python's `pty` and the transcript is pasted.

1. (P) `uv tool install --force erudition-mcp==0.8.0`, then `pytest -m smoke` against it.
2. (P) Run `erudition doctor --json` and `erudition doctor --scope tuncarp --json`. Both parse, and every ID is in `CHECK_IDS`.
   - Remove one linked work skill and rerun the scope run: `skills` is `fail` and the exit code is 1.
   - Run `erudition hook session-start --scope tuncarp`, the hook JSON on stdin, `CLAUDE_CONFIG_DIR` set to the work folder. Its `additionalContext` has `doctor (today): ❌ skills`.
   - Restore the skill and rerun both. Exit 0, and the hook output has no doctor line.
3. (P) Run `erudition access suggest shared/erudition < /dev/null`. It lists the zone note's links outside the zone with their kinds, and the personal ones are flagged. `git status` shows the manifest and lock unchanged.
4. (P) Create two throwaway zones:
   - `shared/smoke7a`: one note, `Smoke7/Source.md`, which links to a personal scratch note `Smoke7-Scratch/Personal.md` and to a note in the second zone.
   - `shared/smoke7b`: one note, which tuncarp is not granted.
5. (P) `erudition zone grant tuncarp shared/smoke7a read --yes`: the suggestions are listed and not applied. Then an interactive `erudition access approve` (pty):
   - Accept the `shared/smoke7b` read grant.
   - Decline the personal scratch note.
   - Accept the final diff, which shows both grants.

   Then check:
   - `~/.claude-work/.claude/CLAUDE.md` lists both zones.
   - `doctor --scope tuncarp --json` has `claude_md` `ok`, with no bootstrap.
   - `access show tuncarp` lists the scratch note under `Linked, not granted`.
   - Commit and push the vault.
6. (P) `erudition access export shared/smoke7a <tmp>` holds no `shared/smoke7b` note.

**Windows** (wingoat11). Install 0.8.0 and pull the vault while step 5's lock is approved.

7. Start a work-account T3 thread in the Erudition project. Its own session start is the first work session after the pull, so it re-renders CLAUDE.md. The thread:
   - reads `~/.claude-work/.claude/CLAUDE.md` with the file tools and confirms both zones are listed
   - runs `pytest -m smoke` with `env -u CLAUDE_CONFIG_DIR`
8. User-check, personal account on wingoat11: `erudition doctor --json` and `erudition doctor --scope tuncarp --json` parse.

**Revert** (Mac, P):

9. Remove both zones and tuncarp's two grants from the manifest by hand (there is no `zone remove`). Delete the throwaway notes, approve, commit and push. `access show tuncarp` matches what it showed before step 4.

## Files

**May touch:** board evidence, the throwaway zones and notes (gone after step 9).
**Must not touch:** real personal notes, other zones and grants.

**Depends on:** 07, and the user's 0.8.0 publish.
