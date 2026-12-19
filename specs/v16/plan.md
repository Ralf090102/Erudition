---
version: v16
status: done
signed_off: 2026-12-18
build: orchestrated
---

# v16: what fills the context, item by item, and turning parts of it off (Erudition 0.17.0)

**Goal:** the thread page names every item that fills a thread's context, says how sure each number is, and lets the owner turn off the setup items they don't need, from the next thread on.

Scope source: the 2026-12-18 planning thread (rounds 1–3, Q1–Q16). Builds on 0.16.0. v15/11 (smoke run) closes on its own schedule; nothing here depends on it.

## Facts this plan starts from (2026-12-18, Claude Code 2.1.352, this thread)

- `claude -p --resume <id> --fork-session --no-session-persistence --output-format json "/context"` (v15's T5) prints, after the category table, three more tables: `### MCP Tools` (`Tool | Server | Tokens`), `### Memory Files` (`Type | Path | Tokens`) and `### Skills` (`Skill | Source | Tokens`, numbers written `~120`). v15 parses the first only. `duration_api_ms` 0.
- `Messages` is one number in `/context`. Each main-line assistant record's `usage` gives the exact context at that step, so the difference between two steps is exactly what came in between.
- The SessionStart hook's `additionalContext`, attachments and every tool result other than vault reads are not measured today.
- The canary's fake `claude` doesn't answer `/context`, so the sweep has only ever seen a null split.
- Claude Code's documented settings (code.claude.com/docs, read 2026-12-18): `disabledMcpServers`/`enabledMcpServers` are what `/mcp` writes, per project in `~/.claude.json`; `alwaysLoad` on a server's config; `skillOverrides` (`on`, `name-only`, `user-invocable-only`, `off`), which `/skills` writes to `.claude/settings.local.json`; a bare `permissions.deny` entry removes a tool's schema from context. Whether a running session picks up any of these is not documented. `/compact` from outside a terminal is not documented. No way removes one message.
- `erudition bootstrap` deep-merges the vault's fragment into an account's `settings.json` (`bootstrap._merge`: objects merge, the fragment's scalars win, lists union), so keys it doesn't write survive it.

## Decisions (the user's, 2026-12-18)

| # | Decision |
|---|---|
| D1 | "More" means four things: the items inside the setup groups (each MCP tool under its server, each memory file, each skill); the items inside Messages by kind (prompts, replies, tool results by tool, files read, notes read, hook text, the compaction summary), largest named; each step's growth on the chart with what it was; and evidence of what could go ("loaded, never used", the largest items). |
| D2 | Messages items cover only what came after the latest compaction, the summary counted as one item. |
| D3 | Each number is marked by where it comes from: none for exact (transcript `usage`), "reported" for `/context`, `≈` for Erudition's estimate. Estimates inside one step are scaled to the step's exact growth, so Messages items add up to the step totals. A one-line key under the list. |
| D4 | Three levels: group → kind or server → item; each sorted by size, top 8 then "N more"; items under 0.5 % of the window fold into "the rest". Readable at 400 px. |
| D5 | A subagent counts as the text it returned, one item each. Its own window is out. |
| D6 | Providers: `Split` parts gain optional `items` (`name`, `tokens`, `source`), the adapter an optional `steps(record)`. A program with neither draws today's bar. Claude Code is the only adapter built. |
| D7 | Every item name that is a vault path goes through `AccountView`; one the view may not read is "a vault note", its tokens still counted. The new keys join `tests/test_canary_v6.py`, and the fake `claude` there answers `/context` with planted names. |
| D8 | Planned and built while v15/11 runs; one release, 0.17.0, both machines after. |
| D9 | Additions: a "largest 10" line above the groups; repeated reads ("facts.md read 3 times, ≈9k") since the latest compaction. Outside check: on a real long thread, Messages items add up to `/context`'s Messages within 2 %, and setup items match `/context`'s tables row for row. |
| D10 | Changing the context from the page: an MCP server off or on, or its tools loaded only when used; a skill off or name only. Not: removing a built-in tool, excluding a CLAUDE.md, removing one message. |
| D11 | A change is written to the thread's account's own `settings.json` (its config folder; the personal account's `~/.claude/settings.json`), so it covers every thread and worktree of that account and no other (Q17 (a), 2026-12-18: T3 Code runs each thread in a fresh worktree, so a repo's git-ignored `settings.local.json` would not reach the next thread, and every account opening the folder reads it). `bootstrap`'s `_merge` keeps keys it doesn't write. Until 01 shows a running thread picks a change up, the page says "Off for this account from its next thread". |
| D12 | An account's page changes only its own account's threads; the personal page changes personal threads only. Nothing `bootstrap` or `doctor` requires can be switched off. Every writing route asks `AccountView` and joins the sweep. |
| D13 | A toggle by each server and skill, "Turn off" by each "loaded, never used" item; one click, a toast with Undo. A "Changed here" list with "Turn back on". The page reads the settings file each time, so terminal changes show. A story event per change, no Daily Log line. |
| D14 | "Compact now" with instructions ships only if 01 shows sending `/compact <instructions>` into the T3 thread compacts the real thread without harm; otherwise it goes to the backlog with the evidence. |
| D15 | Look: build it, then show the screenshots (as v15 A6). |
| D16 | Signed off for an unattended build (user, 2026-12-18: "one shot, I'll be out for the day", orchestrated, as v15's D16): small questions are settled by the coordinator and listed under Amendments; anything that changes a decision above is left out and waits. Push, PRs, merging the build and release PRs on green CI (confirmed by the user, as v15) and releasing 0.17.0 go ahead on green checks only. Steps only the personal account can run (the Mac's upgrade, the personal page side of 04 and 10) become a checklist for the user. |

Technical choices (Claude's):

| # | Choice |
|---|---|
| T1 | If 01 shows `settings.local.json` can't turn a server off, the page writes a bare `permissions.deny` entry `mcp__<server>` there instead (documented to remove the schemas); undo removes exactly that entry. |
| T2 | An image or attachment is one item, estimated from its size (width × height / 750 for images). |
| T3 | "Loaded, never used since the last compaction" shows from the 10th prompt by a person after the latest compaction; a server or skill used before the compaction is not listed. |
| T4 | Each change made from the page is its own file under the vault's `.erudition/sessions/changes/`; the story reads them. |
| T5 | Estimates are characters / 4 for every item, the reply's visible text and tool calls included (`output_tokens` holds thinking that later turns drop, so it isn't used), then scaled per step so a step's items sum to its exact growth. |

## In scope

| # | Ticket | Depends on | Wave |
|---|---|---|---|
| 01 | facts | – | 1 |
| 02 | setup-items | 01 | 2 |
| 03 | message-items | 01, 02 | 3 |
| 06 | settings | 01 | 3 |
| 04 | page-data | 02, 03 | 4 |
| 05 | page | 04 | 5 |
| 07 | changing | 05, 06 | 6 |
| 08 | compact-now | 01, 07 | 7 |
| 09 | docs-release | 05, 07, 08 | 8 |
| 10 | smoke-run | 09 | 9 |

## Non-goals

D5's subagent windows, D10's left-out changes, a second provider's adapter, per-project changes (no Claude Code setting follows T3 worktrees), a Daily Log line for a change, `/compact` through `claude -p --resume` against a live thread.

## Amendments

**A1 (2026-12-18, ticket 01).** From `specs/v16/evidence/facts.md`:
- **T1 resolved: no user-level key turns a server off.** `disabledMcpServers` and `enabledMcpServers` in `settings.json` (user or `settings.local.json`) change nothing; `disabledMcpServers` works only per folder in `.claude.json` `projects["<cwd>"]`, which doesn't follow T3 worktrees (fact 3). So 06 turns a server off with a bare `permissions.deny` entry `mcp__<Server column>` in the account's `settings.json` (fact 6: `mcp__claude-artifacts`, `mcp__claude_ai_Meetings` verified), recorded so undo removes only that entry. Skills use `skillOverrides` keyed by the Skill column as printed (`docs`, `anthropic-skills:deep-research`; the bare part of a prefixed name doesn't match).
- **"When used" isn't settable from settings**: `alwaysLoad` is honoured only on a server's own config entry (fact 3). With tool search on, every server is already "when used" by default, so 06 has two server states (on/off) and no "when used"; D10's third server state is dropped. Turning a deferred server off saves only its share of the `MCP tools` row (~70 tokens a tool), not its schema size: 04/05 show a server's table sum as its schema size, not as its context cost.
- **D11 wording: a running thread picks a change up from its next turn** (live, through the settings file watcher, a few seconds after the write; resumed and new threads too; T3 also restarts an idle thread's process on its next message). The toast says "Off for this account from each thread's next turn" (07 item 2's "now" case).
- **D14 resolved: yes.** Sending `/compact <instructions>` into a T3 thread compacts the real thread (`compact_boundary` `trigger: manual` in its own transcript, instructions honoured) and the thread keeps working, idle or queued behind a running turn (fact 4). 08 is built; the page sends through `t3 thread send <thread> "/compact …"`, which queues behind a busy turn and interrupts nothing.
- **03, first step after a compaction:** it counts from the setup total (`Tokens − Messages` of the split), not from `postTokens`; from `postTokens` the steps overshoot Messages by 13 % on the long thread, from the setup total they match within 0.3 % (fact 2). With no split, it counts from `postTokens` and the step is `unscaled`. 03's prd item 1 is changed to say so. chars / 4 underestimates growth (median 0.44, worst 0.02), so T5's per-step scaling stays required.
- **02:** `### MCP Tools` lists deferred tools too, unmarked (fact 1); "deferred tools stay out" applies to the category row only, and 02 item 3's "items may sum past the part's total" covers it. Parse `< 20` (a `name-only` skill) as 20. T5 never shows T3's own `t3-code` server (only an in-thread `/context` does), so it gets no item and no toggle.
- **06/D12:** on the work account every `User` skill (18) and the `eru` server are required (fact 5); only `Built-in` and `claude.ai sync` skills and the other servers can be switched there.

**A2 (2026-12-18, coordinator).** `tests/test_threads.py::test_wait_queue_and_questions` went red twice under load during 02 (`world.calls() == []`): the stub `t3` is a Python start-up the hook gives `SHOW_TIMEOUT` (2 s). With the timeout forced to 0.01 s the same assertion fails; the `World` fixture now gives the stub 30 s, and the test that wants a timeout still sets its own. Fixed in this version's PR, as CLAUDE.md asks of a flake.

**A3 (2026-12-18, 06 critic).** 06 may extract the path of a scope's settings fragment from `bootstrap.py` into a small public helper both use, so the protected list is derived and never a copy; no change to bootstrap's behaviour.

**A4 (2026-12-18, 03 build and critic).** The cached split's "Vault notes" part carries no note names (the split is served whole by `/api/split`); the names are in `message_items(...)["notes"]`, filtered by 04. Every message item is `{name, kind, tokens, source, times?, target?, target_kind?}`: `name` is a fixed label that never carries content (a tool's name, a kind's label), and whatever can carry content is the `target`, a `path` (filtered by `AccountView` in 04) or `text` (Grep pattern, Bash program, a subagent's description, a reply's first line; dropped on a scoped page). A Bash target is the program's base name only, after `NAME=value` words and wrappers, so no argument or variable reaches the page. `Edit`/`Write` on vault files count as tool items with a path target. 03 regenerated `tests/fixtures/page/acme.json` (the notes total changes by design). This makes 04 §3's "a target that isn't a path is dropped" concrete.

**A5 (2026-12-18, coordinator).** To save a wave, the server halves of 07 and 08 (routes, story event, compact, access sweep) are built in a worktree beside 05, which touches only `ui_static/`, `ui_check.py` and page worlds; the page halves of 07 and 08 follow on the merged tree. The page fixtures are regenerated once, after the merge. 04's live leak check (a work thread that tries personal reads) can't run from the work account, whose own rules refuse the reads; it moves to the user's checklist, and the canary's planted markers stand for it here.

**A6 (2026-12-18, 07/08 server and critic).** Routes as built: `GET /api/context-settings?thread=` → `{settings: {servers, skills, changed, protected, live}}` (`null` for a thread not the page account's); `POST /api/context-setting` `{thread, kind, key, state}` (`key`, not `item`, per 02's item `key`) → `{ok, change}` or `{refused}`; `POST /api/context-setting/undo` `{thread, change}`; `POST /api/compact` `{thread, instructions}` → `{asked}` or `{refused}`, sent as `t3 thread send <id> -` with the text on stdin. A thread waiting on a question would take `/compact` as its answer (`t3 thread send --help`), so the compact route refuses while the thread waits on one, and the page disables the button while a request is out. Undo works from any thread of the same account (not a leak). Change records are never pruned; each poll reads them all (backlog).

**A7 (2026-12-19, the user, close).** v16 closes on the user's word. The user looked at the page on the Mac and used it; the one layout bug found (Home's untimed days on narrow screens) dated from v15 and shipped in 0.17.1 (PR #128). Leak check on the installed 0.17.1 from a work thread: `read_note` and `list_notes` on personal paths refused, the work page lists the probe as "a vault note", 0 hits for either path in its data or text. Not run: comparing the personal page side by side, and the personal-account `bootstrap`/`doctor` after the upgrade (the user's). New wishes for the page go to v17, small fixes to this version's features as polish.

## Post-release

- **Planned 2026-12-19 for 0.17.2 (not built yet; from v17 planning, the user's answer):** key the split cache by the transcript's account as well as the session id (`sessions._cache_file`); `/api/count` asks which account is calling; search snippets drawn as one line of text (the `line` class clash, `search.js:80`); one percentage base for the bar's legend and the tree (`context.js`); note headings keep their own spacing (`style.css:310`). Each with a test or `ui_check` check that fails first.

