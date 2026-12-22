---
version: v18
status: done
build: sequential
---

# v18: Ridge, polished (Erudition 0.18.3)

## Goal

The page keeps Ridge's palette, faces, layout, ridge and ruler, and loses the signs of slop an unslop audit found in it: red only where DIRECTION.md says, one kind of divider, chart labels that are words, and header labels that fit on one line.

## Where it comes from

On 2026-12-21 the user installed unslop (heydamir/unslop, CC BY 4.0) as a user-scope plugin for the work account and ran its audit on 0.18.1. Its verdict was **light slop**: Ridge is a designed screen, so polish mode applies, and nothing is redesigned. The user compared three wireframes (before, A "polish inside Ridge", B "unslop's full rules") and picked **A**. The wireframe was a scratch file of that session; what it shows is written into the tickets below, so nothing depends on the file.

The audit, each finding with where it lives:

| # | Sign | Where |
|---|---|---|
| S1 | Three kinds of line compete: the page's hairline grid, the rulers and card borders | `style.css` `body` background |
| S2 | Counts and "new" in red, which DIRECTION.md says never happens | rail `N new`, `N to fix`; `.new` in Log |
| S3 | Header tile labels wrap onto two lines | Home `THREADS WORKING`, `WAITING ON YOU`; project `OBJECTIVES DONE`, `LAST TOUCHED`; Settings `KEPT FOR` holds a 4-line sentence |
| S4 | The ridge chart carries up to six boxed labels; the step labels are raw ids and paths (`01-PROJECTS/BAKERY/BAKERY.MD`, `MULTIEDIT`, `NOT IN THE TRANSCRIPT`) that overlap | `ridge.js` `place`, `threadpage._label` |
| S5 | Red on decoration: waiting cards' index (`01`), account tags and search's kind chips on the red-tinted surface, ticked checkboxes | `waiting.js`, `.tag`, `search.js`, `style.css` checkbox |
| S6 | Raw folder names: a memory's place in search reads `-code-shop` | `search.js` |

Kept on purpose: uppercase mono labels (the drafting-sheet voice, B's change), Anton section labels, the ruler, the one filled button. The project view's lowercase decisions ("prices in one table.") are the test vault's own text, not a bug.

## In scope

| Ticket | What |
|---|---|
| 01 quiet-ground | S1 and S2: no background grid; rail counts muted, Health's with a red dot; `.new` not red |
| 02 tiles | S3: one-line tile labels on Home and the project view; Settings' sentence out of its tile |
| 03 ridge-labels | S4: boxes only for where it compacts, each compaction and now; steps as dots named by their file or tool |
| 04 quiet-marks | S5 and S6 |
| 05 red-rule | A page check that fails when red is used outside DIRECTION.md's list |
| 06 release | DESIGN.md and DIRECTION.md brought in line, README if it describes any of it, the `release/0.18.3` PR |
| 07 smoke-run | 0.18.3 on the real setup, with v17's remaining smoke steps (Windows, a real Compact, a server off and on) |

## Non-goals

- B: sentence-case labels, 12 px mono, no tracking.
- Any new colour role, face, weight, divider or panel (DIRECTION.md's ask-first list). This version only removes things.
- The page writes (the council's B), memory hygiene (C), context depth (D) and correction → skill promotion (G). They move one version on: v19 onward.
- Copy changes beyond the labels named here.

## Decisions

| # | Decision | Why | Beat |
|---|---|---|---|
| D1 | v18 is this polish, released as 0.18.3; v17 closes now with its Mac smoke half done, and its Windows half and step 4 move to v18's smoke run | nothing left half-open; the next smoke run runs them anyway (user, 2026-12-21) | keep v17 open; log A as v17 post-release polish |
| D2 | Tile labels get shorter words, the tiles keep their width | the title area keeps its width at 1280 and 560 (user) | wider tiles |
| D3 | The background grid goes, with its `--grid-line` variable and DESIGN.md's `spacing.grid` token; DIRECTION.md records the departure from the frames | the ruler is the one divider, as the thesis says (user) | keep the token unused |
| D4 | The red-rule check, A on the other views, and the casing check are in scope; the casing "bug" was the fixture's own text | user's picks | — |
| D5 | Build sequential | 01, 03, 04 and 05 all touch `style.css` or DIRECTION.md, so no wave has two tickets with disjoint files | orchestrated |

## Amendments

- 2026-12-21 (user, mid-build): v18 releases as 0.18.3, not 0.18.2; `release/0.18.3` sets `__version__` from 0.18.2 to 0.18.3 (0.18.2, the review policy, shipped from its own branch first and is merged into `v18/ridge-polish`).
- 2026-12-21 (01): with the grid gone, axe could measure the page behind the breadcrumbs and failed `link-in-text-block` on their links (colour alone, WCAG 1.4.1) in 15 checks. The crumbs links now carry a muted underline, the same mark as the page's other in-text links.
- 2026-12-21 (03): the thread page names its steps in `context.js`, not through `_label`, so `ridge.js` exports `stepName` (the same file-name rule) and `context.js` uses it; the ticket's file list had missed it. The v17 shapes file (`specs/v17/evidence/page-data.md`) is rewritten with the fixtures, as its test requires. `check_leaving_search_takes_its_count_off_the_status_line` waited for the word "Projects", which only the old ridge box drew; it now waits for Home's Working now heading.
- 2026-12-21 (05): the red-rule check found a note's blockquote bar in `--accent-surface` (decoration, outside DIRECTION.md's list); it is `--border` now, in `views.css` (04's file, outside 05's list). The allowlist leaves out what the walk can't see (pseudo-elements and box shadows: the rail's current edge, the section square, the newest timeline dot, the project tile) and says so; the check plants two linked questions on Home so the one-action count can fail.
- 2026-12-21 (06, bug sweep, `code-review` high over `origin/main...v18/ridge-polish`): 6 findings (2 important), all fixed, each with a check that failed first: a memory note in the vault was placed in search by its raw folder (`Memory`), now "In your notes" (`search.js`); a step whose largest item is a path with an empty target lost its name, now the tool's (`threadpage._label`, `ridge.js` `stepName`); the thread page's pressed setting kept the red tint (`--accent-surface`), now the code surface as a tag (`thread.css`); the project card's "01 · Question" had a 10 px gap from the flex row (`project.js`, `project.css`); DESIGN.md's grid bullet and its short list of red uses (now pointing at DIRECTION.md's).
- 2026-12-22 (CI, PR #146, outside the tickets; the user picked Intel runners over arm64 with automatic reruns and over macOS after merge): release PRs run macOS on `macos-26-intel`, not `macos-latest`. GitHub is short of arm64 Macs and cancels a job no machine picks up in about 15 minutes: 7 of about 40 of our macOS job attempts since 2026-12-18, #145's smoke job three times in a row. The macOS smoke job is now a step of each Python's first shard, so 5 macOS jobs become 4. One unsharded job per Python was the first plan, but Intel took 19 m 57 s of the 20-minute limit (run 50942992595); in 2 shards the slowest took 10 m 45 s and the whole run 11 m 18 s (run 50946395800), 3962 of 3962 tests on each Python both times. The cost: CI no longer tests arm64, and each Intel job compiles `cryptography` (about 1.5 minutes; its newest release has no Intel Mac wheel).
- 2026-12-22 (07, smoke run): Health's band had a tile label on two lines ("Note errors"), which 02's check missed because it didn't walk Health; now "Notes", read out as "Errors in notes", and the check walks Health and Log. The upgrade's first try failed on uv's stale index (`uv cache clean erudition-mcp` fixed it); left as found, since it's uv's cache.
- 2026-12-22 (close, user): v18 closes with 07's Mac half done and 0.18.3 installed on Windows; the Windows vault's pull (doctor's stale-pin failure) and the page opening there are left to the user.
