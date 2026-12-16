---
version: v13
status: building
signed_off: 2026-12-16
build: sequential
---

# v13: a home screen for the vault's owner (Erudition 0.13.0)

**Goal:** in two minutes, without asking an agent, the owner knows what their agents did, what needs them, and whether anything is broken.

Scope source: the 2026-12-16 planning thread: a readiness council, then the user's own reason for a UI ("only the agents are involved, not me"), then grilling rounds 1 and 2 (Q1–Q18). Builds on 0.12.0.

Why not the rendered Dashboard: it shows project status, next steps and activity. It shows no drafts, no access and no machine health, and nothing on it can be acted on.

## Decisions (the user's, 2026-12-16)

| # | Decision |
|---|---|
| D1 | A local page in the browser, opened by `erudition ui`. It may become a desktop app later, so the page gets all its data from a local JSON API and uses no feature a desktop web view lacks (no service worker, no browser extension, no installed-app API). |
| D2 | Panels in this order: Needs you, Activity, Health, Access, Projects. The first two are large; Health and Access are one-line summaries that open. Projects is the first to cut if the version runs long. |
| D3 | The page shows everything and acts on drafts only: approve, edit then approve, discard. Any other fix is a command with a copy button; the page never runs it. |
| D4 | Clicking a project or a Log line opens the note in Obsidian. No note view, no search. |
| D5 | Only the personal account runs the page. What a work account can read, write and log doesn't change. The page shows every account's activity and drafts. |
| D6 | Login is a one-time link the command opens. The server listens on 127.0.0.1 only. Like every access rule here, this guards against accidental exposure, not against a process of the same OS user that goes looking. |
| D7 | The command stops by itself shortly after the last tab closes. It doesn't start at login. Running it again opens the page that is already running. |
| D8 | "New" means not shown in an earlier visit. A reload within 30 minutes is the same visit. Each machine keeps its own record. |
| D9 | Activity is grouped by project. Manual and session lines are listed, `auto:git` lines fold into a commit count, lines of a non-personal account carry its tag. Similar lines are never merged. |
| D10 | Needs you holds only: drafts waiting, blocked projects, failed doctor checks, an access change not yet approved, a machine with no health report in 7 days (one that never reported counts). Doctor warnings and lint counts are in Health. |
| D11 | Several drafts can be ticked and resolved at once. There is no "approve all". Each action can be undone for 6 seconds. |
| D12 | Opening the page runs doctor in the background when its last result is over a day old. The Refresh button reruns it when a failed check is showing, so a fixed problem goes away (added after the spec critic). Each machine publishes a small health summary into the vault, with no file paths. |
| D13 | Vault memories are copied only into sessions opened in the vault; a setting widens it to every repo. Erudition never deletes or overwrites a file it has no record of writing. |
| D14 | The look is simple: text first, follows the system's light or dark mode. The user picks one of three clickable layouts before any page code is written. |
| D15 | The user decides when the version is good enough to keep. No trial period, no usage counter. |

Technical choices (Claude's; change them under Amendments):

| # | Choice |
|---|---|
| T1 | Standard library only: `http.server.ThreadingHTTPServer`, hand-written HTML, CSS and JS, no build step, no new runtime dependency. |
| T2 | Three layers: `erudition/home.py` builds one JSON-ready dict and knows nothing of HTTP; `erudition/ui.py` serves, authenticates and stops; `erudition/ui_static/` is the page. |
| T3 | `home.py` and `ui.py` never import `erudition.server`, whose import resolves config and can raise `SystemExit`. No other existing load call is refactored in v13. |
| T4 | The UI resolves its vault as the MCP server does: `load_config(in_cwd=False)`, and the manifest from `config.manifest_path`. |
| T5 | Checks run from any account: every child process a test or script starts drops `CLAUDE_CONFIG_DIR` and all `ERUDITION_*` variables and gets a temp `HOME`, then sets only what the case needs. Otherwise a work account's shell makes hooks print `{}` and commands refuse, and a check passes without testing anything. Fixtures that write an access lock live in test files, because the git guard refuses inline commands that name it. |

## In scope

| # | Ticket | Depends on | Wave |
|---|---|---|---|
| 01 | prototype: three clickable layouts, the user picks one | – | 1 |
| 02 | memory-mirror: the Stop hook never destroys memories it didn't write | – | 1 |
| 03 | health: each machine publishes a health summary | – | 1 |
| 04 | home-data: everything the page shows, as one dict | 03 | 2 |
| 05 | ui-server: `erudition ui`, login, start and stop, the JSON API | 04 | 3 |
| 06 | page: the chosen layout on real data, read-only | 01, 05 | 4 |
| 07 | drafts: approve, edit, discard, undo | 06 | 5 |
| 08 | docs: README, WHY, repo CLAUDE.md | 02, 07 | 6 |
| 09 | smoke-run: the real vault, the release, both machines | 02, 08 | 7 |

One branch `v13/build`, one PR to `main` after 08 and 09 steps 1–4. The release PR is 09 step 5.

## Non-goals

- Editing access, running fixes, starting agents, editing or searching notes.
- A desktop app, phone access, notifications, starting at login.
- A page for a work account.
- Auto-approving drafts (its own decision date is 2027-01-02).
- A first-run setup flow for strangers (backlog, "From v13 planning").
- 1.0.

## Amendments

**A1 (2026-12-16, user). Layout A, one column, as a first version.** The real UI design hasn't been brainstormed yet and comes later as its own work. So 06 builds A as the prototype shows it and spends nothing on visual polish; the data API (04, 05) is what must last, and `ui_static/` must be replaceable without touching it. Activity shows 12 lines before "Show all", as in the prototype; the other panels show 8.

**A2 (2026-12-16, ticket 02).** The mirror's record keeps the last index block's text (`index_block`), not a hash of it, so lines Claude added inside the block are found without git. Two files off 02's list changed: `erudition/dailynote.py` (`write_bytes_atomic`, so the mirror copies bytes with the vault's one atomic writer) and `tests/conftest.py` (clears the new setting's variable).

**A3 (2026-12-16, ticket 04).** This machine is never a "machine" item in Needs you, even with no doctor result: opening the page runs doctor, so the item would only flash. The Health panel still shows its state. A source that Needs you shares with another panel (the render model, the access table) costs Needs you that kind only, replaced by an `error` item. The health panel also carries `problems` (this machine's failed and warned checks with detail and fix), and each activity day carries its Daily's path, both for 06.

**A4 (2026-12-16, ticket 05).** `release_check.py wheel` never tested the wheel: run from the repo, `python -c` imported the source tree. It now runs outside the repo, so it fails on a wheel without the page's files. Two small widenings of 05: doctor's age is looked at on every `/api/home` (at most one automatic run a day), and doctor runs with `-P`, so a file in the folder `erudition ui` was started from can't stand in for a module.

**A5 (2026-12-16, tickets 08 and 09).** The memory loss starts at 0.3.0 (the Stop hook), not 0.4; 0.2.0 only on a `sync_memory()` call. When the whole browser is torn down at once (headless, all three ways tried), the page's last requests never leave: the server stops after the 10 min limit and a draft still in its undo time stays a draft. This is 05's crashed-browser case; 09 step 4 also quits a real browser right after an Approve.

**A6 (2026-12-16, user, first try on the real vault).** The page uses the whole window width: two columns from 1100 px (Needs you, then the rest), one below. This replaces A1's single column. Every draft is always listed, under its own heading; the limit of 8 counts the other items only, since drafts come last and were hidden behind "Show all". A card about another machine names this one, says it clears after a doctor run there and a sync (or by removing a renamed machine's entry), and has no copy button.
