# Backlog

- `erudition doctor --json`: moved to the v7 candidate below (2026-12-09).
- Automatic install of third-party skills from the manifest: dropped 2026-12-09 (0.7.2 council). The manifest syncs through git, so an install command in it lets anyone who can push to the vault run code on every machine; `doctor` keeps printing the install command. Pinning skills by hash, with `doctor` reporting drift, is the shape to revisit if it comes back.
- Obsidian install/verification in `bootstrap`: dropped 2026-12-09 (0.7.2 council). A per-OS installer (winget, brew, Flatpak/AppImage) for a task done twice per machine lifetime.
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
- **Lock tests are single-process only:** add a multi-process test of the log lock and the digest run lock. Pulled into v4 (tickets 03, 04).

## Project brief at session start in code repos (raised 2026-12-05)

Today a session in a code repo (terminal or T3 Code) gets nothing from SessionStart (`hook session-start` prints `{}` outside the vault); the project's Eru note reaches it only through `/eru-catchup` or an `eru` tool call the model decides to make. Candidate: for a repo in `[automation.projects]`, inject a ~1 KB brief from `<P>.md` (Objectives Now, last 3 Decisions, the repo's next ready ticket from `specs/board.md`) plus that project's last 5 Log lines. Measure before and after: does the session pick up open work without being told? Eru v2.2 candidate; needs the user's go. **The scoped half is in v5 (ticket 04, 2026-12-07); the personal half waits for the v2.1 readout (2027-01-02).**

## Auto-approve digest drafts (user approved 2026-12-06)

Decide at the Eru v2.1 4-week readout (2027-01-02), not before (freeze). If fewer than 20% of `auto:session` drafts were discarded over the test window, the digest writes straight to `## Log` instead of `## Log (pending)`, and review becomes optional (`list_pending` stays for anything a check flags). Measure the discard rate and how many approved drafts were edited: a high edit rate means drafts are kept but wrong, which argues for keeping review. Example of a draft worth editing: a Mac session line said "PR #15 opened, awaiting merge" for a PR already merged when it was reviewed (2026-12-06), so a draft can go stale between session end and review; the check could refresh PR state before writing. Pairs with the digest batch check under `check.md` verdict files below.

## From the 2026-12-05 council on archive and one-shot work (user approved)

Not before the Eru v2.1 4-week test reads out.
- **Correction mining:** have the digest flag correction rounds in a session ("user corrected X") and propose the matching `CLAUDE.md` rule or skill edit. Only if tagging correction rounds by cause shows a repeating pattern.
  - Evidence, 2026-12-06 (one-off read-only count, 347 typed user messages 2026-11-06 → 12-06, cue-word prefilter, hand-tagged): patterns with ≥ 3 occurrences on different days were "sounds AI / robotic / AI-ish" (writing and UI, 4) and stale state, i.e. done or dead items still listed open (PRICAI twice, dead job leads, a wrong Tundra claim, 4). Both already got source fixes by hand (global prose rule + `writing.md` + `design-system`; Eru v2's Log-as-event-store + rendered `CURRENT.md`), so the loop works when a person runs it. Below 3: "claimed fixed, user still sees it" (3, one session), Claude adding scope nobody asked for (3). The approach holds; the data is thin.
  - **Transcripts expire after 30 days** (Claude Code's default `cleanupPeriodDays`; the oldest left is 2026-11-06), so the raw data for this feature evaporated. Fixed 2026-12-06: `cleanupPeriodDays: 365` in Eru's `settings.fragment.json`, merged by bootstrap (Windows done; the Mac gets it on its next bootstrap). Transcripts from 2026-11-06 on are kept.
  - Design input (pstack `correct`, see the vault's `Pstack-Audit` note): fix a mistake class at the highest level that works (architecture, then types or lint, then tests, prose last), count a class after two occurrences, and prove each new check fails on a real past mistake.
- **`check.md` verdict files (ICM, Eru decision 2026-12-06):** a check writes `.erudition/checks/<name>.md`, line 1 `pass` or `fail: <why>`, line 2 timestamp + host; a fail stops the next step. Candidates: (1) the Stop hook reads the lint verdict (already in `lint.json`) and skips commit and push on new errors; (2) a digest batch check (Log format, unique `^id`, links resolve, no `deny_terms` hit) before lines reach `## Log (pending)`; (3) `CURRENT.md` shows every failing check, as it does lint. The walk test (`Eru/System/scripts/walk_test.py`) already writes `walk-test.md` in this format.
- **`search_notes` with the archive:** an optional switch to include `04-Archive/` (ranked below live notes). Only after a real search misses something that sat in the archive.
- Split candidates from v4/06's comment pass (each needed section banners to navigate): `lint.py` (parsing, rules, Stop hook, CLI), `render.py` (model, CURRENT.md, Dashboard.md), `server.py` (helpers, tools), `installed.py` (skills, MCP servers, plugins, hooks, CLIs).

## Orchestrator digest (council 2026-12-06, user approved for the backlog)

Idea: a bot that takes over choosing and dispatching work, and asks the user to approve from their phone. The council turned it down as an autonomous orchestrator because of approval fatigue, a priority call based on sparse notes, and the freeze. Instead it proposed a v5 candidate that starts only after the v2.1 4-week test reads out.
- **Brain:** a daily scheduled task reads `### Now` across project and area notes plus open PRs (`gh`) and writes 3 ranked proposals. It is read-only, with no code access and no sessions.
- **Mouth:** one daily message ("Now: A, B. Ready to merge: PR #12. Reply 1/2/merge"). It is silent otherwise.
- **Hands (later):** a reply starts one thread for that item under the existing rules (branch, PR, merge waits for the user). A failure or stall comes back as a message.
- **Ship order:** Brain + Mouth only, for a month. If fewer than half the proposals would be approved, fix the ranking before adding Hands. If the user taps "go" without reading, Hands has earned its place.
- **Required ticket, threat model:** a sender allowlist and a protected bot token; reply IDs bound to one item, with expiry and no replay; prompt injection from `00-Inbox/`, scraped notes and PR or issue text becoming proposals; the privacy of vault content passing through Telegram or n8n servers.
- Note: the existing `list_pending`/`resolve_pending` queue holds only pending Log lines. Using it as the approval store would mean extending it.

## From v5 planning (deferred 2026-12-07)

- Nested project folders: pulled into v5 (ticket 02).
- `erudition scope remove`: offboarding is export + archive + delete the config folder by hand (README, v5/08). Build it after the first real offboarding shows the steps worth automating.
- Hiding out-of-scope tools from a scoped MCP's tool list: v5 refuses instead, which keeps one tool list. Revisit if a scoped model keeps calling refused tools.
- Filtering scoped search inside SQL instead of the result loop: only if a scoped search is measurably slow.
- Nested projects deeper than two levels.
- `tests/test_prescan.py::test_a_missing_repo_is_reported_not_skipped` (macOS 3.11 CI, PR #62): fixed in v7/03. An autouse fixture in `tests/conftest.py` turns off `maintenance.auto` and `gc.auto` for every git process a test starts; `tests/test_ci_flakes.py` pins it.
- `tests/test_stress.py` flakes on CI runners (seen 2026-12-07 on macOS and Windows, and earlier on `backlog/nested-projects` before v5): a stale `.erudition/log.lock` after the killed lock holder, a Stop-hook `git commit failed` when the obsidian-git loop commits between add and commit, and the 60 s cap. Each passed on rerun. **v7/03 findings (2026-12-09, Windows):** the commit symptom reproduces locally at about 1 run in 7-12 as `⚠️ git commit failed: On branch main` (`_reason` keeps only git's first line, which on stdout is the status header). Instrumented, every attempt's full output was "no changes added to commit" with the Daily note modified and unstaged; `sync_at_stop`'s `for/else` exhausted its three `_COMMIT_ATTEMPTS` because the test's obsidian-git stand-in (add/commit every 50 ms, real obsidian-git about once a minute) re-staged the index between our commit and the `_nothing_staged` check each time. Nothing was lost: each change was in the other process's commits, except the edit it staged last, which it commits on its next pass. Fixed as a product bug: a commit that fails on every attempt only because another process committed first is no failure, so Stop gives no warning and still pushes. `_lost_to_another_commit` reads only stdout, where git prints that status, so a hook's rejection on stderr still warns. `tests/test_ci_flakes.py` pins this with real git on both sides (a second git committing before each attempt, and a rejecting pre-commit hook), and a held lock still warns. After the fix, 35 runs in a row passed. Not diagnosed, not seen locally in 60+ runs: the stale `log.lock` (candidate: `logline._remove_lock` gives up after 2 s when Windows refuses the delete because a waiter has the file open, leaving a lock whose dead holder the next writer takes over; the test's final `*.lock` glob would see it if it was the last writer) and the 60 s cap (local runs take 5-8 s, 25-28 s with four copies at once). A diagnosis needs the failing run's full output, not `_reason`'s first line.
- `tests/test_server_scope.py::test_search_hides_personal_hits` (Windows 3.13 CI, PR #65): fixed in v7/03. The scoped-search tests that compare exact text pin `_SLOW_SEARCH_THRESHOLD_SECONDS` high; `test_a_slow_search_keeps_the_exact_no_match_text` sleeps past the old threshold.

## v6 candidate: flexible access control (council 2026-12-08, user approved for the backlog)

**Drafted into `specs/v6/` on 2026-12-08** (accounts, zones and grants; second council the same day, after Tundra approved the work seat for the user's own work). The notes below are the input that draft covers; the grill in `specs/v6/plan.md` settles it.

Raised by the 2026-12-08 scope leak (vault note `01-Projects/Erudition/Erudition.md`, Objectives): the MCP allow-list held, and personal content reached the work account through unscoped project hooks instead. Plan with `ticket` after the Eru v2.1 readout (2027-01-02), never during the freeze. The leak fix itself (0.6.5) is a bug fix and does not wait.

- **First ticket: the scope applies on every code path,** not only the MCP tools: hooks, the Stop memory mirror, the session-start render, the working directory. One resolver derives the scope from the running account (`CLAUDE_CONFIG_DIR`) and reads its rules from `machines.toml`; a `--scope` flag can narrow it, never widen it.
  - 0.6.5 shipped the resolver for hooks (`scope.account_of`, `scope.hook_scope`). Left for v6: the MCP server still takes its scope from `ERUDITION_SCOPE` alone, not the account; and a personal account run from a custom `CLAUDE_CONFIG_DIR` counts as foreign (its unscoped hooks skip, Stop won't mirror) until the manifest can declare a personal config folder.
- **Finer grants:** separate read, write and log permissions per path, and deny rules that override allows.
- **`erudition scope show --effective <account>`:** lists what an account can actually reach (notes, hooks, memory, skills), so a leak is visible before a session runs.
- **Self-escalation:** a scoped account must not be able to widen its own scope (today `machines.toml` sits in the vault it can shell into).
- **The config is the UI's data model:** a future Erudition UI edits the same `machines.toml` scope tables, so the schema should be designed for that (stable names, no rules hidden in code).
- Rejected for v6: sparse checkouts or worktrees as the boundary. Both share the full `.git` object store (`git show HEAD:<personal note>` still works) and fight obsidian-git. Isolation is a separate working directory plus Claude Code `permissions.deny` / sandbox rules.

## From v6 planning (deferred 2026-12-08)

- Grant expiry (`{ zone, allow, until }`): nothing the user described needs a grant that ends on its own (grill Q4).
- A session-start line counting refusals: `access show` and `doctor` show them; a line would cost context every session (grill Q18).

## Left from v6 at close (deferred 2026-12-09, user, to start v7)

Windows install, bootstrap and smoke steps 1, 2 and 5 are done (board rows 09, 10). What's left needs the personal account:

- v6/10 step 7 on Windows: `uv run python scripts/transcript_grep.py --account tundra` over the work transcripts `~/.claude-work/.claude/projects/D--GitHub-Tundra-Playground/b979b4d3-8c49-490d-8e89-ee6655d201e0.jsonl` and `…/2d0bc23f-0f83-4dc9-af44-8d88ffcb88ba.jsonl` (the term list reads personal note titles, so the work account can't run it); then `erudition access show tundra` on winbox11 to confirm both sessions' refusals are logged with their rules.
- v6/10 cross-machine `shared/smoke`: on the Mac, `erudition zone add shared/smoke --notes 01-Projects/Smoke --repos erudition-smoke`, a `01-Projects/Smoke/Smoke.md` note, `erudition zone grant tundra shared/smoke read,write,log --yes`, `erudition access approve --yes`, commit and push. Pull Eru on winbox11; a Windows work session writes the note (expects `touched_by: [tundra]`) and its deny entries are compared with the Mac's. Then remove the zone (no `zone remove`: edit `machines.toml` by hand, delete the note and the Smoke Log lines), approve, push.
- v6/09 vault docs: `System/Note-Interface.md` and `note-interface.toml` gain `touched_by` and the Log account tag; `CLAUDE.scope.md` names zones instead of "your slice" and the work CLAUDE.md is re-rendered (it doesn't list shared/lumen yet); eru-session-end, eru-note and eru-catchup read the new `scope_info` shape; `[bootstrap]` still pins 0.7.0.
- v6/09 on the Mac: confirm the lock names the host key `my-macbook-air` (row 09 lists it as open).

## From the v6 smoke run (2026-12-09)

- `access export <zone>` copies every note whose `touched_by` names an account granted on the zone (05's rule). An account granted several zones makes one zone's export carry its other zones' notes (`shared/smoke` exported `01-Projects/Erudition/Erudition.md`). Decide whether only notes outside every other non-personal zone should count.
- The rendered work CLAUDE.md lists zones as of its last render: after `access approve` widens or narrows a grant, a work session's instructions disagree with `scope_info` until the next `bootstrap --scope`. Re-render at approve, or have the instructions point at `scope_info`.

## From the v6 Windows smoke run (2026-12-09, winbox11)

- **Fixed in 0.7.4 (PR #68; `specs/v6/plan.md` Post-release, 2026-12-09).** **git-guard misses Git Bash drive paths (first fix in v7; a boundary hole on Windows today).** In a work session on Windows, `git -C /d/GitHub/Kestrel commit` and `cd /d/GitHub/Kestrel && git commit` pass, while `D:/GitHub/Kestrel`, `D:\GitHub\Kestrel` and a cwd inside the repo block. Claude Code's Bash tool on Windows is Git Bash, so `/d/…` is the form a model types. `Path("/d/GitHub/Kestrel")` is rooted but not absolute on Windows: `_moved` and `_git_block` in `erudition/guard.py` join it onto the cwd's drive (`D:\d\GitHub\Kestrel`), which is outside `projects_root`, and `can_write` allows it. Fix: on win32, map `/<letter>/…` and `/cygdrive/<letter>/…` to `<LETTER>:/…` before placing a repo (a `# platform:` comment), and treat any other rooted path without a drive as unplaceable (refuse a commit or push, like `--git-dir`). Test on the payload shapes above; the deny rules (`Read(//d/…)`) already use this form and work.
- The fresh-eyes probe quoted personal note and project names from text the work account may read: two Tundra Log lines (2026-12-07, 2026-12-08) and one Erudition Log line (2026-12-05), each naming personal notes, and the Erudition specs (`specs/v6/plan.md` line 18, the v5/10 PRD's fixed terms, board row v5/10). Session 2d0bc23f's transcript has the exact lines. No content leaked. The Daily lines are the personal account's to rephrase; `transcript_grep` can't flag these, because it drops terms that appear in a readable Log line.
- `SuperSecureWebApp` (owner `Wads01`) is unjudged by design and readable by the work account, `.env` included. If it should be out of reach, claim it in a zone the work account has no grant on, or add a deny entry.

## v7 candidate: 0.8.0 (0.7.2 council 2026-12-09, user approved for the backlog)

**Planned into `specs/v7/` on 2026-12-09** (grill Q1–Q14), with the export overreach and the CLAUDE.md re-render from "From the v6 smoke run" and the three CI flakes from "From v5 planning". The git-guard drive-path hole ships first as 0.7.4 (Q1).

Plan with `/ticket` (plan, grill, spec critic, sign-off) once v6 closes (09 and 10 done on both machines). 0.7.2 took the read-only deny fix (v6/11) and the digest's logged-in-session skip (v6/12).

- **Link-derived read access, reshaped as grant suggestions.** The ask: let an account read the notes a shared note links to (`[[Orion]]` from a shared project note). Live links can't be the rule: an account with write could add a link and grant itself any note. The council's shape: approving access (or `zone grant`) lists the notes each granted shared note links to and offers them as ordinary explicit grants, so grants keep one source, the lock format doesn't change, and every grant shows in the approve diff. A link set frozen into the lock was the option this beat. Questions for the grill: which links count (wiki links, aliases, heading and block links, embeds, links inside code fences), whether links are followed past one hop, a link to a personal note (offered, but flagged as widening into personal), renamed or deleted targets, and what `access show` says when a shared note gains links after approval.
- **`erudition doctor --json`.** Machine-readable output with a stable ID per check and a versioned schema. Its first consumer is v6/10's smoke run (assert on the JSON instead of scraping text); the session-start brief telling the agent what is broken on this machine is the second. Build it with a consumer, so the schema isn't guessed.

## From the gstack/astack audit (council 2026-12-10, user approved for the backlog)

Source: Eru's `01-Projects/Eru/Stack-Audit.md`. v8 was already `building`, so these wait for a later version.

- **git-guard covers non-git destructive commands** (from gstack `careful`): block `rm -r` outside scratch, SQL `DROP`/`TRUNCATE`/`DELETE` with no `WHERE`, `prisma migrate reset`, `dropdb`, `terraform destroy`, cloud CLI deletes, `kubectl delete`, `docker system prune`/`rm -f`. Scratch allowlist: `/tmp`, `/var/tmp`, a `mktemp` path, caches, build output (`node_modules`, `dist`, `build`, `.next`, `.venv`); a path with `..` is never scratch. gstack measured 98.1% caught and 0.39% false asks on its own replay, which won't transfer: git-guard has no ask mode (block or allow), and it blocks a commit message that quotes a blocked command, a bigger risk for words like `DROP` or `rm -r`. Tests must show each new pattern blocks and that routine cleanup (`rm -r dist`, `rm -rf node_modules`) passes. Start only from a real near-miss, per the council.
- **A second-model reviewer in `assignment` and `bug-sweep`** (from gstack's ship panel: a different model family added +14.4 points of planted-bug catch on gstack's own PRs). Needs Codex authenticated in T3; a second Claude reviewer repeats the fresh-context `/code-review` that already runs. Same dependency as the `release/*` reviewer deferred in v8 planning; build both together.

## Scoped lint (raised 2026-12-09)

Deferred from v7 (Q2): it loosens `PERSONAL_ONLY`, a boundary change of its own. v7/05's cached doctor result (the personal account runs the check, a work session reads only its own account's result, IDs without details) is the precedent to reuse.

- `erudition lint` read-only in a scope, on the scope's own paths: today `PERSONAL_ONLY` in `cli.py` refuses it for every non-personal account, so a work session can't lint what it just wrote and `eru-session-end` hands the paths to the personal account instead. Resolve links and heading anchors only against notes the scope can read, and report a link into a personal note as "not checked" (never "points at no note"), so lint doesn't reveal whether a personal note exists. Keep the skill's hand-off line for older installs.

## From v8 planning (deferred 2026-12-10)

- A second-model (Codex account) reviewer on `release/*` PRs: the planned check in place of a human gate on the `pypi` environment (v8 grill Q4). Needs the Codex account first.
- Installing from a hook or from doctor when the pin and the installed version differ: rejected in v8 (Q3, Q5). It replaces a binary live sessions run and removes the one human step before new code runs on a machine.
- `bootstrap --project` (a release skill, lint hook and CI tagger copied into any repo): three public surfaces for one maintainer; revisit if a second project needs the same release flow.
- Hash-pinned installs (pin the wheel's hash and lock its dependencies, not only the version): the pin is a version string today and dependencies float on every install.
- GitHub Release objects with a changelog: nothing reads them yet.
- Required checks in `strict` mode: v8 catches a duplicate release PR after merge instead (Q9); revisit if that red shows up more than once.

## auto:git counts worktree branches (deferred 2026-12-10, user, after three reviews of PR #79; taken into v9 2026-12-11)

`auto:git` lines count only the main checkout's `HEAD` branch, so work committed in a T3 worktree shows only after it merges and is pulled. PR #79 (left as a draft) tried `git log --branches HEAD` with the day's line never lowered; three fresh reviews kept finding counting errors, because a recount from whatever branches exist drops when a merged branch is deleted. Design for the next version: keep a per-day set of counted commit keys under `.erudition/` (derived, untracked) and write the union's size, so deleting a branch can't change what was counted. The tests and review cases to keep:
- a worktree branch's commit counts; a detached HEAD's commit counts (`--branches HEAD --`: a file named `HEAD` or `head` in the repo makes `git log` exit 128 without the `--`)
- a deleted branch keeps its commits counted, and new commits after it still add
- a cherry-picked or rebased copy counts on one day only, whatever the run's window
- two distinct commits with the same author second and subject both count (a key with the patch id or tree, not only author date + subject)
- a GitHub squash merge pulled into `main` doesn't add one on top of its branch's commits, while a cloud-made PR whose branch never existed here still counts
- `--dry-run` reports what the real run writes, and the report counts kept lines apart from duplicates

## Digest summariser eval (2026-12-10, user approved for the backlog)

A private eval of the digest summariser (52 real redacted sessions, runner on the real `summarise()`, Sonnet judge) lives in the vault's untracked `.erudition/hillclimb/digest/`; its roadmap to a prompt hillclimb was reviewed in vault note `01-Projects/Erudition/Digest-Eval-Review.md`. Evidence so far: of 12 reviewed `auto:session` drafts, 10 were discarded, and vault history shows all 10 were accurate lines duplicating same-day hand-written lines; the one edited approval traded an action phrase for a commit sha.

- **T1. No draft for work the day's Log already covers.** Drafts repeat hand-logged lines, so review becomes a batch discard. v6/12 (0.7.2) skips sessions that logged themselves; first count, since 0.7.2, drafts whose project already has a manual line that day, and stop if rare. Otherwise compare a new draft with that day's lines for the project on shared tokens (PR, sha, version, ticket) and record a covered draft in state without writing it; no model call. Checks: fixture tests; a replay of the 12 reviewed drafts suppresses at least 8 of the 10 discards and neither approval.
- **T2. Keep each draft with the owner's verdict.** (Taken into v9 as ticket 03, 2026-12-11.) `resolve_pending` stores a status only, so an edited draft's original text is lost (the known edit was recovered from vault git history). On resolve, append id, project, draft, final line or discard, and date to a per-host file under `.erudition/`, merged on read; `erudition digest --stats` prints discard and edit rates. Feeds the auto-approve readout (2027-01-02) and the eval's owner labels. Checks: approve, edit, discard and a union-merged id each leave one record; a rerun adds none.
- **T3. `record_for_llm`: keep the result, drop the wrap-up.** "Final reply" is the last assistant text, which after a session close-out is the wrap-up, and the 6000-char cut removes it first on large sessions. Reserve room for the final reply before the cut, take the last assistant text before the first wrap-up command, and leave housekeeping slash commands out of the kept prompts. Needs the eval's archived transcripts and a judge that reads a fuller record than the summariser. Checks: fixture unit tests; on the eval, record-gap losses fall and inaccurate lines don't rise. After the prompt climb.
- **T4. Summariser default environment, and the eval's home.** (Flag half and the doctor check planned into v10 ticket 01, 2026-12-11; the harness stays private.) If the eval picks `--safe-mode` for the summariser, change `DEFAULT_SUMMARIZER`; an older CLI rejects the flag and every session would silently fall back, so `doctor` checks the CLI version. Harness code moves to `evals/digest/` with synthetic cases; real cases stay private. Checks: a fresh clone runs the synthetic cases; a doctor test for an old CLI.

## From the v9 smoke run (2026-12-11)

- **Fixed in 0.10.1.** **`upsert_log_line` updates only the first line with an `^id`.** A union merge of two machines' Dailies can leave two lines with the same id (seen on 12-10: `^git-20261210-erudition` at 13 and 10 commits). The digest rewrote the first and left the stale copy, which was removed by hand. Fix: collapse every copy of the id into the one updated line, as `pending.add_pending` already does for pending lines (`_copies`). Check: a Daily with two copies, one upsert, one line left.
- **Fixed in 0.10.1.** **The digest's run lock has no dead-owner check.** `.erudition/digest.lock` is taken over only after 10 minutes, so a run killed mid-way blocks the next for up to 10 minutes (`digest: already running`); the writer lock already takes over from a dead holder (v4). Fix: record the PID and take over when it is gone. Seen while the smoke ran: a wrapper that ran each command twice made the second run hit the first's lock, which was correct; the dead PID 93336 lock was the separate case.

## Left from v9 at close (2026-12-11, user)

- **Done 2026-12-12 (0.11.0 instead).** Install 0.10.0 on the Windows machine (personal account, plain terminal, every Claude session closed): `uv tool install --force erudition-mcp==0.10.0`, `erudition bootstrap --yes --scope tundra --vault <vault>`, `erudition doctor`, `erudition doctor --scope tundra`.
- **Fixed in 0.10.1.** **`bootstrap` doesn't fall back to the configured vault.** Run from the home folder, `erudition bootstrap --yes --scope tundra` says `❌ vault: no vault found → pass --vault <path> or run from the vault folder` (Windows, 2026-12-11), though the user config names the vault and other commands resolve it. `_find_vault` checks only `--vault` and the current folder. Fix: after those, use the configured vault (env, then user config) when it passes `not_a_vault`, and say which one it took. Check: a test from a non-vault folder with the vault in the user config.

## From the digest prompt climb (deferred 2026-12-11, v10 planning)

The eval's v13 prompt ships in v10; these came out of the climb and wait for a later version.

- **T1, now with the trivial rule: no draft for trivial or covered sessions.** The owner's eval decision 1: a session with no files, no commits and one prompt or only bare slash commands gets no draft (a fixed rule). Every fallback in climb rounds 2–6 was on a trivial session, so this also removes the summariser's only failures. The covered-by-the-Log half stays as T1 above. Deferred because it changes which sessions draft, not how a draft reads, and needs its own first count.
- **The eval's trivial rule miscounts (`build_cases.py`, private harness).** It counts `[Request interrupted by user]` as a prompt and misses `--resume`, so at least 2 trivial cases are tagged as drafted. Fix it before T1 copies the rule into `digest.py`, and port it as a fixture test there. Deferred: a change to the frozen case set needs the owner's harness re-approval.
- **main_work is a record question (T3).** The commonest zero-scoring class in the climb names the last or a side item, or another thread's work, as the session's main work; four prompt rounds didn't move it. Next lever is `record_for_llm` (T3), measured on the eval. Deferred: out of a prompt climb's levers.
- **Outcome states the result's meaning first, at most one reference (owner, blind side-by-side 2026-12-11).** In the 7 of 20 items where the owner preferred v1, v13's outcome listed PR numbers or shas where v1 said what the result means. A next climb tries "meaning first, at most one reference" against v13; the judge's `concrete` rewards references and would need the owner's labels to agree first. Deferred: v13 cleared the ship rule as is.

## From the v11 deletion probe (2026-12-13)

Found while pinning what the probe left unpinned; each was already in 0.11.0 and is left for a later version.

- **`bootstrap._toml_string` writes invalid TOML for a value with a newline.** Reached only by a vault folder whose name holds a newline. Fix: escape control characters as TOML basic strings do (`\n`, `\t`, `\uXXXX`).
- **`resolve_pending` drops the Daily's trailing newline** when it empties a pending section at the end of the file. Pinned as current behaviour in `tests/test_pending.py`; flip that assertion with the fix.
- **The share prescan skips a file it can't read without saying so** (`access_cli` prescan). An unreadable file in a zone about to be shared is never scanned; the same OS user reads both sides, so the leak needs a file both accounts can't read. Fix: list skipped files in the prescan's output.
- **The git guard refuses a commit after two `cd`s when the first is dynamic** (`cd $X`, then `cd` to an absolute work path, then commit: "can't tell which repo") though the second `cd` places it. Fails closed.

## v11 ticket 13, the smaller test suite (deferred 2026-12-14, user)

- **Finish the test floor.** Branch `v11/13-integration` (642dd54) holds a 1,875-test suite (from 2,042; tokens 156,382 → 150,826) with per-module coverage no worse and all 38 eval-named tests. Not shipped: the A19 check (every mutant the full suite kills is still killed) never completed. A single 17-hour `mutmut run --max-children 4` gave false kills late in the run (23 of 24 sampled "killed" mutants survived alone; notes in `specs/v11/evidence/mutation-reduced-run1.md`). Before retrying: find what builds up in mutmut's long run, or run one fresh mutmut process per module (about 20 hours on the Mac), and rerun the full-suite K the same way, since it came from the same kind of run. Raise the cost with the user before starting.

## Left from v10 at close (2026-12-12, user)

- **Mac, first real draft on 0.11.0.** After a session in an allowlisted repo ends, `tail -n 3 <vault>/.erudition/digest.log` reads `summariser: N llm, 0 fallback` with N ≥ 1, and the owner reads two or three of the new drafts (v10/03 step 3).
- **winbox11 checks after the 0.11.0 install.** If not run yet: `erudition bootstrap --yes --scope tundra --vault <vault>` and `erudition bootstrap --yes` from a plain terminal; then from a personal-account session `erudition doctor --json` (`summarizer` ok), `erudition doctor --scope tundra --json` (`failed: false` or only the known warns), and one `digest.log` line as above (v10/03 step 4).

## From v12 planning (deferred 2026-12-14, user)

- **Template git fixtures.** Build each fixture repo and its bare remote once per session and `copytree` it per test, instead of `git init` + commits per test. Deferred: the parallel run (v12) is the first lever; this one changes many fixtures.
- **Hook import time on Windows.** Process spawn dominates Windows test time and hook latency alike; trimming `erudition.hooks`' import graph is product work, not CI work.
- **An agent-side `pytest -n auto --lf` before pushing.** A habit in the skills, not in this repo's CI.
- **The ticket gate sorts versions by their digits only** (`erudition/gate.py` `plan_statuses`): a dotted version such as `v11.1` reads as 111 and outranks `v12`. This is why v12 isn't called v11.1. Fix: parse `v<major>[.<minor>]` as a tuple.

## From the UI/1.0 council (2026-12-14)

- **The git guard refuses read-only commands that name an access file.** `account_block` (`erudition/guard.py`, `_ACCESS_FILE`) refuses any Bash command whose text names `machines.toml` or `access.lock`, before it looks at what the command does. On the work account that blocked a `grep` over `erudition/guard.py` with the file name in its pattern, and a heredoc writing a scratch note to the session's temp folder that mentioned the name (2026-12-12 and 2026-12-14, Mac, 0.12.x). The module docstring documents the match ("write such text with a file tool instead"), so it fails closed on purpose. The cost is that a work session can't search Erudition's own source or docs for those names, which is code the work account is granted. Options: (a) keep it and say in the refusal that a file tool or splitting the word gets past it; (b) let read-only commands through (`grep`, `rg`, `cat`, `sed -n`, `git log/show/diff`) when no segment redirects or pipes into a writer; (c) refuse only when a path in the command resolves to the vault's real access files. (c) is the narrowest refusal and the only one that matches the threat. It needs path parsing the guard already has for `cd`, and it must still refuse a dynamic path it can't place. Check: a test that `grep -n access.lock erudition/guard.py` from the repo is allowed for a scoped account, and `cat <vault>/System/access.lock` and `cp x "$V/System/access.lock"` are still refused.

## From v13 planning (deferred 2026-12-16, user)

- **The home screen as a desktop app:** wraps the same page and API. After the browser version has proved itself.
- **The home screen on a phone:** puts the whole vault on a network, so it needs a threat model first.
- **Editing access from the page:** `access_cli.approve`, `zone_grant` and `zone_add` mix decisions with terminal prompts, and the manifest edit takes no lock. First split them into a plan and an apply.
- **One shared way to load config, manifest and interface** (the 2026-12-05 review's VaultContext; 44 call sites on 2026-12-16): v13 loads them once for itself and leaves the rest.
- **First run for a stranger** (measured 2026-12-16 on 0.12.0, clean home, one account): `doctor` ignores `ERUDITION_VAULT_PATH`; `doctor` and `bootstrap` call the quickstart's vault "not a vault"; on an Obsidian vault with no manifest, `doctor` says to run `bootstrap`, which changes nothing, so it fails again; the Log, pending and lint tools are off until two TOML files are written by hand. Candidate fix: `erudition init`. Needed before inviting anyone to install it.
- **A real design for the home screen** (user, 2026-12-16): v13 ships the one-column prototype look. Brainstorm what the UI should be, then run `design-system` in full; only `ui_static/` changes.

## After v15 (2026-12-17)

- **Changing what is in the context:** taken into v16 for MCP servers and skills (D10); the rest is under "From v16 planning".
- **Searching T3 Code threads from the page**, and threads of linked machines in the recent list: left out of v15 (user).
- **A second provider's adapter** (D12): when one is in use.
- **Approving access changes in the page:** left out of v15 (user).
- **One check-and-replace function** for `memories.py` and `memory_sync.py`, which each have their own.
- **The vault's own Stop** still runs a plain `git add -A` and `git push`, without the checks `syncing.sync` has (A1). The user chose to keep pushing access changes there (2026-12-18); the merge and branch checks would still help.

## From v16 planning (2026-12-18)

- **A subagent's own context window** on the page: v16 counts only the text it returned (D5).
- **Removing a built-in tool or excluding a CLAUDE.md from the page:** left out (D10). Removing a tool breaks the agent in ways that are hard to see, and a work account's CLAUDE.md carries its access rules.
- **Removing one message or tool result:** no documented way; `/rewind` is terminal only.
- **Changing user-level context settings from the page:** `bootstrap` renders them from the vault and would fight the page (D11).

- **Fixed in 0.17.2.** **The split cache is keyed by provider and session id only** (`sessions._cache_file`, found in v16/04). A work account that wrote a transcript in its own folder under a personal session's id would be served that session's split (skills, servers, memory paths outside the vault). It needs the personal session's UUID, which a work account can't list. Fix: key the split by the transcript's account as well, keeping the shared per-model window.
- **Context-setting change records are never pruned** (v16/07): each thread page poll reads every record of the account. Prune undone records older than 30 days, or index by thread.

## From the v15 smoke run sweeps (2026-12-19)

- `tests/test_thread_hook.py`'s wall-clock limits (`a server that never comes up costs five seconds`, `a step that hangs costs no more than that`) failed under a load average near 30 from other sessions; they pass at normal load. Fix or group them before they hit CI.

## Left from v15 at close (2026-12-19, user)

- Ctrl-C on Windows ends `erudition ui` with exit 0 and no `ui.json` left behind: never run on the Windows machine (v15/11).

## From v17 planning (2026-12-19)

- **Searching T3 Code threads from the page** (S1): left out again. T3 Code searches its own threads, and v17's rule is that Erudition doesn't repeat it (D11). Reopen only for something T3 Code can't do, such as searching by what filled a thread.
- **A subagent's own context window** (S2): left out; v17 is a page version and this needs a spike on what transcripts record for subagents.
- **Approving and editing access from the page** (S3): left out; about a version of work, starting with splitting the access commands into a plan step and an apply step. Settings shows access read-only until then.
- **The page as a desktop app** (S4): left out; about a version of work. Better after the redesign settles.
- **Unlinking a machine from Settings:** Machines is read-only in v17 (T11).
- **A whole-vault graph, dragging and zoom:** the graph is one project's links, fixed layout (T8).
- **More built-in themes:** v17 ships one, `ridge`; a vault's own JSON themes cover the rest (T1). Add built-ins only if users ask.
- **Editing Why, State and Decisions from the project view:** read-only in v17 (T7).
- **The other separations drawn in planning** (a paper tape for timelines, hatched gaps): on the design canvas; Ruler was picked (D3).

- **Adding an objective or an inbox line from the page** (suggested 2026-12-19, the user sent it here): the smallest step toward not needing Obsidian, but a new write path with its own access checks and leak tests.
- **What a compaction dropped** (suggested 2026-12-19): show what the summary kept and offer to save the rest before compacting. Needs a spike on whether the transcript holds enough.
- **Memory hygiene** (suggested 2026-12-19): memories duplicated, contradicting each other, or never loaded by any thread. Closest to the product's purpose; a version of its own.

## Digest drafts from T3-relayed messages (raised 2026-12-19, user approved for the backlog)

- **Fixed 2026-12-22 (ships with 0.19.0): such a session gets no draft.** On 2026-12-19 the digest wrote 13 `auto:session@mac` drafts for the tuncarp account whose text was only T3's relay header ("T3 Code: the agent in T3 thread…", "this message came through T3 Code's tools…"); all 13 were discarded. A session whose user turns are all T3-relayed messages (another thread or a tool, not the user typing) should yield no draft, or a draft summarising the work, never the header. Test: a transcript of relayed turns only produces no pending line.

## From v18 planning (2026-12-21)

- **unslop's option B** (sentence-case labels at 12 px, no tracking): not picked; A keeps Ridge's uppercase mono voice. Revisit if the labels read as too small beside a chat.
- **The council's order after v17** (page writes, memory hygiene, context depth, correction → skill promotion) moves one version on: v19 onward. The early-December transcripts that the last one needs still have to be counted before early January 2027 (the work account keeps its own for 365 days, seen 2026-12-22; the personal account's setting isn't checked).

## Asked for v19 (user, 2026-12-21, during the v18 build): taken into v19 (tickets 03, 04, 05)

- **A roadmap on the project page**: the project's `specs/` (through its note's `repo:`) as one timeline, the building version open with its tickets, statuses and amendments, earlier versions one line each and openable; no tab per version. States to settle: a repo not on this machine, what an account may see of a repo. A roadmap across projects comes later, if this one earns it.
- **Commands and a peek in the thread's Story**: a collapsed Commands filter of the session's shell commands, and a note in any Story line opening read-only in a side panel (Escape closes it, "Open note" goes there). A command's arguments stay personal-only (`Shown`, `_program`): on a work account it reads as the program name. Pairs with B (writes from the page), which can reuse the panel.

## From v19 planning (2026-12-21)

- **Approving and editing access from the page** stays here: the approve, grant and zone commands have to be split into a plan and an apply first; a version of its own.
- **D, context depth, is v20**, planned as the context load tree after a read-only spike on real transcripts (user, 2026-12-22). The spike ran the same day: `specs/v19/evidence/load-tree.md`. C and G (memory hygiene, correction → skill promotion) wait behind it.

## From the v19 review (2026-12-22)

- **Between v19 and v20, a cleanup with no new behaviour** (user, 2026-12-22): one place that loads the config, manifest and interface, and `hooks.py` split into its steps. Taken as v19's ticket 08 the same day.
- **Taken into v20/01, all but the title: a relayed message reads as the owner's on the thread page.** `sessions._by_a_person` takes a message T3 Code relayed from another thread or a tool for a typed one, so it counts as "Your prompt" and can become the page's title ("[T3 Code: the agent in T3 thread…"). `transcript.py` tells them apart since the digest's fix of 2026-12-22; use the same rule.
- **Signing out within 6 s of approving a draft drops the approval.** `settings.js` `signOut` ends the key before `pagehide` sends what `drafts.js` holds, so the draft stays pending (nothing is lost, but the click is). Captures wait for their answer there since v19/01 (`allArrived`); drafts can do the same.
- **`redact`'s assignment rule takes quadratic time over a long unbroken word**: 20 s for 60,000 hex digits, 70 s in base64url (v19/04's review). `commands.first_line` reads at most 1,000 characters; the digest and the summariser pass it whole records. Give `_ASSIGN_RE` a start that can't sit inside a word, with a test on such a line.
- **A repo's own git config can lie about its origin** (v19/03's review). `denyrules.origin_of` asks `git remote get-url origin`, which follows `include.path` and `url.*.insteadOf` from that repo's config, so whoever owns the repo can point it at another repo's config and learn from the answer whether that repo is there. Every place that judges a repo by its origin asks it, the hooks since v6. Read the URL with those keys left out (`guard.py` already takes a change to them for a change of the remote), with a test that includes another repo's config.
- **`log.js` exports `storyPart`, which nothing uses** (seen in v19/05): remove it.

## From v19/08, the loader (2026-12-22): left as they are, since a fix changes behaviour

- **The MCP server reads an `erudition.toml` in the working folder**, its `vault_path` and `manifest_path` included, as the README's resolution order says. v13's T4 had the page skip that file "as the MCP server does", which it never did. A work session can write that file in its repo. Decide whether a work account's server should skip it, as its hooks and the page do.
- **A vault with a `manifest_path` of its own is half supported.** Hooks, lint, the digest, the page and the server follow the key. `erudition access`, `bootstrap`, `upgrade`, `lint --vault`, `doctor`'s checks, the context settings, the deny rules and git-guard's `projects_root` read `System/machines.toml` whatever the key says, so for them such a vault has no accounts, no pin and no mapped projects.
- **A session-start judges the version pin and the host by the manifest from before its own pull**, for every account, so a pin that the pull brings is said at the next session. A work account's brief goes by that manifest too, with the note interface from after the pull; the personal note, the Dashboard and the digest go by the pulled files.

## From v20 planning (2026-12-22)

- **What a compaction dropped, and a subagent's own window** in "How it got here": both are in the transcripts and measured (`specs/v19/evidence/load-tree.md` § 6). Left out to keep v20 to one question. A subagent's reads would then count in the project page's Inputs too.
- **Inputs in area notes**: "areas after" (user, 2026-12-21), once the project notes have shown the format holds.
- **The walk test reads the comparison's numbers** (`inputsread.compare`): the function is there from v20/05; the test isn't built.
- **A relayed message as the thread's title**: what v20/01 left of the item from the v19 review.

## From v20's smoke run (2026-12-23)

- **An agent can't upgrade the Windows machine it runs on**: `erudition upgrade` refuses while its own session's MCP server runs. A one-off scheduled script that waited for the session to end did it. `erudition upgrade --when-idle` could be that script.
- **`scripts/ui_check.py` in parallel parts**: every check has its own vault and server, and five parts at once ran all 317 in 3.9 minutes.
- **What to do with a macOS job that lost its runner.** On 0.20.0's release PR (run 51196534176, attempt 1, Python 3.15, shard 1) one was cancelled at its 30-minute limit and was rerun on the same commit, which passed in 15 minutes. Its later steps never ran, it ended 5 minutes after the limit and GitHub has no log of it, while a hanging test ends after 5 minutes with its name (`--timeout`): so probably the runner, not a test, but nothing proves it. `tests.yml` allows a rerun only for a job with 0 steps, and this one had begun pytest. Decide whether "cancelled, and no log" joins that exception.

## From v21 planning (2026-12-23)

**Taken into v21** (what its cut line leaves comes back here):

- 01, 02, 25: a page that finds its server again and follows what happens (asked by the user the same day).
- 03: the project page's size and the second answer of Inputs.
- 05: signing out drops an approval, `redact`'s quadratic time, a repo that lies about its origin, `storyPart`, a work account's server reads `erudition.toml` (v19); setting records never pruned (v16); `_toml_string`, `resolve_pending`'s newline, the prescan's silent skips (v11); versions sorted by digits (v12); the expected `identity` warning.
- 07 to 10, 26: hash-pinned installs in their new shape (who published it, D10), upgrading the Windows machine from a session on it (v20), an install that doesn't touch the running one (v8).
- 11: dependency updates that merge on green (user, 2026-12-21).
- 13: what a compaction dropped (v17, v20). 14: a subagent's own window (v16, v17, v20). 15: memory hygiene (v17).
- 16, and 17 on its condition: correction → skill promotion (2026-12-05, v18).
- 19, 20: editing access from the page (v13, v15, v17, v19), without zones.
- 27: the guard's refusal of read-only commands (UI/1.0 council). 21: the rule audit's open rows. 22: scoped lint.

**Left out, and why:**

- **Closing the race between "Compact now" and a question that opens at that moment:** T3 Code's `thread send` can't refuse when a question is open. Take it up when it can.
- **Contradictions between memories:** needs a model and would often be wrong (Q17). Revisit if 15's near-duplicates turn out to be useful.
- **Making a zone from the page:** rare, and the largest change to access (Q19).
- **Alerts and one-click install for other projects** (Q14): after Erudition's own have worked for a few releases.
- **Sounds, pop-ups and live Health and roadmap** (Q9): what the user looks at while working comes first.
- **A setting for the routine commands** (Q11): only if the fixed list keeps hiding something that matters.
- **A guard for `rm -r`, SQL and cloud commands** (Q20): still waits for a real near-miss.
- **Inputs in area notes:** after the look of 2026-12-30.
- **A relayed message as the thread's title, unlinking a machine, `ui_check.py` in parallel parts, the cancelled macOS job, a `manifest_path` of its own, a pin that a pull brings:** no one asked for them this time; as described above.

**Found while building v21:**

- **`transcript.py` takes notices that T3 Code writes into a thread for typed prompts** (a delegate's report, a pull request's state, "continue where you left off"; 335 of them against 429 typed ones on one account, 2026-12-23, found by v21/16). They have no line that marks them as relayed. `scripts/corrections.py` holds the pattern that tells them apart. It matters for Story's "Your prompt", a thread's title and the digest.
- **A `.git` file that points at another repo's git folder borrows its origin** (v21/05): `denyrules.origin_of` follows it as git does. A linked worktree is the honest case of the same thing, so telling them apart needs the other side's `worktrees/` record.
- **(`digest --stats` and `cli.account_refusal`: v21/22) `digest` run by hand and the ticket gate still read an `erudition.toml` in the working folder** (v21/05), which the MCP server no longer does for a work account, nor `session-end` and the digest it starts (v21/29).
- **Small leftovers of v21/05:** `dailynote.drop_empty_pending` loses the Daily's last newline for `access purge`; `health.js` exports `healthPanel`, which nothing uses; `commands.py`'s docstring still calls `redact` quadratic.
- **`access.notes_under` raises before Python 3.14** on a folder in `01-Projects` that can be listed but not entered (v21/05). The prescan then ends in an error, and nothing is shared.
- **Four older test files undo conftest's temp `HOME` with `monkeypatch.undo`** (v21/05): `test_contextsettings.py`, `test_page_data.py`, `test_search_index.py`, `test_gitsource.py`. What they write goes to temp paths set before. A shared helper that keeps the temp home would end the pattern.
- **Small leftovers of v21/01's last review:** the reload for a new version waits while the focus is in "only project" (its text is in the address already), or in a number field that another answer drew again; signing out just as another version starts says "This tab's login has ended" in place of "You signed out"; a goodbye on an open connection has no time limit, so a sign-out that a frozen server gets says nothing; an inbox line still in its undo time goes without a word when another tab ended the login.
- **A second Ctrl-C while the page's server stops can leave `ui.json` and `ui.lock` behind** (found on Windows with v21/01's Ctrl-C error): only the last step of `Server.finish` expects it, and `shutdown()` waits in the same `Event.wait` that turns it into a RuntimeError. By the code, the next start recovers from both files; nobody has run it.
- **The Ctrl-C tests depend on how pytest was started:** `test_ctrl_c_stops_it` times out when the shell ignores the interrupt (a job started with `&`), `test_ui_interrupt.py` likewise, and it can't attach to the console when Python comes from a uv environment on Windows, whose `python.exe` only starts the real one.
- **Small leftovers of v21/11's review:** one odd answer (an upload time in the year 9999) ends the whole daily run, red and with nothing merged, in place of that PR's judgement; a push between the clone and the list of PRs gives a comment that the next run contradicts; "the same publisher" is the repository's name, so somebody who takes over a PyPI project and registers its abandoned GitHub name anew would pass.
- **Views that follow nothing keep what they show** (v21/25's review): the note and Objectives views show their text until they are read again, also to an account whose access was just taken. Home, a thread, a project and the Log drop it within two seconds.
- **A line being read moves down when new ones come above it** (v21/25's review): 194 px for three Story lines. And an objective ticked on the project page can show unticked for a moment before the list is read again.
- **Small leftovers of v21/02's review:** a file that can never be read has the documents that name it built at every look (at 1,000 notes 20 to 70 ms a second more; no tag moves); `settings:` stays old when an account's whole config folder goes away; a link in a dot folder or outside the vault that is pointed elsewhere leaves an old label in `active`; the kept vault takes about 8 times its text in memory (27 MB at 1,000 notes, 264 MB at 10,000).
- **A deleted transcript keeps its last state on its thread's page until the server restarts,** and in a vault whose `.git` is a file (a worktree or submodule) the State's day doesn't follow a commit. Both are older than v21/02, whose review found them.
- **A repo a work account may not see counts as its own when it is cloned, or checked out as a worktree, inside that account's own repo** (v21/04's review; older than the ticket). The account's own shell can read it there anyway; what is told of it is the file's name and folder.
- **Small leftovers of v21/25's second review:** when another thread becomes the fullest on Home, an open tip closes and the focus goes to the view; when only the question of what changed fails, the page says nothing after 15 s; the card of a deleted project stretches over its whole page.
- **A test run that crosses midnight can fail** (seen once with v21/03): `access_world.py`, `test_reader.py`, `test_canary.py`, `test_smoke.py` and four more read the day when they are imported, and the code under test reads it later. One clock for a whole test, given by `conftest.py`, would end it.
- **An old decision that is reworded** (v21/03) can stay as it was in an open "All" until something else of the project changes.
- **Rare forms the guard's reader leaves open** (v21/28, its builder and both reviews; each needs intent, and 0.20.0 leaves them open too): the vault or its `.erudition` folder named inside code that can't be read, or written there with escapes; a variable together with a pattern for that folder; the vault read by `git grep`, `git ls-files | xargs cat`, `cp -r`, `du -a`, `os.walk` or a recursive read from above it; shells fed by `<(…)`, `source /dev/stdin`, `/dev/fd/0` or `trap`; a heredoc after `$[1<<2]`; a function's own words; `xargs` whose input quotes words; abbreviated git options; wrappers it doesn't know, like `caffeinate sh <<E`.
- **Small leftovers of v21/28:** `fd -e md . <folder>` in the vault is refused; a work account's `git push` with a git that takes a second an answer is told to split the command, which doesn't help; a question to git can outlive the refusal; thousands of `git push` in one segment take the personal account about 19 s, as before.
- **Some walks on Windows still go through junctions** (v21/02's follow-up): `logline.py` (two), `search_index.py`, `server.py` and `access.notes_under` use `rglob`, and the scan before an access approval uses `os.walk`. Where a junction leads in a circle, reading the Log from disk failed on Python 3.11. `lint.names_by_folder` is the walk to take in their place.
- **`test_ui_server.py` has six failures in a uv environment on Windows** (older than v21): `Popen` gives the process id of the environment's starter, not the server's. They pass with a Python outside the environment, as CI has it.
- **A repo's file that another program holds open costs 5 s for each question about a project's inputs on Windows** (v21/03's run there; older than the ticket): `inputsread._tokens` reads it through `reader._read`, which waits as for a note being replaced. The page's server has a wait of one second for all of them together (`vaultscan.Kept`).
- **A project whose repo is a junction that leads to itself fails its Inputs on Windows with Python 3.11** (`.resolve()` in `roadmap.py` raises "Symlink loop"), where 3.15 says the repo isn't here. And folders written with `\\?\` are counted for no project (`projectnote.repo_of`).
- **An auto-commit leaves two rare cases to the next Stop** (v21/08's second review): a note whose staged rename changes only the case of a letter ("will not add file alias"), and a vault whose own pre-commit hook adds files, where the index stays behind the commit. With three writers in a tight loop more notes wait for Stop than before (44 of 75 in place of 15). Nothing is lost in any of them.
- **`uv tool upgrade --reinstall erudition-mcp` fails after an upgrade of v21/08,** as uv's receipt keeps the date that shut the index out; uv names the setting. It ends with 26, which leaves uv's tool folder. A restore that failed still suggests `uv tool install --force`, which asks nobody who published the version.
- **Commands the Story could call other than it does** (v21/04's second review; none is in its prd): `git checkout --orphan` and `-m`, `git switch --orphan` and `-m`, `git merge --quit`, `-X theirs` and `-s ours`, `git branch --unset-upstream`, `git worktree move`, `git pull --autostash` and `env | grep` are routine and could be shown; `pushd`, `popd`, `du`, `type` and `od` are shown and could be routine. `cat specs/{plan,board}.md` and a `for` loop over files give no read.
- **An account's answer takes longer the more memories it may not see** (v21/15's review; older than the ticket): with 400 hidden ones `/api/memories` goes from 1.5 to 7.4 ms. And a process killed during a write leaves a `.write-….erudition.tmp` in `.erudition/`, which nothing removes.
- **On Python up to 3.12 a work account's project page can say "no such note" until the vault changes,** midnight or ten minutes without a question, when the project's folder couldn't be entered for a moment just after a look; its Home then shows no project (v21/03's second review; from 02). Remedy: `ui.py` asks each right through `changes.Sources`, as `inputsread._Viewer` does, and keeps no project list in `derived_for`.
- **Inputs asks the disk about each session's folder at every question** (v21/03): with 2 ms more for each call on a quarter of 800 folders an answer takes 3.4 s, and a disk that hangs makes its viewer wait. Home and the other views aren't held up. And what a transcript held stays in memory until the server ends, about 50 KB a session.
- **`erudition upgrade --check` could compare the version in use with its wheel** (v21/09's review): a file changed by hand in it isn't noticed, and the pin still says it matches. It is the person's own folder, and nothing Erudition does leaves one like that.
- **R7 knows the usual ways to write a start, not all** (v21/29's review): a lambda, `from os import system` and `os.spawnlp` get past it. None is in the package.
- **The lint at a turn's end compares file times only** (v21/22's run on Windows): two saves within one step of the disk's clock look like none. The size beside the time would tell most of them apart, as the page's once-a-second look does.
- **A work account's lint follows links note by note** (v21/22): about half its time goes into asking the disk where each note really lies (`access.py`, `_resolved`); once per folder would do, with the notes that are links themselves apart.
- **`bootstrap` still writes a new machine into the manifest without comparing** (`step_host`; v21/19): a change of access saved in the same moment can be lost. The function 19 made for such writes is there for it.
- **Small ones from v21/22's review:** a work account's lint takes 8 to 17 ms longer when a repo of nobody's that a note names is on the machine; `CLAUDE_CONFIG_DIR=~nobody/x` ends a command in a traceback; L7 doesn't match a link and a file name in different Unicode forms, for the personal account too.
- **A folder that can't be listed is skipped by the lint without a word** (v21/22; older), and a note that can never be read costs up to a second a run and makes every Stop lint again.
- **On Windows a launcher whose Python is gone lets a work account's command through** (v21/09's run on Windows): the stub in `erudition.exe` ends with 1 and without a word before any line of ours runs, and Claude Code blocks on 2 alone. uv's own programs end the same way (103 or 1, with a message). Only the hook's command could catch that, not the launcher.
- **Six tests of `tests/test_ui_server.py` fail on Windows inside a virtual environment** (v21/09's run; older): its `python.exe` starts another process, so the pid they compare is another one. CI has no such environment.
- **A `current` that another program holds for five seconds on Windows** gives "0.11.0 is still in use" although the new version runs (v21/09's run). The next upgrade says it right.
- **Ending the guard's launcher alone leaves its version running until it is done** (v21/09's second review), as a shell script can't end its child when it is killed. It judges one command and ends.
- **A signal to the guard's launcher itself ends it by that signal and not with 2** (v21/09's third review), so a session that sends it could let its own command through. Nothing but the session's own user can send one.
- **A command line with a `\` or a `?` before `.venv/bin/python` keeps every old version while it runs** (v21/09's third review), whatever repo it is of, as does a repo whose folder has a letter outside ASCII under `LC_ALL=C`. On the safe side; the next upgrade deletes them.
- **A home folder of more than about 220 characters on Windows fails an upgrade with a message that misleads** ("its --version doesn't say it", v21/09's third run): Windows' limit on a program's path is what was met, and the version in use stays.
- **Test runs fill the disk** (seen 2026-12-24, 69 folders of runs that were cut short, each up to 800 MB): pytest keeps the folders of the last three runs whole and those of a killed one for three days. `tmp_path_retention_policy = "failed"` in `pyproject.toml` keeps only what failed; look first whether a test reads another's folder.
- **Story's list of what a summary doesn't name could leave out the output files Claude Code wrote itself** (v21/13): 11% of its entries on real threads.
- **A command that prints several files is split evenly among them** (v21/13's review; older): `cat a.py <a file the account may not know of>` shows an account a size for its own file that holds part of the other's. It ran in the account's own session, which saw the output whole. And `shellfiles.MOST_FILES` counts 40 files of a command before anyone knows who looks.
- **Around 2027-02-01: do the four rules of v21/17 work?** Count the corrections again with `scripts/corrections.py`, over as many days as 16 read. A cause that still comes up on more than half as many days as in December gets an automatic check, or the feature 17 was first meant to be (a proposal with the cause, its days and the text it would add, which waits for the person).
- **Two can hold a lock of the access files** (v21/19's third review; older): a taker that stops for more than 5 s between judging a dead holder's lock and removing it deletes the next holder's. And a note in `02-Areas` that can't be read lends no title and nobody is told; `"owned": null` in one account's record stops the others' rules, and the error names no account.
- **What a page keeps of loaded files grows with each compaction** (v21/13's second review): 400 loaded files and 400 compactions make a transcript of 0.18 MB keep 24.6 MB. A real session of 3.1 MB keeps 4.5 MB.
- **Small ones of the page's loads** (v21/25's fourth review): note, roadmap and inputs take only the newest question's answer, so one that fails hides an earlier good one; `askSplit` reads a thread's document after its wait and would fail if the thread went meanwhile; a ticked draft whose text changes keeps its old line under a focused "Approve", and the server refuses it.
- **Beside a thread that no session has started in, the drafts on the thread's page stay as they were loaded** (v21/25): its document has no tag, so the page doesn't ask for it again until a session starts or a button is pressed. Home and the rail are current all the same.
- **Once, a page's server hadn't ended 15 s after its last tab closed** (v21/25's check `a_reload_keeps_it_and_a_closed_tab_stops_it`, at a load of 50 to 90): 96 more closings ended in 10.3 to 11.4 s, and each said its goodbye with no question after it. A question under way that arrives after the goodbye would keep the server for 10 minutes; if it comes again, log the order of `/api/bye` and `/api/changes`.
- **Small ones of the thread's page on Windows** (v21/04's second run there): "How it got here" waits 2.7 s for a session's folder on a machine that doesn't answer, as in 0.20.0; after `pushd docs; cat README.md` it names the top `README.md` for the personal account, where the Story has the right one; a Read through 8.3 folder names or with `..` in its path isn't told to an account.
- **Small ones of the Story's shell reads** (v21/04's third review), for the personal account unless said: `cd docs/link/../area && cat f.md`, where `link` leads elsewhere and no `area` lies beside its target, is told as `area/f.md`; `git show HEAD:docs/a.md` in a worktree that was removed is a bare name; PowerShell's `gc /c/code/x.md` is told as `C:\code\x.md` and means `C:\c\code\x.md`; a name with a colon in it or that starts with `%` or `$` is a bare name on macOS and Linux, and isn't told to an account.
- **On Windows a guard whose Python was removed ends with 1 and says nothing** (v21/09's fourth run there), so the command it was to judge goes through: uv's own `erudition.exe` ends that way when the Python it names is gone, in 0.20.0 too. The launcher can't mend it, since it never starts; the hook's command in the settings could turn every end but 0 into 2.
- **A manifest that can be read and has lost its accounts and its project map** (only `[hosts]` or `[access]` left) drops the map's deny rules without a word (v21/19's fourth review): it is neither missing nor empty, which is what rule 9 covers.
- **Small ones of the upgrade** (v21/09's fifth review): killed between putting a damaged version aside and giving the new one its name, the next run deletes both, while `previous` still names that version (rename the new one in first, delete the old one after); a `page.json` that is cut short leaves the page's server stopped without a word; on Windows a `current` that is held while the launcher is written anew ends in ❌ although the upgrade switched, and the next run finishes it.
- **A link that leads nowhere for a moment and the deny rules** (v21/19's second run on Windows): a personal repo whose link leads nowhere during one hook loses its rule until the next hook, and a config folder whose link leads nowhere is skipped without a word.
- **An origin changed by a file that `~/.gitconfig` includes isn't noticed until the vault changes** (0.21.0's sweep): Home watches the config files git names for a repo itself.
- **Checks the page's loads still lack** (v21/25's sixth review; for 20): a project that is always refused, without a tag, is loaded once in eight seconds; with the server killed, a tab shown again on a project or a thread says so within half a second; the page's own load is ended by the browser after a visit was refused. And a short refusal without a tag of a document that did change stays on the page until its next change or visit; 0.20.0 asked again after 5 to 30 s.
- **Small ones of a long session's list** (v21/13): a folder with a chain of some 400 links takes one to two seconds to judge; a way over more than 40 links counts as hidden. On Windows an account's own repo written in 8.3 form isn't told to it, and reads on a share are never looked up.
- **Small ones of the paths of a long session on Windows** (v21/13's last review; each only hides): Git Bash reads a whole Windows path with a `..` behind a link by its text, and Erudition tells nobody of that read; an account's own file isn't told when a junction above its worktrees is written by its short name (compare `_above` with short names expanded); a note read through a short name is listed under that path. No test holds yet that a file right in a `~2` folder is one entry, nor that a junction turned between two folders with equal times is noticed (both were tried by hand and are right).
- **Small ones of an account's lint** (v21/22's second run on Windows): a lint that is refused writes its log into `<vault>/.erudition/` and so makes the folder of a vault that was just moved away again; a config that another program holds gives two lines on stderr, not one; `~nobody\x` or a NUL in a path ends a command in a traceback.
- **What the guard's reader of `find` still refuses or lets through** (v21/28's fifth review). Refused though they only count: `awk '{n++} END {print n}'`, `sed -n '$='`, `tee >(wc -l)`, `grep --color -c`, a group with `|| true` before `wc -l`; and filters taken for programs that open files: `tac`, `rev`, `paste`, `shuf`, `perl -ne`, `comm <(find …)`. Let through, as in 0.20.0: `find … | cat $(cat)` and its kind, `head -c0 -c 500`, `wc --files0=-`, `awk` or `sed` that hands the name to a shell itself, a function's name before the pipe, and on Windows other loopback addresses.
- **The child of a git that hangs outlives the judgement on macOS and Linux** (v21/28's fifth and sixth review; older): the git itself is ended, what a wrapper of it started isn't, since it has no process group of its own, and the hook then takes 5 seconds instead of 3.
- **Small ones of the memories to tidy** (v21/15's runs on Windows): a memory that is held back from the list is left out without a word; while a sync deletes and writes a memory again, a question in between isn't kept (1 of 102) or says "no such memory" (5 of 102), and the next one is right; reads that name a memory by a link's name put together with `Join-Path`, by `\\?\C:\…`, by `\\localhost\C$\…` or through `wsl cat /mnt/c/…` don't count, so the memory may be listed as unopened (Delete asks first and can be undone for 30 days).
- **Small ones of the commands that open a memory** (v21/15's fourth review): a quoted text with braces and a space in it (`bash -c 'cat ~/.claude/{projects/a,x}/memory/*.md'`) counts for another project's folder too; a very long command that repeats one step can take 5 to 30 s to judge in PowerShell (`gci a | gc | ` for 19,000 characters), where the ticket says a second; `foreach ($f in gci src -Recurse) { if ($f.Name -match 'memory') { gc $f.FullName } }` and five forms like it count as opening every memory, though the folder is named (use an unknown variable only when the loop's own list doesn't name one); missed are a function whose `param(…)` and command share a line, and `-in 'memory','notes'` (a comma in `_IN_A_PATTERN`). Keep on a memory that is held and has just changed says "There is no such memory"; a kept group that lost a member leaves the section at "couldn't look" when one more file can never be read. Tests missing: deleting a mirrored copy by its id, and a single kept memory whose file is held.
- **Small ones of the rules' lint** (v21/21's first review): another account's client terms can be read through a config folder that is a link to that account's (it needs a shell, which could read the file); "This is not enforced: nobody looks" and "Answer in prose only" pass as marks; a Stop can miss or repeat a client term's line (two lines that are alike once masked, more than five of them); spellings it misses: a hyphen, no space or `%20` for the space, bold inside the name, `’` for `'`, `&amp;`, a name over two quoted lines; a common word as a term flags ordinary prose (README should say so); an account that is given the list of accepted rules can test a guessed line against skills it can't see.
- **Sessions whose folder is gone leave Inputs** (found by v21/14; since v20): a session is matched to its repo by the folder it ran in, and a worktree is deleted when its work is merged. 158 of 227 sessions of this repo ran in folders that are gone, so Inputs counts 68 where the baseline had 111, and the look on 2027-01-06 can compare shares only. Keep a session's repo once it is known (`.erudition/`, by session, for the accounts that may see it).
- **A count can tell whether two hidden paths are one note** (v21/14's first review): on an account's page "read N files" counts a note once by whatever path a subagent named it, so a transcript crafted for it learns that two paths it may not see lead to one note, though neither name nor place.
- **Small ones of a subagent at work** (v21/14's third round): one that has reported its end can be woken by a background task of its own, writes on and reports again (7 of 106 in the background, for 13 seconds to 23 minutes); until that second report it counts as ended and its numbers stand still. One that another subagent started has no "still running" of its own. A pause of over half an hour, as when the computer sleeps, says "no end known" until up to five minutes after the subagent writes on (none of 395 calls had one). Of two reports in one message only the first counts (none was seen). A call that failed and one of more than 40 turns ago aren't in the view, though the subagent works. A skill that runs as a subagent (19 of 435 files) stands under "Other subagents".
- **Small ones of the subagents' files on Windows** (v21/14's run there): a folder that another program holds without sharing makes its subagents vanish until it is let go; a short name (`A-LONG~1.MD`) counts as a file of its own in "read N files"; a hard link to another account's transcript is read (someone would have to make it on purpose, with access to both). From its second run: Git Bash reads `linked/../menu.md` behind the junction, Erudition beside it, so two files can count as one (cure: resolve the link before `..`, for Bash's paths only); one file read straight and through a junction counts twice; the Story's "Read N files" still counts a session's own spellings apart (`story.js`; cure: the key that the subagents use).
- **Small ones of the PowerShell guard** (v21/30's build): `memoryuse.py` keeps a reader of PowerShell of its own beside `psread.py`; the comparison with PowerShell's own parser isn't in the repo; a `settings.json` that can't be read gives two lines in doctor; the commands for access list git-guard three times in one message; the guard of the MCP merge tools doesn't see that a group of the person's own covers them.
- **More small ones of the deny rules** (v21/19's last build): Erudition's rules stay for good in a settings file when its account is renamed or the folder goes to another account; `git init` in `~/.t3/worktrees/<repo>` closes its checkouts, as in 0.21.0, and in a folder of a granted, linked repo it closes that folder for the accounts that share it; granted clones deeper than one level below a linked folder count only when linked themselves; a session start reads each mapped project's note when the project has a folder without a valid note.
- **Small ones of an approval** (v21/19's fifth round): T3 Code's home, its worktrees and the memory folder are denied as written, not where links lead; a link can close an unclaimed repo without a remote outside the projects folder, or one that holds other clones; a second link can close a repo that is granted by its link's name when its real folder is named otherwise; an account without a config folder on this machine could make one that is a link, which closes `plans/` and the like at its target; removing or turning a link drops the old place's rule; a settings file that was emptied is never written anew, and the account is named each time until someone repairs it; `.mirror-*` and `.memory-*` files of killed runs stay; on a macOS volume that tells `A` from `a` the second of two such files is skipped. From its fifth review: an account taken out of the manifest keeps its last rules, so its granted repo stays open and an approval doesn't say so; settings copied to a new config folder leave rules nobody owns; a T3 Code checkout of a granted repo that lies behind a link is closed to its account (all three as in 0.21.0).
- **More Windows spellings the guard lets through, as in 0.20.0** (v21/28's sixth round): `C:/../Users/…`, `/proc/self/root/c/…`, `/proc/sys/DosDevices/C:/…`, `//?/GLOBALROOT/…`, `../../…/c/…`. And the check of the MCP merge tools has no time limit, unlike the shell's.
- **The canary's forms run a Windows machine out of client ports with six workers** (v21/13's last round): two of its tests open about 45,000 connections, and Windows has 16,384 ports. Four workers hold.
- **More of the guard's rare forms** (v21/28's sixth review): Windows spellings that pass as before (`/PROC/cygdrive/…`, `/proc/self/cwd/…`, `C:Users/…`, `//127.1/C$/…`, a `file:` address that ends in `?x`); 2,000 `file:` addresses with percent signs in one command are too much to judge at once.
- **Small ones of the update button** (v21/10): during an install the bar over the page says "Erudition has stopped"; Home says nothing of an install that runs once the toast is gone, only Health does; doctor's older line on the version stays under "To fix" until doctor runs again.
- **What the first move leaves behind** (v21/26's runs on Windows): the page's server of 0.20.0 stays stopped after the move until the page is opened again; a folder renamed to `.old` whose deletion was refused is never tried again; a leftover `erudition-mcp.prev` isn't mentioned.
- **"Keep" can say busy though it was kept** (#196's first run on Windows): the answer after a click is built once the file is written, and another tab that holds a kept file for more than half a second turns it into "busy". The next look shows it kept, and pressing again changes nothing. Cure: once the change is made, answer without the list when it can't be told.
- **More small ones of the rules' lint** (v21/21's run on Windows): a note that another program holds and whose name has a client's term in it is named in full in the line that says it couldn't be read; a term with an umlaut that was saved as ASCII became `?` and is never found; a terms file saved as `….txt.txt` isn't noticed; a Stop that is killed while it writes leaves its `.write-*.tmp`; an access lock or a config folder the account may not read is passed over in silence at the personal Stop, as one that is held for a moment is; a terms file of 5,000 everyday words makes a Stop slow.
