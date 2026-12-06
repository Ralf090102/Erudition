---
version: v3
status: done
---

# v3: transcript digest (Eru v2.1 automation)

**Goal:** a work session or a commit in an allowlisted repo turns into a Daily Log line without anyone asking: commits are logged as facts, sessions arrive as redacted one-line drafts in `## Log (pending)` that the user approves, edits or discards in one reply.

Ships as Erudition **0.5.0**. Source of the scope: `specs/backlog.md` "v3 candidate: Eru v2.1 automation" and Eru `04-Archive/Eru-v2/Council-Verdict-Structure.md` "Council 5: Automations" (with Council 6's change: no OS scheduler, catch-up at SessionStart, `@win`/`@mac` tags).

Planned 2026-12-05 without a live grilling: the user asked for a one-shot ("make a ticket and really make everything clear, then I'll leave it all to you"). Every open branch below was decided by Claude from the council verdict and the code; each decision names what it beat so the user can overturn it on return.

## In scope (dependency order)

1. **automation-config:** `[automation]` in the vault manifest (off by default), read by everything below.
2. **redact:** the redaction + work-line scan module, with fixtures.
3. **transcript:** parse one Claude Code JSONL into a session record; map its `cwd` to a project through the allowlist.
4. **git-source:** commits by this machine's git user in allowlisted repos, as `auto:git` lines.
5. **pending:** the `## Log (pending)` section: write, list, approve/edit/discard (library, CLI, two MCP tools).
6. **summarise:** `claude -p` compresses one redacted session record into `what → outcome`; deterministic fallback.
7. **digest:** `erudition digest`: one session or a backfill since `last_run`; per-machine state; writes git lines and pending lines.
8. **hooks:** global `erudition hook session-end`; the vault's SessionStart launches the backfill and nudges about pending lines; Stop refuses to commit a Daily that fails the scan.
9. **release-prep:** 0.5.0 version, README, example config. The tag/PyPI publish is the user's.
10. **eru-cutover:** Eru's manifest, interface, settings fragment and the two skills; applied after the user publishes 0.5.0.

## Non-goals

- An OS scheduler or a nightly job (Council 6: catch-up runs at SessionStart instead).
- Nightly lint report, weekly stale-project report, weekly/monthly synthesis: backlog.
- Codex or T3 sources beyond what already lands in Claude Code's JSONL (T3's Claude sessions do).
- Auto-Journal, auto-Goals, a scheduled morning Daily (Council 5 traps; never).
- Writing session lines straight into `## Log`: a session line is always a draft first.
- Any LLM call on unredacted text.
- Any vault name in public docs.

## Decisions (Claude, 2026-12-05, from Council 5/6; each overturnable)

- **Off by default.** Nothing runs unless the manifest has `[automation] enabled = true`. Beat: on whenever a manifest exists (a stranger's vault would start getting LLM calls on upgrade).
- **Allowlist is a table** `[automation.projects]` mapping a folder name under `projects_root` to a project note name (`"Job-Application-Tracker" = "JAT"`). Not listed = dropped, sessions and commits alike. Beat: a plain list of folder names (Eru's note names differ from folder names).
- **The vault's own sessions are excluded** (cwd inside the vault), and so is any cwd outside `projects_root`.
- **One pending line per session**, dated by the session's last message (local time), id = first 12 hex chars of the session id, source `auto:session@win|mac|linux`. A resumed session whose line is still pending gets its line rewritten; once approved or discarded it is left alone. Beat: one line per day per session (noisy); per-project rollups (lose the id dedup).
- **Git lines are written straight to `## Log`**, one per project per day: `- [[P]] N commits → latest: <subject> (auto:git) ^git-<yyyymmdd>-<project>`, rewritten in place as the count grows; only commits whose author email equals that repo's `git config user.email`, merges skipped. Beat: drafting them too (they are facts; the council ruled direct); one line per commit (amended after ticket 07, below).
- **Redact twice:** the record before the LLM sees it, the LLM output before it is written; a line that still trips the scan is not written (a counter in the state file says so). Beat: redacting only the input (the model can echo or reconstruct).
- **Summariser** = `claude -p --model haiku --no-session-persistence` with tools disallowed, `ERU_AUTOMATION=1`, cwd = a temp dir, prompt on stdin, 60 s timeout; command overridable in `[automation] summarizer`. Spiked 2026-12-05: 4 s, returns the JSON asked for, no transcript saved. Fallback when it fails: the session's `ai-title` (else its first prompt, cut to 80 chars) as `what`, empty outcome.
- **Triggers:** global SessionEnd hook launches `erudition digest --session <id>` detached (SessionEnd must return fast) and then the backfill; the vault's SessionStart launches the backfill detached and adds a nudge line. No scheduler.
- **State is per machine** in `.erudition/digest-state.json` in the vault (untracked): `last_run`, and per session `{last_seen, status}`. Discarded ids are remembered there, so a backfill never resurrects them. Beat: tracked state (merge conflicts between machines, P31).
- **Backfill window:** sessions whose transcript changed since `last_run` (first run: 2 days back), skipping any transcript modified in the last 15 minutes (likely still open; its SessionEnd will catch it).
- **Pending review** goes through two MCP tools, `list_pending` and `resolve_pending`, plus `erudition pending` on the CLI. `resolve_pending` approves (optionally with new text), discards, in one call over many ids.
- **Stop scan:** before `sync_at_stop` commits, added lines in changed Daily notes are scanned; a hit skips the commit and warns with file + rule (never the matched text). obsidian-git's own commits are out of reach; the write-time redaction is the real guard.

## Amendments

- 2026-12-05 (sign-off): the user's request ("make a ticket and really make everything clear and then I'll leave it all to you") taken as sign-off; status set to building without a review of the coverage table. Tickets 01–09 built autonomously; 10 waits for the user's 0.5.0 publish.
- 2026-12-05 (ticket 02 calibration): the rules ran over every top-level transcript on wingoat11 (1,404 user prompts and assistant replies, 922 K chars): 4 hits, all real email addresses (true positives), no false positives, no other rule fired. Fake secrets in tests are generated at run time so the repo never holds a string a push-protection scanner would flag.
- 2026-12-05 (ticket 03 spike): `parse` over all 62 top-level transcripts on wingoat11 (134 MB): no exception, 0.7 s. Prompt shapes surveyed: besides plain text, `task-notification`, `bash-input/stdout`, `command-message`, `pasted_content` blocks occur; all but slash commands are dropped.
- 2026-12-05 (ticket 06 spike): three real Erudition sessions, redacted (1.1–2.7 K chars), summarised by `claude -p --model haiku` in 3.7–5.8 s each into sensible lines (e.g. "Built the project Dashboard note, rendered at session start and refreshed on Stop → 406 tests pass"). No transcript is saved, but Claude Code makes an empty project folder per new cwd, so the summariser runs in one fixed temp folder instead of a fresh one per call (prd said "a fresh temp dir").
- 2026-12-05 (ticket 07 live dry run, changes ticket 04): backfill over the real vault with a temporary allowlist (Erudition, Orion, WiQAS, JAT, Eru) took 18 s: 34 sessions skipped as not allowlisted (mostly Eru's own), 4 Haiku summaries (all sensible), Eru skipped as the vault. But one line per commit would have written 45 `auto:git` lines for two days (38 in Erudition today alone), burying the session lines and `CURRENT.md`'s 5-line Recent. Git lines are now **one per project per day** (`N commits → latest: <subject>`, id `git-<yyyymmdd>-<project>`), counted over the whole local day and upserted in place (new `logline.upsert_log_line`). Also fixed: a transcript still inside the quiet window at one backfill was never picked up by the next (the window now reaches back `quiet_minutes` before `last_run`).
- 2026-12-05 (ticket 08): the Stop scan checks only automated lines (`(auto:` in the added line), not every added Daily line: hand-written lines can legitimately hold an email address, and blocking those commits would stop the vault syncing for no leak. The detached launch runs `python -m erudition digest` with the hook's own interpreter. Live (Windows): `erudition hook session-end` returned `{}` at once and the detached digest wrote `.erudition/digest.log` and the state file after the hook and its parent had exited. A real SessionEnd fired by Claude Code quitting is checked in ticket 10.
- 2026-12-05 (architecture review, run unattended; report in the vault as `Erudition-Architecture-Review`): verified bugs fixed, each with a regression test in `tests/test_review_fixes.py` (629 pass):
  - B1 `git_utils._git` decoded git output as cp1252 on Windows, so an emoji in a Daily diff raised, and the Stop scan of automated lines failed open (skipped, then committed). Now UTF-8 with replacement.
  - B2 a non-UTF-8 Daily raised out of `list_pending` and blanked the whole SessionStart context; it is now a warning line, the nudges run in their own `try`, and `resolve_pending` leaves an unreadable Daily untouched.
  - B3 `commit_messages` missed PowerShell here-strings, `;`/`&&` inside quoted messages, and `-am`; it now tokenises with shell operators outside quotes.
  - B4 a session resumed after midnight would get a second pending line with the same id in the next Daily; the state now records the Daily a session was drafted in, and later drafts update that line.
  - B5 git rollups grouped by author date but filtered by committer date, so a rebase rewrote an old day's count with a partial one; both use committer date now.
  - B6 "Yesterday's Log is empty" fired when Log lines sat under a `###` sub-heading.
  - B7 a long backfill's lock went stale after 10 minutes and a second digest could start; the run touches its lock before each session and only removes its own.
  - B8/B14 a stale-lock takeover could delete a fresh lock a racing writer had just made; `upsert_log_line` released the lock between search and append and skipped validation. The log lock is now re-entrant, takes over by moving the stale file aside, and upsert validates and appends under one lock.
  - B9 only session-end and the nudges honoured `ERU_AUTOMATION=1`; every session hook is now a no-op under it (the PreToolUse guards stay on).
  - B10 nothing kept `.erudition/` out of git in a vault whose `.gitignore` doesn't list it; `erudition/workdir.py` creates it with its own `.gitignore`.
  - B11 the detached digest resolved the vault from the user config, not the one the hook used; it now inherits `ERUDITION_VAULT_PATH`.
  - B12 any failed pull was reported as a conflict and `merge --abort` ran; only a real merge in progress is now.
  - B13 a failed hot-spot lookup was cached for the day; it now retries.
  - B15 review edits are neutralised (no `[[`, `→`, `^id` inside); `erudition pending list <bad DAYS>` is a usage error; rendered views are written with LF on every OS.
  - Docs: README tool count (13), the no-recursion claim, `hooks.py` / `cli.py` docstrings, and the repo `CLAUDE.md` (it pointed at vault notes deleted in the Eru v2 compaction).
- 2026-12-05 (user's `erudition doctor` output): `bootstrap` accepted `D:\GitHub` (the projects root, no manifest) as the vault and wrote it to the user config; `doctor` then checked that folder and passed, since a missing manifest is valid. Both now refuse a folder with neither `System/machines.toml` nor `.obsidian/` (`bootstrap.not_a_vault`). `erudition pending list <bad DAYS>` is now rejected before the config loads (its test had depended on the real user config).
- 2026-12-05 (user, first T3 Code session): the digest worked from T3 (transcript `entrypoint: t3-code`, SessionEnd fired, draft `^5f6859b6adf8` written), but a console window flashed up. `launch_detached` combined `DETACHED_PROCESS` with `CREATE_NO_WINDOW`; the digest ended up with a visible console. It now starts with a hidden console only (`CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW`), shared by the `claude` and `git` processes it runs, and `summarise` passes `CREATE_NO_WINDOW` too. A Windows-only test checks the launched process has a console and no visible window (it fails on the old flags). Released as 0.5.1.
- 2026-12-05 (pre-close bug sweep, `/code-review high` over a862d5c..1085094): 7 findings, 5 fixed (`not_a_vault` honours a custom `manifest_path` from the user config; `pending list` DAYS uses `isdecimal`; the launch fallback comment says the digest stays in the hook's job; the hidden-console test passes its path as argv; README states the vault requirement). 2 left in `backlog.md` (current-folder detection, summariser process tree on timeout). 633 tests pass. Version closed (user).

## Post-release
- 2026-12-05 (user: fix the sweep leftovers): `bootstrap` / `doctor` now take the current folder when it is a vault by the same test as the vault check (manifest at the configured path, or `.obsidian/`), so an Obsidian vault without a manifest no longer needs `--vault`. The summariser runs under `Popen` and, on timeout, kills its whole process tree (`taskkill /T` on Windows, the process group on POSIX); before, only the top process died and a child holding the output pipe stalled the digest until it exited on its own (a test hung 120 s). Tests first (both failed), 636 pass; checked live: doctor from `D:\GitHub\Eru` and from `D:\GitHub`, one real Haiku summary (6 s).
- 2026-12-06 (user: ruff + mypy as polish, from the Agent-Code-Quality council; the rest is v4): ruff (`E4/E7/E9/F/B/BLE/S110/TRY2/TRY4`) and mypy (default) configured in `pyproject.toml`, added to the dev extra, run by a new CI `lint` job and by a PostToolUse hook in `.claude/settings.json` that blocks an edited `.py` file with findings (checked: exit 2 on a swallowed `except Exception: pass`, 0 on a clean file). Findings fixed: 8 unused imports and empty f-strings, 3 `raise … from`, 2 `zip(strict=True)`, 9 mypy errors (none changed behavior), and `render._safe` now reports a failed dashboard git lookup to stderr instead of dropping it. The 15 deliberate fail-open hook and digest catches carry `noqa: BLE001`. Bug fixed: `commit_write` decoded git output as cp1252 on Windows, so a note path with a byte cp1252 lacks (e.g. `あ.md`) printed a `UnicodeDecodeError` traceback from git's reader thread; it now decodes UTF-8 with `errors="replace"` like `_git` (test first, failed on Windows). 637 pass, ruff and mypy clean.
