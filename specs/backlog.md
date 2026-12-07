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
- Take over the writer lock at once when the pid in it is no longer running (v4/04: a writer killed while holding `.erudition/log.lock` blocks every Erudition writer for 30 s, the stale age). Needs a pid-alive check that is safe on Windows, where `os.kill(pid, 0)` terminates the process.
- Split candidates from v4/06's comment pass (each needed section banners to navigate): `lint.py` (parsing, rules, Stop hook, CLI), `render.py` (model, CURRENT.md, Dashboard.md), `server.py` (helpers, tools), `installed.py` (skills, MCP servers, plugins, hooks, CLIs).

## Orchestrator digest (council 2026-12-06, user approved for the backlog)

Idea: a bot that takes over choosing and dispatching work, and asks the user to approve from their phone. The council turned it down as an autonomous orchestrator because of approval fatigue, a priority call based on sparse notes, and the freeze. Instead it proposed a v5 candidate that starts only after the v2.1 4-week test reads out.
- **Brain:** a daily scheduled task reads `### Now` across project and area notes plus open PRs (`gh`) and writes 3 ranked proposals. It is read-only, with no code access and no sessions.
- **Mouth:** one daily message ("Now: A, B. Ready to merge: PR #12. Reply 1/2/merge"). It is silent otherwise.
- **Hands (later):** a reply starts one thread for that item under the existing rules (branch, PR, merge waits for the user). A failure or stall comes back as a message.
- **Ship order:** Brain + Mouth only, for a month. If fewer than half the proposals would be approved, fix the ranking before adding Hands. If the user taps "go" without reading, Hands has earned its place.
- **Required ticket, threat model:** a sender allowlist and a protected bot token; reply IDs bound to one item, with expiry and no replay; prompt injection from `00-Inbox/`, scraped notes and PR or issue text becoming proposals; the privacy of vault content passing through Telegram or n8n servers.
- Note: the existing `list_pending`/`resolve_pending` queue holds only pending Log lines. Using it as the approval store would mean extending it.

## `append_to_note` splits lists (found 2026-12-07)

- `append_to_note` always leaves one blank line between the existing text and the appended text (`erudition/server.py`, `appended()`). Appending list items to a note that ends in a list (e.g. a decision line to `Eru-Decisions.md`) leaves a blank line inside the list; it happened twice on 2026-12-07 and was fixed by hand both times.
- Candidate fix: when the existing text ends in a list item and the appended text starts with one, join them with a single newline. Test it first against both cases: list onto list (no blank line), and prose onto anything (blank line kept).

## Nested project folders are invisible to the model (found 2026-12-07)

- The user groups employer projects under one folder: `01-Projects/Tuncarp/Tuncarp.md` indexes `01-Projects/Tuncarp/Amblee/Amblee.md` and `01-Projects/Tuncarp/Amblee-Rewrite/Amblee-Rewrite.md` (decision in the vault's `Tuncarp.md`).
- `render.py` builds projects from `<projects>/<name>/<name>.md` only (`_child_folders`, about line 168), so nested projects never reach `Dashboard.md`, `CURRENT.md` or the hot spots. Lint's L13 (`_project_folders`) also looks one level deep. The interface location pattern is `01-Projects/*/{folder}.md`, although `interface.py` already supports `**`.
- Candidate fix: a project is any `<dir>/<dir>.md` under `<projects>` up to two levels deep, and a parent project such as `Tuncarp` lists its children. Test it first: nested child rendered, parent still rendered, L13 quiet when the parent note exists, no double count.
- Workaround until then: `Memory/threads.md` carries a Tuncarp line, and `Tuncarp.md` is the index.
