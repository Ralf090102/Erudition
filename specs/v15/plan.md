---
version: v15
status: done
signed_off: 2026-12-17
build: orchestrated
---

# v15: the owner's page for each thread (Erudition 0.15.0, then the design release)

**Goal:** every thread has an Erudition page beside it that shows what the agent is working from, and you can look anything up there without opening Obsidian.

Scope source: the 2026-12-17 planning thread (rounds 1 and 2, Q1–Q20, the wireframe pick, the coverage table). Builds on 0.14.1.

Layout: the wireframe canvas "Erudition wireframes" (private), frames `E-thread`, `E-open`, `E-note`, `E-home`. Its content is made up.

## Decisions (the user's, 2026-12-17)

| # | Decision |
|---|---|
| D1 | Out: changing what is in the context, a full note editor, a phone or desktop app, approving access changes in the page. |
| D2 | The page opens by itself in each T3 Code thread the user starts, with a setting to turn it off. Agent-started threads are skipped where Erudition can tell. A closed tab stays closed until asked for. Asking ("open Erudition") always works. |
| D3 | Thread page, top to bottom: search box and Home; the thread's title, how full the context is, compactions; drafts waiting; the project's state, objectives, last decision; the story. The story is newest first: notes read and changed, Log lines, compactions, the start. Reads in a row fold into one line. |
| D4 | The context bar shows its parts in colour without a click (changed by the user 2026-12-17, was: on click). "Show what fills it" opens the list and the chart of how the thread grew. |
| D5 | Changed notes show what changed, taken from the conversation Claude Code saved. |
| D6 | Objectives: tick, untick, add, reword, move between Now and Later. No delete. A line someone else changed first is shown, never overwritten. |
| D7 | Memories: the vault's, and those Claude keeps per project outside it. Correct or delete; deleting asks first and can be undone for 30 days. An account's page changes its own account's memories only. |
| D8 | Reading: text, tables, checkboxes, images, links, backlinks. What only Obsidian can draw shows as plain text with "Open in Obsidian". |
| D9 | Search as you type over notes, memories and Log lines, with the matching line; narrow to one project; the archive only on request. No T3 Code threads. |
| D10 | Personal sessions in any repo sync at their start and after each turn, set up by `erudition bootstrap`. The page syncs when it opens and after a change. An account's session or page learns "synced" or "failed", no more. A conflict stops and says so on the personal page. Access files that differ from the pushed ones are never pushed silently: the personal page names them and offers "Sync now". |
| D11 | Home: the story over all projects, recent threads with how full each is. The personal page lists every account's threads on this machine, an account's page its own. |
| D12 | What depends on the agent's program sits behind one small adapter per provider. Claude Code is the only one built now. |
| D13 | The page counts its opens, searches and "Open in Obsidian" clicks, on this machine only. |
| D14 | 0.15.0 ships the functions in the plain look. The design follows after a few days of use, and belongs to this version. Success: a week of normal work without needing Obsidian to look something up. |
| D15 | Nothing personal reaches an account's page: every new route asks `access.AccountView` and joins the canary sweep. |
| D16 | Sign-off given before the tickets were written, for an overnight build (user, 2026-12-17): small questions are settled by Claude and listed under Amendments; anything that changes a decision above is left out and waits. Push, merge, release 0.15.0 and the upgrade of both machines are approved, on green checks only. If opening had proved unreliable it would ship off; ticket 01 measured it reliable. |

Technical choices (Claude's):

| # | Choice |
|---|---|
| T1 | `SessionStart` gives the agent a login link and asks it to call `preview_open` once. |
| T2 | A thread is tied to its Claude session by a file per thread, written at session start from `T3CODE_THREAD_ID` and the hook's input. The server trusts it only as far as the transcript lies in the config folder of the account it names. |
| T3 | Markdown is parsed on the server by `markdown-it-py` (new dependency, pure Python) into a JSON tree with an allow list of tags; the page builds elements from it. No HTML string ever reaches the page. |
| T4 | Transcripts only grow, so each is read from where the last read ended. |
| T5 | The split comes from `claude -p --resume <id> --fork-session --no-session-persistence "/context"`, one at a time, cached per session. |
| T6 | Each function is a module with no HTTP in it (02–06), so they build in parallel; 07 wires them to routes, 08 draws them. |

## In scope

| # | Ticket | Depends on | Wave |
|---|---|---|---|
| 01 | facts: does the page open, and what a session knows | – | 1 |
| 02 | sync: personal sessions everywhere, one sync function | – | 2 |
| 03 | reader: a note as a page, and search | – | 2 |
| 04 | sessions: the story, the context, its parts | 01 | 2 |
| 05 | objectives: change one line safely | – | 2 |
| 06 | memories: list, correct, delete, undo | – | 2 |
| 07 | server: routes, thread binding, opening, counts | 02–06 | 3 |
| 08 | page: the thread page, reading, search, home | 07 | 4 |
| 09 | docs-release: README, bug sweep, 0.15.0, both machines | 08 | 5 |
| 10 | design: the real look | 09 and days of use | 6 |
| 11 | smoke-run: the design release, the week, leftovers of v13 and v14 | 10 | 7 |

Wave 2 runs in parallel worktrees: disjoint files, no shared types. 03 takes memories as plain tuples, so it doesn't need 06. Everything after is one line of work on `v15/build`.

## Non-goals

D1, plus: searching T3 Code threads; threads of linked machines; a provider other than Claude Code; ticking checkboxes inside a note (only a project's objectives).

## Amendments

**A1 (2026-12-17, spec critic).** 25 gaps, all taken in. One touches D10: a personal session in the vault itself keeps pushing access changes at its Stop, as it does today; the hold covers sessions in repos and the page. Changing the vault's own flow is the user's call. Settled 2026-12-18 (user): the vault's own sessions don't hold access changes back; they push them at Stop as before.

**A2 (2026-12-17, ticket 04).** "How full" is measured against the point where threads really compact, when that is known. `/context` names a 1M window, but this machine's threads compact by themselves at 364k to 370k tokens, so a share of the window would say "35% full" right before it happens. `limit` is the latest automatic compaction's `preTokens` for that account and model, kept with the windows; without one it is the window less the reserved part. The list names both numbers.

**A3 (2026-12-17, ticket 04).** A bug found on the way: Claude Code now stores MCP answers as `{"result": "…"}`, so the digest no longer sees that a session logged itself and may draft it again. Fixed in 07 (`transcript.py`).

**A4 (2026-12-17, ticket 06).** In an account's trash list a deleted vault memory it may read shows, and its undo is `refused`.

**A5 (2026-12-18, reviews).** Settled by the coordinator overnight: a sync never touches a merge, rebase or cherry-pick that is under way and says so; it pushes only where a plain `git push` would; a vault inside a code repo isn't synced by the repo hooks; after a remote hung, those hooks skip the network for 5 minutes; "Someday" folds like "Later" beside a thread; the story says "The thread started", since an agent may have started it; `repo_hooks = false` also stops the page from opening in repos, since one hook does both.

**A6 (2026-12-18, the user, ticket 10).** The layout stays: the user likes the page and wants it polished. Taken instead of hi-fi options on the canvas: the user picked "build it, then show me". Ticket 10 now holds the user's list:
- **Themes as JSON, shaped like T3 Code's.** A theme names `canvas` and `accent` in hex; the rest of the palette is derived from them. `colors` overrides single roles, and `variants.light` or `variants.dark` does that for one appearance. Role names follow T3 Code's where they mean the same thing, so a T3 Code theme file mostly works. A theme carries no CSS: only colours, so a theme file can't run or load anything.
- **Built-in themes** ship in the package. The user's own themes live in the vault at `System/erudition-themes/*.json`, so both machines share them. An account sees a vault theme only if its view may read that file (the canary sweep covers it). The built-ins are always there.
- **Accent:** indigo by default, and the user can pick any accent over the theme's own. **Appearance:** system, light or dark. Theme, accent and appearance are kept per account with the other page settings.
- **Every derived palette passes WCAG AA** for each text and background pair it uses, in both appearances, whatever accent is picked. The server derives the palette, so tests check that.
- **Motion:** short, subtle transitions on hover, folds opening, changes between screens, toasts and the context bar filling. All of it goes when the system asks for reduced motion.
- **Responsive** from the panel beside a thread (400 px) up to a full window.
- Release as 0.16.0 when every check passes, then both machines get it through personal threads, as with 0.15.0.

**A7 (2026-12-19, ticket 11, the two sweeps).** `/code-review high` over v13's diff (v0.12.0..v0.13.0: 9 findings) and over 0.14.1's (v0.14.0..v0.14.1: 8). Settled by the coordinator:
- **Memory mirror:** the record now gains a `writing` entry before the first file is replaced (the digests each file may hold, the index blocks, whether it is a first run), and the final record, still written last, drops it. A crash between the copies and the record leaves copies the next run knows as Erudition's. v13/02's "written atomically and last" still holds for the final record. Schema stays 1.
- **Linked machine threads, all toward closed:** a linked project's origin is the remote T3 Code names `origin` (`repositoryIdentity.locator.remoteName`), anything else or any other answer shape is "no origin", which stays closed even when a zone claims the folder by name; off a Windows drive path, folder names match exactly; an ssh alias host on a linked machine matches no remote prefix and is never resolved here; an `environmentId` equal to `<T3CODE_HOME>/userdata/environment-id` is this machine. 0.14.1's stored `"origin": null` entries count as no origin.
- **Changed with the user (2026-12-19):** a corrupt or unknown-schema mirror record no longer keeps every differing file for good (v13/02 prd:50 said "treated as empty"). The run takes a copy as Erudition's when the vault's git history holds its bytes at that path, as an upgrade's first run does, and deletes nothing; the `writing` entry carries `adopting`, so a crash in that run doesn't turn the next one into a deleting first run.
- **Left as decided:** the health summary stays in the tracked vault (v13 D12). The cookie finding no longer applies (v14 T1), nor `erudition ui` in the refused-commands sweep (v14 D5).

**A8 (2026-12-19, the user, close).** v15 closes on the user's word: they will use the page daily from here, which stands in for ticket 11's week of use. Ctrl-C on Windows was not run; it moves to `specs/backlog.md` "Left from v15 at close". The sweep fixes and the narrow-screen story fix shipped as 0.17.1 (PRs #127–#129).

