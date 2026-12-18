---
version: v16
status: building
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

(none yet)
