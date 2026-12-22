---
version: v19
status: done
build: sequential
---

# v19: Check and nudge from the page (Erudition 0.19.0)

## Goal

The page becomes the place you check and nudge a project without opening Obsidian: add an objective or an inbox line, see the project's roadmap, and look at what a thread did and touched.

## Where it comes from

The 2026-12-21 council's B (writes from the page), its smaller half (`backlog.md`, "Adding an objective or an inbox line from the page"), and two features the user asked for on 2026-12-21 during the v18 build: a roadmap of what was built, and a thread's commands with a quick look at a note it touched. Planned while v18 built (user); 0.18.3 is out since 2026-12-22.

What the code already holds (mapped 2026-12-21):

- Adding an objective exists in the note view: `objectives.change` `add` (`objectives.py:230`), under `logline.vault_lock` with `dailynote.write_atomic`, drawn by `objectives.js`; undo is client-side.
- Nothing on the page writes to an inbox. An account's inbox folder is made by `access_cli` (`00-Inbox/<Name>`).
- `render._attach_board` resolves a project's `repo:` (relative to the host's `projects_root`; a URL skipped; `repo_missing`) and parses `specs/board.md` for the Dashboard. `project.py` reads neither.
- Story (`sessions.story`, `story.js`) has the kinds started, logged, read, changed, compacted; no shell commands. `sessions._program` names a command's program and is used only for context items.
- No panel or dialog exists in `ui_static/`; the note view reads `/api/note` (`reader.note`), a sanitized block tree.

## In scope

| Ticket | What, in build order (D14) |
|---|---|
| 01 capture | A rail field that adds a note to the account's inbox, held behind Undo |
| 04 commands | Shell commands in the thread's Story, behind a toggle; a work account sees program and listed subcommand only |
| 02 project-objective | The note view's "Add an objective" control on the project page |
| 05 peek | A read-only side panel for a vault note, from Story, the project page's Links and search |
| 03 roadmap | The project's `specs/` as a timeline on the project page |
| 06 release | Docs, bug sweep, `release/0.19.0` |
| 07 smoke-run | 0.19.0 on the real setup |
| 08 one-loader | After the release, no new behaviour: one place that loads the config, the manifest and the note interface, and `hooks.py` split |

## Non-goals

- Approving or editing access from the page (needs the access commands split into plan and apply first; its own version).
- Memory hygiene (C), context depth (D), correction → skill promotion (G).
- Editing or deleting captures from the page, an inbox view, ticket bodies in the roadmap, a roadmap across projects, command output.

## Decisions

| # | Decision | Why | Beat |
|---|---|---|---|
| D1 | Only B's half that adds an objective (from the project page) and an inbox line | access editing is about a version of work and the riskiest write (user) | all of B |
| D2 | A capture is one note per capture, named `YYYY-MM-DD HHmm <first words>.md`, frontmatter `type: capture`, `captured`, and `touched_by` only as `notewrite.provenance` gives it | concurrent writers each get their own file; a time-first name can't clash vault-wide (lint L6) without looking at notes the account can't see (user, critic round) | lines in one `Inbox.md`; words-only names |
| D3 | A capture is held for the undo window before it is written; a page closed while one is held sends it | undo cancels, no delete path (user) | write, then delete on undo |
| D4 | The capture field is in the rail under search | one place, reachable from every view (user) | Home only; both |
| D5 | The roadmap reads `board.md` and each `plan.md`, no ticket bodies; one vertical timeline, the building version open, the rest one line each; no tabs | ticket files are repo files needing their own reader and access rule; versions outgrow tabs (user) | tabs per version; latest only |
| D6 | The viewer decides: personal sees the command's first line (redacted, 200 characters); any other account sees a program only if it is on `KNOWN_TOOLS`, else "a script", plus a subcommand from that program's fixed list; wrappers' targets follow the same rule | a program's own name can be client text (`./acme-deploy.sh`, `npx @acme/x`); only fixed vocabularies are safe (user left the subcommand to Claude; known-tools-only by the user in the critic round) | any program by name; program only; full line |
| D7 | Commands interleave in Story by time behind a collapsed "Show commands" toggle, their own cap of 200 | time order is what makes them readable; they must not push notes out of Story's cap (user) | a separate list |
| D8 | The peek opens vault notes only, read-only, from Story, the project page's links and search | a repo file can be client code; the page shows vault data (user) | any file |
| D9 | v19 releases as 0.19.0, after 0.18.3 | new features (user) | 0.18.x |
| D11 | The roadmap's repo is one folder name under this machine's `projects_root`, contained when resolved; another account sees it only for a repo of a zone it holds. One resolver serves the Dashboard and the page | an account can write its own project note's `repo:`, so a path would read any repo on the host (critic) | `render`'s join as it is |
| D12 | A capture carries a client id; a repeated id writes nothing and answers the first path | a retried request must not write a second note (critic); one whose first try crashed before the note was written still writes it (review) | — |
| D13 | Adding an objective from the project page uses the existing control unchanged: no section choice | moving it is one click in the note view (the project page has only the tick boxes); keeps 02 small and shared (user, critic round) | a Now/Later/Someday choice |
| D14 | Built in the order 01, 04, 02, 05, 03, each merged to `main` when done. 03 is last, and may move to a later version without holding 0.19.0 | 01 and 04 carry the risk (a new write, and what a work account sees of a command), so they get the most time on `main`; 03 is the largest and nothing needs it (user, 2026-12-22) | 01, 03, 04, 02, 05 |
| D15 | A work account's inbox is the `00-Inbox/` folder of its own `professional/<account>` zone; a shared zone's inbox never counts | an account can hold a shared inbox too, and "the one inbox it may write" then names two (review) | the only `00-Inbox/` entry among all its zones |
| D16 | The roadmap has its own route, asked when the view opens, not in `/api/project` | this repo's is about 180 KB, and the project page asks `/api/project` again every 30 s and for every older Activity page (review) | a `roadmap` key in `/api/project` |
| D10 | Outside check: the vault's `erudition lint` passes after page writes and obsidian-git commits them as ordinary edits | judged by something other than Claude or the user (user) | — |

## Amendments

- 2026-12-22, review against `main` at 0.18.3 (user agreed to the fixes and the order the same day). Order (D14), the inbox (D15) and the roadmap's route (D16) are decided above; the rest:
  - **01:** the field stays usable while a capture is sent; the id is recorded before the note is written; a login that ends blanks the field; signing out waits for held captures.
  - **02:** the section is `### Now`, else directly under `## Objectives`; a note whose `## Objectives` is empty gets the control.
  - **03:** read by the shapes the real boards and plans have (run on this repo's and one other's, 2026-12-22): columns by name, statuses that aren't one word, `**Goal:**`, amendments in paragraphs.
  - **04:** the rule for a work account reads a command line by line and skips shell words. Run over 10,234 commands of a work account it names 96.5% (the first wording about 84%) and prints no word outside the ticket's lists. What the time, `failed` and subagents mean is written down, and commands older than the events shown wait for "Show more".
  - **05:** only links that name a note open the peek; "Open the note" and "The rest of …" still go there. A search result keeps its marked line.
  - A fresh critic then read every ticket against the code: 21 findings and 13 small ones, all taken. The largest: a capture asks for a sync, and its Undo goes when it is sent; the rail hears `/` before the peek can; a missing repo tells a work account nothing.
  - **06, 07:** no reviewer is needed in this repo since 0.18.2, so the agent merges on green; the pin's lessons from v18's smoke run.
- 2026-12-22, the sweep of the whole version (06), six findings, all fixed: a link that leads to itself in a repo's `specs/` ended the whole Dashboard on Python 3.11 and 3.12; Undo on "Added to inbox" under an open peek put the line where nobody could reach it (the peek closes first); a bullet starting with "p" broke in the peek, a short one in the note view too (before v19); a list that starts at 3 was numbered from 1 in the peek; a finished version had the dot of one being built.
- 2026-12-22 (07, smoke run, and the close by the user): 0.19.0 runs on both machines, and the walk on the Mac found no bug. The vault's interface leaves `00-Inbox/` out of lint, so D10's rule for a capture runs only once the note is moved. Not reported: a capture seen in an open Obsidian window, and the page on Windows.
- 2026-12-22 (maintenance, user): v19 is open again for one cleanup with no new behaviour, ticket 08, the step agreed between v19 and v20. The user approved its shape and an unattended build the same day. Back to `done` when 08 is merged.
- 2026-12-22 (08, built): five PRs, no behaviour changed on purpose. A first review of the tests-only PR failed it: seven gaps, among them the deny rules' config source, which the ticket had wrong and the code right. All closed; a second review passed. Loading the session hooks only when one runs came out of the last review: `git-guard`, which runs before every shell command, had become 1 to 3 ms slower to import.
