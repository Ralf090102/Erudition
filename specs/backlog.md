# Backlog

- `erudition doctor --json`: machine-readable output. Deferred from v1: nothing consumes it yet.
- Automatic install of third-party skills from the manifest. Deferred from v1: `doctor` lists missing ones with their install command; installing other people's code unattended needs its own review.
- Obsidian install/verification in `bootstrap`. Deferred from v1: done twice per machine lifetime, by hand.
- Redaction module: planned into v3 (ticket 02).

## From v3 (deferred 2026-12-05)

- Nightly lint + size-budget report (Council 5 rank 4): Stop-time lint already surfaces new findings; revisit after 4 weeks of v3.
- Weekly stale-project report (rank 5): needs the digest's git data to settle first.
- Weekly/monthly synthesis from Logs: Council 5 "later".
- Codex sessions as a source: only once Codex is in use and its storage is verified.
- Baseline counter (`erudition digest --stats`: log-type requests and empty-Log days from transcripts): the success test can be counted by hand once; build it if it's needed twice.

## From the 2026-12-05 architecture review (needs the user)

Report: vault note `01-Projects/Erudition/Erudition-Architecture-Review.md`. Bugs it found are fixed (v3 Amendments); these are the decisions left.

- **Deepening candidates, pick one to grill for v4:** a `DailyNote` module (conditional v4 ticket 08; top recommendation: one section rule, lock, newline handling and atomic write for every Daily reader and writer), a `VaultContext` (config → manifest → interface loaded once; one rule for which vault a command binds to), a `SessionLedger` for digest state, per-step isolation across all hooks, and promoting the private helpers five modules share.
- **Atomic writes for authored Daily notes:** renders and state use temp + replace; `append_log_line` / pending truncate and rewrite in place. Replace is safer against a crash mid-write but changes the file identity Obsidian has open; needs a decision (and a Windows check with the note open).
- **`session_start_note` default** is `Memory/CURRENT.md` while the render target defaults to `CURRENT.md`; aligning it is a breaking change for vaults relying on the old default.
- **Pending lines without `^id`** (hand-added to `## Log (pending)`) are invisible to `list_pending` and keep the section alive; decide whether to support them or lint them.
- **Lock tests are single-process only:** add a multi-process test of the log lock and the digest run lock. Pulled into v4 (tickets 03, 04).

## Project brief at session start in code repos (raised 2026-12-05)

Today a session in a code repo (terminal or T3 Code) gets nothing from SessionStart (`hook session-start` prints `{}` outside the vault); the project's Eru note reaches it only through `/eru-catchup` or an `eru` tool call the model decides to make. Candidate: for a repo in `[automation.projects]`, inject a ~1 KB brief from `<P>.md` (Objectives Now, last 3 Decisions, the repo's next ready ticket from `specs/board.md`) plus that project's last 5 Log lines. Measure before and after: does the session pick up open work without being told? Eru v2.2 candidate; needs the user's go.

## From the 2026-12-05 council on archive and one-shot work (user approved)

Not before the Eru v2.1 4-week test reads out.
- **Correction mining:** have the digest flag correction rounds in a session ("user corrected X") and propose the matching `CLAUDE.md` rule or skill edit. Only if tagging correction rounds by cause shows a repeating pattern.
  - Evidence, 2026-12-06 (one-off read-only count, 347 typed user messages 2026-11-06 → 12-06, cue-word prefilter, hand-tagged): patterns with ≥ 3 occurrences on different days were "sounds AI / robotic / AI-ish" (writing and UI, 4) and stale state, i.e. done or dead items still listed open (PRICAI twice, dead job leads, a wrong Tuncarp claim, 4). Both already got source fixes by hand (global prose rule + `writing.md` + `design-system`; Eru v2's Log-as-event-store + rendered `CURRENT.md`), so the loop works when a person runs it. Below 3: "claimed fixed, user still sees it" (3, one session), Claude adding scope nobody asked for (3). The approach holds; the data is thin.
  - **Transcripts expire after 30 days** (Claude Code's default `cleanupPeriodDays`; the oldest left is 2026-11-06), so the raw data for this feature evaporated. Fixed 2026-12-06: `cleanupPeriodDays: 365` in Eru's `settings.fragment.json`, merged by bootstrap (Windows done; the Mac gets it on its next bootstrap). Transcripts from 2026-11-06 on are kept.
  - Design input (pstack `correct`, see the vault's `Pstack-Audit` note): fix a mistake class at the highest level that works (architecture, then types or lint, then tests, prose last), count a class after two occurrences, and prove each new check fails on a real past mistake.
- **`check.md` verdict files (ICM, Eru decision 2026-12-06):** a check writes `.erudition/checks/<name>.md`, line 1 `pass` or `fail: <why>`, line 2 timestamp + host; a fail stops the next step. Candidates: (1) the Stop hook reads the lint verdict (already in `lint.json`) and skips commit and push on new errors; (2) a digest batch check (Log format, unique `^id`, links resolve, no `deny_terms` hit) before lines reach `## Log (pending)`; (3) `CURRENT.md` shows every failing check, as it does lint. The walk test (`Eru/System/scripts/walk_test.py`) already writes `walk-test.md` in this format.
- **`search_notes` with the archive:** an optional switch to include `04-Archive/` (ranked below live notes). Only after a real search misses something that sat in the archive.
- Move the Daily section rules (`## Log`, `## Log (pending)` insert/find/drop) from `logline` and `pending` into `erudition/dailynote.py` (v4/08 built only the atomic write and read; the move is a pure refactor with no failing check behind it).
- Take over the writer lock at once when the pid in it is no longer running (v4/04: a writer killed while holding `.erudition/log.lock` blocks every Erudition writer for 30 s, the stale age). Needs a pid-alive check that is safe on Windows, where `os.kill(pid, 0)` terminates the process. The v4 bug sweep found the other direction too: the holder never refreshes the lock, so a slow holder (resolve_pending across many Dailies, each rename retrying up to 5 s) can pass 30 s and lose the lock to a second writer; refresh the lock's mtime while held, as the digest's heartbeat does (`logline.py` `file_lock`).
- Split candidates from v4/06's comment pass (each needed section banners to navigate): `lint.py` (parsing, rules, Stop hook, CLI), `render.py` (model, CURRENT.md, Dashboard.md), `server.py` (helpers, tools), `installed.py` (skills, MCP servers, plugins, hooks, CLIs).
- Mutation-survivor tests from v4/07 (375 survivors; each line is a behavior no test pins today, the rest are noted as equivalent in the v4 Amendments):
  - `pending.run` (the `erudition pending` CLI, 41 survivors): `approve`, `--all`, the day count and the usage exits have no test.
  - `sync_at_stop`: a `git commit` that fails for a non-lock reason while changes stay staged must return the warning (mutants `returncode != 0` and `== 1` survive).
  - `sync_at_session_start`: the behind count, the "Pulled N commit(s)" text and the `MERGE_HEAD` check run only on the happy path.
  - `unsafe_daily_lines`: the `git diff -U0 HEAD --` path and its `+++` filter are not pinned (an untracked-file test passes for both branches).
  - `logline._take_over_stale`: the branch where another writer refreshed the lock between the stat and the rename (rename back) has no test.
  - `append_log_line` keeps CRLF in a CRLF Daily note: tests read with universal newlines, so forcing CRLF or LF survives; assert on bytes.
  - `logline._resolves`: path-style links (`[[01-Projects/X/X]]`) and the `.obsidian`/`.erudition` exclusion are untested.
  - `pending._insert_pending` / `_drop_empty_pending`: blank-line placement around `## Log (pending)` (cosmetic, but Obsidian shows it).
- From the v4 bug sweep (minor, left open): `sync_at_stop` retries a commit that failed for a non-lock reason (a pre-commit hook rejection runs the hook 3 times; `git_utils.py` `_COMMIT_ATTEMPTS`); the MCP write tools turn an LF note into CRLF on Windows (`_write_vault_file` reads with `read_text` and writes with `newline=None`; pre-existing, the Log and pending writers keep each file's newline).
