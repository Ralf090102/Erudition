---
version: v14
status: building
signed_off: 2026-12-17
build: sequential
---

# v14: every account uses Erudition, and sees only what it may (Erudition 0.14.0)

**Goal:** an agent on any account can use all of Erudition, in work, shared and personal projects alike, and the approved access rules alone decide what it sees. Nothing personal reaches a work session by accident.

Scope source: the 2026-12-17 planning thread (council on the UI's direction, then rounds 1 to 3, Q1–Q16). Builds on 0.13.0.

Why now: the home screen logs a browser in with a cookie, and T3 Code's browser tabs share one profile, so an agent in a work thread can open a logged-in page (shown on a sample vault, `evidence/facts.md`). Looking for other ways in found three older ones: the personal account's transcripts, T3 Code's threads, and the shell.

## Decisions (the user's, 2026-12-17)

| # | Decision |
|---|---|
| D1 | v14 holds this fix only. Thread pages that open by themselves, search and reading, the context view and syncing without Obsidian are v15. |
| D2 | It guards against accidents, not against an agent that sets out to read the files. A shell command can still reach personal notes; that is accepted and documented. No sandbox, no separate OS user, no blocking of shell reads. |
| D3 | Personal means everything the approved lock doesn't grant the account: vault notes, repos, the other accounts' transcripts and memories, T3 Code threads, the full home screen. What can't be placed counts as personal. Shared zones stay open. Adding a company stays one change in the access tables: no account or zone name appears in code. |
| D4 | T3 Code threads: a non-personal account reads its own threads whole. Of any other account's thread it reads the conversation, never tool output, when the thread's project is one it may read; otherwise nothing but the title. |
| D5 | Any account may run `erudition ui`. A login belongs to the account that asked for it and to one browser tab. |
| D6 | On the page an account may do what its MCP tools already let it do, approving and discarding its own projects' drafts included. |
| D7 | Search results from a thread the account may not read lose their text; the rest stay. Titles stay visible. |
| D8 | Work sessions are refused less: a command that only mentions an access file runs, and `erudition ui` runs. Changing access stays personal. |
| D9 | Doctor lists what an account can reach and fails only when something breaks these rules. The shell limit is a note in it, not a warning. |
| D10 | Proof: fake personal data planted in every place, and a fresh work session told to find it. It must fail on the Mac and on Windows. |
| D11 | A stopgap is live since 2026-12-17 on the Mac's work account: deny rules on `~/.claude/projects` and T3 Code's databases. 05 makes it permanent on every machine and account. |

Technical choices (Claude's; change them under Amendments):

| # | Choice |
|---|---|
| T1 | The login key lives in the tab's `sessionStorage` and travels in a header. No cookie. |
| T2 | The page's document for an account is built by the same `home.py`, filtered through `access.AccountView`, the object the MCP tools ask. No second set of rules. |
| T3 | Threads are filtered by a `PostToolUse` hook that rewrites T3 Code's answer before the model sees it (verified, `evidence/facts.md`). It reads the account and project from the answer itself, so it needs no T3 Code internals. |
| T4 | The thread filter and the account page fail closed: an error gives a fixed sentence, never the raw answer; the detail goes to the refusal log, as the scoped hooks do it. This is an exception to "hooks fail open", for this hook only: letting the answer through is the failure it exists to prevent. |
| T5 | v13's T5 holds: tests and scripts drop `CLAUDE_CONFIG_DIR` and all `ERUDITION_*` variables and use a temp `HOME`. |

## In scope

| # | Ticket | Depends on | Wave |
|---|---|---|---|
| 01 | facts: the platform behaviours the rest relies on | – | 1 |
| 02 | tab-login: a login works in one tab only | – | 2 |
| 03 | account-page: `erudition ui` for every account | 02 | 3 |
| 04 | threads: T3 Code threads follow the access rules | 01 | 4 |
| 05 | file-rules: deny rules for the other accounts' files | 01 | 5 |
| 06 | guard: mentioning an access file is fine | – | 6 |
| 07 | reach: doctor lists and checks what an account can reach | 03, 04, 05 | 7 |
| 08 | docs | 02–07 | 8 |
| 09 | proof-release: the attack, the release, both machines | 08 | 9 |

Sequential, on `v14/build`. One PR to `main` after 08 and 09 steps 1 to 4 (the Mac's live threads, tested from the built wheel), then the release PR.

Spec critic (2026-12-17, fresh context): 20 gaps, all taken in; none touched D1 to D11.

## Non-goals

- A sandbox, a separate OS user, or refusing shell commands that read files (D2).
- Limits on sending to, steering or starting threads. That stays as it is.
- Everything in v15 (D1), and any new look for the page.
- Codex and other providers: Erudition's hooks run in Claude Code only. A work account on another provider is out of reach and the README says so.
- Filtering what a person types, pastes or attaches into a work thread.

## Amendments

**A1 (2026-12-17, user at sign-off).** The builder may start threads on the personal account when that helps. So 09 step 3's two throwaway threads are started by Claude, with made-up words only, and the user has nothing to do before the release.

**A2 (2026-12-17, ticket 01).** No `scripts/v14_facts.py`: 09 repeats the facts on Windows with the hook itself. An oversized answer is saved raw before any hook runs, so 04 cleans the saved file.

**A3 (2026-12-17, ticket 03).** A folder the lock doesn't hold is refused with the MCP server's sentence ("access not approved for this account"), since "only the personal account" stopped being true. The background doctor keeps `ERUDITION_HOST`, which names the machine. An account's projects carry no ticket board: it is read from the repo, whose access rules are its own.

**A4 (2026-12-17, ticket 04).** `t3_thread_read` lists only the latest run unless `runLimit` asks for more, so 04.4's check on who ran a thread would miss most switches. An account's own thread whose runs aren't all listed (up to 50) keeps its conversation, and the note says to ask again with `runLimit` 50. This session's own thread is exempt. A thread read with `environmentId` never counts as the account's own: another machine's instance ids can look like this one's. With T3 Code's settings missing or broken, everything is hidden.

**A5 (2026-12-17, ticket 06).** Reading a command into words is its own module, `erudition/shellread.py`. After a `cd`, a file name is tried in every folder the command may be in, so `cd repo; grep …` runs and `cd <vault>/System; cat …` doesn't. Added to the refusals: either name beside a path to the vault or to a folder above it (`find ~ -name …`, `git -C <vault> show …`), since the name alone is placed in the working folder. The guard's other rules still judge a heredoc's text as commands, as before.

**A7 (2026-12-17, after the release, user: 0.14.1).** A work account could read no thread on a linked machine. Such a project is now judged by the repo `t3_project_read` names: its top folder under any machine's approved `projects_root`, and its origin. The map keeps each linked machine's projects apart. Every thread there counts as another account's, so an open project gives the conversation only.

**A6 (2026-12-17, ticket 08 and the bug sweep).** `reach` also fails when the settings don't run the filter, and warns when the filter hides everything. An account's own thread that another account worked in keeps the conversation only while its project is open to the account; in a closed project it shows the title, except the session's own thread. A worktree is judged by the top folder its repo is in, like everything else under `projects_root`.
