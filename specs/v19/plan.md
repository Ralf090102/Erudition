---
version: v19
status: planning
build:
---

# v19: Check and nudge from the page (Erudition 0.19.0)

## Goal

The page becomes the place you check and nudge a project without opening Obsidian: add an objective or an inbox line, see the project's roadmap, and look at what a thread did and touched.

## Where it comes from

The 2026-12-21 council's B (writes from the page), its smaller half (`backlog.md`, "Adding an objective or an inbox line from the page"), and two features the user asked for on 2026-12-21 during the v18 build: a roadmap of what was built, and a thread's commands with a quick look at a note it touched. Planned while v18 builds (user); released after 0.18.3.

What the code already holds (mapped 2026-12-21):

- Adding an objective exists in the note view: `objectives.change` `add` (`objectives.py:230`), under `logline.vault_lock` with `dailynote.write_atomic`, drawn by `objectives.js`; undo is client-side.
- Nothing on the page writes to an inbox. An account's inbox folder is made by `access_cli` (`00-Inbox/<Name>`).
- `render._attach_board` resolves a project's `repo:` (relative to the host's `projects_root`; a URL skipped; `repo_missing`) and parses `specs/board.md` for the Dashboard. `project.py` reads neither.
- Story (`sessions.story`, `story.js`) has the kinds started, logged, read, changed, compacted; no shell commands. `sessions._program` names a command's program and is used only for context items.
- No panel or dialog exists in `ui_static/`; the note view reads `/api/note` (`reader.note`), a sanitized block tree.

## In scope

| Ticket | What |
|---|---|
| 01 capture | A rail field that adds a note to the account's inbox, held behind Undo |
| 02 project-objective | The note view's "Add an objective" control on the project page |
| 03 roadmap | The project's `specs/` as a timeline on the project page |
| 04 commands | Shell commands in the thread's Story, behind a toggle; a work account sees program and listed subcommand only |
| 05 peek | A read-only side panel for a vault note, from Story, the project page's links and search |
| 06 release | Docs, bug sweep, `release/0.19.0` |
| 07 smoke-run | 0.19.0 on the real setup |

## Non-goals

- Approving or editing access from the page (needs the access commands split into plan and apply first; its own version).
- Memory hygiene (C), context depth (D), correction → skill promotion (G).
- Editing or deleting captures from the page, an inbox view, ticket bodies in the roadmap, a roadmap across projects, command output.

## Decisions

| # | Decision | Why | Beat |
|---|---|---|---|
| D1 | Only B's half that adds an objective (from the project page) and an inbox line | access editing is about a version of work and the riskiest write (user) | all of B |
| D2 | A capture is one note per capture, frontmatter `type: capture`, `captured`, `touched_by` | concurrent writers each get their own file; no collision with obsidian-git or an open note (user) | lines in one `Inbox.md` |
| D3 | A capture is held for the undo window before it is written; a page closed while one is held sends it | undo cancels, no delete path (user) | write, then delete on undo |
| D4 | The capture field is in the rail under search | one place, reachable from every view (user) | Home only; both |
| D5 | The roadmap reads `board.md` and each `plan.md`, no ticket bodies; one vertical timeline, the building version open, the rest one line each; no tabs | ticket files are repo files needing their own reader and access rule; versions outgrow tabs (user) | tabs per version; latest only |
| D6 | A work account's command shows the program plus subcommand for the listed programs (`git`, `gh`, `uv`, `npm`, `pnpm`, `yarn`, `cargo`, `docker`, `kubectl`, `erudition`; wrappers `uv run`, `npx`, `pnpm exec` name the program they run), else the program alone; personal sees the full line | a fixed subcommand vocabulary carries no client text; a homemade script's second word might (user left it to Claude's judgement) | program only; full line |
| D7 | Commands interleave in Story by time behind a collapsed "Show commands" toggle, their own cap of 200 | time order is what makes them readable; they must not push notes out of Story's cap (user) | a separate list |
| D8 | The peek opens vault notes only, read-only, from Story, the project page's links and search | a repo file can be client code; the page shows vault data (user) | any file |
| D9 | v19 releases as 0.19.0, after 0.18.3 | new features (user) | 0.18.x |
| D10 | Outside check: the vault's `erudition lint` passes after page writes and obsidian-git commits them as ordinary edits | judged by something other than Claude or the user (user) | — |

## Amendments

(none yet)
