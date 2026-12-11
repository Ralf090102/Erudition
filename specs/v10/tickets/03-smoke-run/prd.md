# 03 smoke-run

The new prompt and flags on the real `claude` CLI, the way an installed copy runs them. Steps 1–2 run before the release from the build branch; steps 3–4 run after it on the real vault.

**Shell note for this machine's work account:** the git-guard refuses any Bash command that names `machines.toml`; the temp manifest is written and edited with the Write/Edit tools. **Privacy:** the board gets commands, counts, model ids and doctor lines; never real draft text (steps 3–4) or session content.

## Behaviour

1. **Real CLI, temp vault (build branch, before the release).** A temp vault shaped like `tests/test_digest.py`'s fixture: a manifest naming this machine's host key with `projects_root` and one allowlisted project folder, `[automation] enabled = true` and no `summarizer` key (the default), and one synthetic transcript for a session in that folder, written for the smoke in the fixture's JSONL shape (an invented small session: a prompt asking for a fix, a file edit, a commit with a made-up short sha, a final reply; no real session text). From a shell with `env -u CLAUDE_CONFIG_DIR ERUDITION_VAULT_PATH=<temp vault>` (the digest is personal-only; the summarizer then uses this machine's personal login, as a personal session's draft does): `uv run erudition digest --session <id> --transcript <path> --dry-run --json`. The dry run still calls the summarizer. Pass: `llm == 1`, `fallback == {}`, `refused == []`, `errors == []`, exactly one `would_write` entry containing ` pending: ` (a synthetic line, so it may be pasted; the project folder needn't be a git repo, and an `auto:git` entry, if any, is ignored).
   - The served model: the same argv the digest runs (default summarizer plus `_command`'s additions), with `--output-format json` in place of `text`, on `PROMPT.format(...)` for that record, from the same shell: `modelUsage` has exactly the key `claude-haiku-5-5` (the id every eval row recorded; plan D3) and `is_error` is false. A different key stops the ticket and goes to the owner (D3's fallback: pin the id).
2. **The broken variant (same shell and vault).** Set `summarizer = "claude -p --model haiku --safe-mode-bogus"` in the temp manifest: the dry run reports `llm == 0`, `fallback == {"summarizer exited 1": 1}`. `env -u CLAUDE_CONFIG_DIR uv run erudition doctor --vault <temp vault>` shows `⚠️ summarizer: claude --help doesn't list --safe-mode-bogus …` (doctor ignores `ERUDITION_VAULT_PATH`; `--vault` keeps the real vault's doctor cache untouched). Remove the key: doctor shows `✅ summarizer: claude -p --model haiku --no-session-persistence --safe-mode --tools=`. So an unsupported flag shows in the digest's report and in doctor.
3. **Mac, real vault (personal account, after the release).** The vault pin moves to 0.11.0 and `erudition upgrade` installs it. Read the manifest's `[automation]`: if it sets `summarizer`, the owner either removes it (to take the new default) or keeps it on purpose; the board records which. `erudition doctor --json` → the `summarizer` record is `ok`. Then one session in an allowlisted repo ends (the `session-end` hook digests it with 0.11.0): `.erudition/digest.log`'s line for that run reads `summariser: N llm, 0 fallback` with N ≥ 1 and a pending draft is written. (A dry run on that session afterwards would report it `unchanged`, so the hook's own log line is the check.) The owner reads two or three new drafts (User-check; their text stays off the board).
4. **wingoat11 (after the release).** The owner installs 0.11.0 from a plain terminal with every Claude session closed (`uv tool install --force erudition-mcp==0.11.0`), then bootstrap. Then a personal-account session on that machine (a delegate, or the owner) runs `erudition doctor --json` (`summarizer` `ok`), `erudition doctor --scope tuncarp --json` (`failed: false` or only the known warns), and, after one session in an allowlisted repo has ended there, the `digest.log` line for that run (`summariser: N llm, 0 fallback`, N ≥ 1). This is the first run of the real node CLI through the npm `.cmd` shim with `--tools=` (plan D7; the `cmd.exe` hop itself is covered by 01's Windows test).

## Non-goals

Re-running the eval; judging draft quality beyond the owner's read in step 3.

## Data, state, persistence

Steps 1–2 touch only the temp vault. Steps 3–4 write real pending drafts through the normal digest.

## UI states; edge cases

- An old CLI on either machine: doctor's `❌ summarizer` is the expected sight; `claude update`, then rerun.
- Steps 3–4 can't run from the work account (`digest` and `upgrade` are personal-account commands).
- The hook's run also backfills, so its log line may count more than one session; the check is `0 fallback` with `llm ≥ 1`.

## Files

**May touch:** `specs/board.md` (evidence), `specs/v10/plan.md` (Amendments). Temp files under the scratchpad.

**Must not touch:** code, tests, README.

## Depends on

01 (steps 1–2); 02's release (steps 3–4).
