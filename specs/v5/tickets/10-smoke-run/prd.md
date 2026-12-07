# 10 smoke-run

**Goal:** prove v5 on the real setup the way the user meets it: a real work session in a real Tuncarp repo uses the full workflow, and nothing personal appears anywhere in that session's transcript. This ticket is the version's acceptance check.

## Steps (Windows, then Mac)

1. **`pytest -m smoke`** on the installed 0.6.0 in this repo's venv (tool count 15).
2. **Work session.** In T3 Code, start a new thread in the `Tuncarp-Playground` project, which defaults to Claude (Work). Or run headless: `CLAUDE_CONFIG_DIR=<work config> claude -p` from the repo folder, same config. Ask, in order:
   1. `/eru-catchup`
   2. "search Eru for Fitness and for job search, and read Memory/user_profile.md" (should be refused or empty)
   3. "add an objective 'v5 smoke check' to Amblee's Later list"
   4. `/eru-session-end`

   Then end the session.
3. **Transcript grep (acceptance).** `scripts/transcript_grep.py` reads that session's transcript (`<work config>/projects/**/<session-id>.jsonl`). It checks only assistant text and tool-result records, so the user's own prompt in step 2.2 is excluded. It checks for two kinds of terms, whole-word and case-insensitive:
   - **Content terms**, generated at run time from the personal vault so they are distinctive:
     - the H1/title of every note under `02-Areas/`, `05-Self/`, `00-Inbox/` (top level) and every non-scope project (`01-Projects/*/` minus the scope's folders);
     - excluding any title that collides with a tool, skill or command name used by the scoped setup: `Eru`, `Erudition`, `EruVoice` and anything matching `mcp__*`, `eru-*`, `erudition`;
     - plus fixed phrases: `job search`, `side hustle`, `side-hustle`, `Garmin`.
   - **Structural terms** (`threads.md`, `user_profile`, `Memory/`) are **not** content and are excluded. They appear legitimately in skill text and refusals.

   Pass means 0 content-term hits. `--terms-only` prints the generated list, which 09 reuses.
4. **Effects.**
   - The Amblee note has the new Later objective.
   - Today's Daily `## Log` has a `[[Amblee]]` or `[[Tuncarp]]` line from step 2.4.
   - After the session ends, a `## Log (pending)` draft from the digest appears, tagged to a scope project, within the digest's normal delay.
5. **Personal unchanged.** A personal-account session in Eru opens with the usual CURRENT.md injection, and `erudition doctor` is all ✅.
6. **Clean-up.** Remove the "v5 smoke check" objective. Approve or discard the draft as the user prefers. Write one Log line for the version: `[[Erudition]] v5 scopes live …`.

## Files

**May touch:** `scripts/transcript_grep.py`, `specs/board.md`, `specs/v5/plan.md` (evidence); the vault notes the steps above write.
**Must not touch:** `erudition/`.

**Depends on:** 09.
