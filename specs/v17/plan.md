---
version: v17
status: planning
---

# v17 (draft: the list so far, not grilled)

Scope source: the 2026-12-19 planning thread. The user has more to add; nothing below is settled, and no ticket exists yet.

## Candidates: new capability

| # | Item | From | Known today |
|---|---|---|---|
| S1 | Search T3 Code threads from the page; threads of linked machines in the list | backlog, After v15 | T3 Code has its own thread search; see S7's rule |
| S2 | A subagent's own context window on the thread page | backlog, v16 D5 | v16 counts only the text a subagent returned |
| S3 | Approving and editing access from the page | backlog, v13 and v15 | `access_cli.approve`, `zone_grant`, `zone_add` mix decisions with terminal prompts; the manifest edit takes no lock. Needs a plan/apply split first. Personal account only |
| S4 | The page as a desktop app | backlog, v13 | wraps the same page and API; phone stays out (threat model) |
| S5 | A project view that isn't the note: each project concise, in parts, no long scroll | user, 2026-12-19 | Home's project rows link to the note reader (`home.js` `projectsCard` → `noteLink`), which draws the whole note |
| S6 | Home's threads: every row opens, and each shows its context as v16 does (the breakdown), not one number | user, 2026-12-19 | a row is a link only when its session is bound to a T3 thread (`threadpage.listing`, `thread` null otherwise); a row shows "% full" or a token count only |
| S7 | Active and working threads in place of "Recent threads"; Erudition doesn't repeat what T3 Code does | user, 2026-12-19 | `sessions.recent` lists the 12 newest sessions per account, whatever their state |

## Candidates: fixes to v15 and v16 (the user put them in v17, 2026-12-19)

| # | Item | Where |
|---|---|---|
| P1 | Key the split cache by the transcript's account as well as the session id | `sessions._cache_file` |
| P2 | `/api/count` asks which account is calling | `ui.py` |
| P3 | Prune undone context-setting change records, or index them by thread | `.erudition/sessions/changes/` |
| P4 | "Compact now": a question opening between the check and the send takes the text as its answer | `threadpage.compact` |
| P5 | Wall-clock limits in `tests/test_thread_hook.py` fail under heavy load | tests |
| P6 | `PAGE_FILTERS` entries for objectives, drafts scoping, `/api/look` and never-used items | `tests/test_canary_v6.py` |
| P7 | Ctrl-C on Windows ends `erudition ui` cleanly: never run there | the user's Windows machine |

## UI review (2026-12-19)

Walked on the real site as the work account (0.17.1, `erudition ui --link`): Home, three real threads (22 %, 36 %, 87 % full), project notes, search, memories; 400, 560 and 1280 px, light and dark. States the real data lacks came from `scripts/ui_check.py --shots` (worlds normal, quiet, failed, off, much). Four reviewers (the coordinator and three fresh ones, one per area). Each line below was seen on the page or measured; the three marked *code* were also confirmed in the source.

What holds and stays: no sideways scroll at any width, the bar's colours and swatches, tabular number columns, the story's dot and line, first paint of a thread in about 150 ms and a note in about 190 ms, Back and Forward keeping the scroll position, the search in the URL, `/` and arrow keys in search, a visible focus ring in every theme, the confirm step on a memory's delete.

### Faults (wrong today; fixes, no design choice)

| # | Fault | Where |
|---|---|---|
| F1 | Search snippets fall apart into four columns: text, each match and the rest land in separate cells, one result 608 px tall, ten results 5,787 px at 400. The snippet's class `line` is the context tree's four-column grid (*code*: `search.js:80`, `style.css:160`) | search, every width |
| F2 | The same tokens carry different percentages: legend 69 %, tree 63 % on one thread (26 % and 24 % on another). The bar and legend divide by the compaction point, the tree by the model's window (*code*: `context.js` `whole` and `window`). While the split loads the tree read 25 % and the window "1M", then 400k | thread, what fills it |
| F3 | A tree parent smaller than its children: "MCP tools 766" over about 19k of servers (deferred tools, v16 A1), and the server switches sit three levels down under "The rest (2)" | thread, tree |
| F4 | Headings inside a note get a paragraph's gap: `.note .text > * {margin:0}` outranks the heading rule (*code*: `style.css:310`, `313`); h3 is body size; h4 to h6 have no style | note reader |
| F5 | Health's summary says "Both machines fine" over "2 errors, 9 warnings", and shows 0.16.0 for a Mac on 0.17.1 without a mark | Home, Health |
| F6 | Waiting lists every draft: 48 drafts make a 7,211 px page with the failures under all of them (`drafts.js:28` maps drafts whole; other lists cap at 8) | Home, world `much` |
| F7 | "Show all" can't be undone, and "Show all (N)" (expands) and "See all N" (navigates) name two behaviours alike | Home |
| F8 | A search result opens the note at its top with no match marked, though each hit knows its line; a Log result is bold text, not a link; snippets are cut inside words and show raw backticks and table pipes | search |
| F9 | An unknown address shows Home under the wrong URL; Home and the Erudition project note share one tab title | app |
| F10 | Inline code breaks inside words (`overflow-wrap:anywhere`): names split across lines, commas alone on a line; wide tables wrap instead of scrolling | note reader, 400 |
| F11 | Health shows backticks raw and gives Copy to only some commands; "Bakery acme , 5 Mar" has a space before the comma | Home |
| F12 | The growth chart's points sit outside the plot (left −7 to −3 px) and its tip stays up after focus leaves, covering rows | thread, chart |
| F13 | Type off the scale in `DESIGN.md` (22/16/15/13): 15/700 on the viewer tag and fold summaries, 13/700, 12/500, 14/400; the viewer tag is heavier than the page title. Accent on things that can't be acted on ("5 new", "New", chips), against "one accent for what can be done" | Home |
| F14 | The story of a thread shows two events ("Read", "The thread started") for a thread with an hour of work behind it | thread, story (to confirm in grilling: by design or stale) |

### Redesign candidates (each changes what a view shows or where; DIRECTION.md says ask first)

| # | Candidate | Evidence |
|---|---|---|
| R1 | **A project view** (S5): header with status and repo; Why in two lines; objectives (Now, Later) live; State's first paragraph with the rest behind "more"; the project's last five Log lines; open milestones with done ones folded ("19 done"); the newest three decisions and gotchas with a link and count; links and "Linked from" compact; "Read the whole note" as its own view | Objectives start 1,854 px down at 1280 and 3,424 px at 400 on a 9,469 px page; status sits in a closed "Properties" fold; 19 ticked milestones take 828 px |
| R2 | **One way to know where you are and get back:** a single sticky bar with a breadcrumb from the folder (Home › Project › Note) in place of the two back rows; the same bar on memories; tab titles by view | Two back controls take 105 px at 400; after a link "Back" names no place; memories has none |
| R3 | **The thread page in order of what matters:** the fullness number large and beside the bar; a mark on the bar where it compacts and a visible change near full; the breakdown open under the bar; Compact now after it, a main button only when nearly full; State clamped to three lines; the story's latest five; two columns from about 1,100 px (breakdown left, project and story right) | "36 % full" is 13 px muted, far right of the title; at 87 % "compacts soon" is grey 13 px; 6,600 px tall at 400 (breakdown 2,800, project 1,150, story 2,340); 760 px column in a 1,280 window |
| R4 | **The breakdown in a person's words:** legend and tree share three groups (Set-up, Conversation, Vault notes) with MCP servers a first-level row under Set-up; plain labels for `skill_listing`, `deferred_tools_delta`, `task-notification` and the like; repeated rows ("Bash" six times, "Reply" twelve) told apart; memory files as "Global CLAUDE.md", "Project CLAUDE.md"; the mark (reported, ≈) once per group; "Erudition needs this" reworded; "Largest" a top five or gone when the tree is open; deeper indent | Seen on three threads; at 400 three "never used" rows read the same `claude_ai…` |
| R5 | **Turning things off, safely and in fewer rows:** a switch or bordered button, not a text link; the five largest unused then "N more"; one "Turn off all unused" with undo | 54 "Turn off" links make the breakdown 2,700 px on one thread |
| R6 | **A growth chart that reads:** points spaced by step or with idle gaps capped; the dashed line labelled "compacts at 368k", the end labelled with the total now; the running total in the tip | A 32-minute gap squeezes 11 points into 7 px; a flat line with no scale |
| R7 | **Waiting, ordered:** failures, then approvals, then blocked, then drafts, each group labelled, drafts capped at five; "Select all" once two drafts wait; one main Approve per group | Failures sit between drafts and a blocked project; the bulk bar shows only after a tick |
| R8 | **Home at narrow widths, and what leads it:** Projects and threads before the story under about 900 px (or jump links); story lines clamped to two with the outcome on its own line; the account chip only when it isn't the viewer's; Appearance in a closed fold; one "Today"; sync status in the header line; one container pattern and left edge for every section | Projects start 3,180 px down at 400; lines run 4 to 8 rows; "tuncarp" on every line of "tuncarp's view"; Appearance takes 300 to 450 px |
| R9 | **Threads on Home** (S6, S7): one unit a row, titles without `$skill` words and cut at a word, a tooltip with the whole title, the bar in v16's three colours | "34 % full" beside "140k tokens"; "…$assignment There is a mismatch on the ap…" |
| R10 | **Reading a long note:** text capped at about 70 characters a line; a contents list from h2 and h3 on a note over three screens; tables at 13 to 14 px that scroll sideways with a fade; mermaid source folded; no card frame under 600 px; "Linked from" with folder, date and the linking line | 97 characters a line at 1280; a 62-item decisions list is 6,193 px; six mermaid blocks 7,969 px; 338 px of text in a 400 px panel |
| R11 | **Links and buttons look like what they are:** links without underline until hover in lists and headings; actions as buttons; Delete quieter than Edit; hit areas of 24 px | Every link underlined ("striped"); "Show what fills it", "Open project", "Add an objective", "Turn off" all look alike; project links 15 px tall |
| R12 | **Small wording and layout:** "0 next" as nothing; a heading over the objective groups on the project card; memory names in words, a copy marked "also in…"; the search box wide enough for its placeholder; Health and Access tables capped and stacked under 600 px; the last split kept, dimmed, while a new one loads | Seen as listed; the split takes 6.3 s on a full thread with a grey bar meanwhile |

### How this lands on the list above

- R1 is S5; R9 is S6 and S7. F1 to F13 are fixes and join P1 to P7.
- R2 to R8 and R10 to R12 are new candidates from the review. R3, R4 and R8 change the layout the 2026-12-17 wireframe pick fixed, so each needs the user's yes and a pass of `design-system` (canvas first, then `DESIGN.md`/`DIRECTION.md`), not a build from this table.

## Design pass (`design-system`, started 2026-12-19)

- **Intake.** Constraints: `DIRECTION.md`'s hard constraints stand (colour roles only, AA in both appearances, no motion under reduced motion, themes set colours only, 400 px to a full window). Usage: glances beside a chat at about 400 px, longer reads in a full window; widths 400, 560, 1280; light and dark. Modes: Home and the thread page are Operate, the note reader and project view are Read. What exists: the committed `DESIGN.md` (lint 0/0) is the v0 and the control. Annoyances: the UI review above and the user's three (a project is the whole note; threads rows that don't open and show one number; recent threads repeat T3 Code).
- **Wireframes, round 1** (greyscale, made-up content, no vault text): canvas "Erudition design", https://claude.ai/artifact/R8LEsLwguNqpmsnWH7EiDG. Thread at 400 px: A gauge first, B tabs, C what to do. Home at 1280: A two columns (control), B side rail, C by project. Project at 1280: A one summary column, B work left and facts right, C tabs.
- **Layout pick (user, 2026-12-19):** Thread A (gauge first), Home B (side rail), Project B mirrored: facts on the left, work on the right. This replaces the 2026-12-17 wireframe pick. The user's note on all three: good as layout, "lacks identity".
- **Identity, round 2** (same canvas, the picked Home and Thread in colour, light): Reading room (serif titles, small-cap labels, deep green rail, brass; the bar as a ruler), Memory map (mono numerals, square corners, near-black rail, one signal orange; the bar as 2 % cells), Strata (today's indigo as the rail, a geometric heading face, the three context hues kept; the bar as three thick layers). Each needs a bundled font and a coloured rail, both on DIRECTION.md's ask-first list.
- **Round 2 rejected (user, 2026-12-19):** "these 3 still look generic". Kept from the current design: the story's dot-and-line timeline.
- **Identity, round 3** (replaces round 2 on the canvas): each direction has a mark, an ownable colour, a face with character and one recurring motif. Rubric (lapis rail, vellum, red italic labels, gold; a red initial E; a lettered tile per project), Blueprint (the whole page blue with a grid, white linework, condensed capitals, yellow for actions; the bar under a dimension line), Marigold (marigold rail, black ink, thick outlines, a heavy grotesque; bars filled by pattern as well as colour). All keep the timeline.
- **Identity pick (user, 2026-12-19): Marigold** ("I like Marigold a LOT"): marigold rail, black ink, thick outlines, Bricolage Grotesque, the three-bar E mark, bars filled by pattern as well as colour.
- **Round 4, Marigold three ways** (same canvas, a row under round 3): Sticker (hard black shadows, labels as marigold stickers), Highlighter (paper rail, thin outlines, marigold as a highlighter under the title, the number and the current place), Night (the dark appearance: ink ground, cream outlines, the rail still marigold).
- **Marigold dropped (user, 2026-12-19):** "nothing is clicking, but we're definitely going there": keep round 3's strength of identity, clean and professional, no marigold. What carried over from Marigold: a solid coloured rail, the three-bar E mark, a lettered tile per project, bars told apart by pattern as well as colour.
- **Round 5** (same canvas, the bottom row): Signal (white page, black rail, rules in place of boxes, heavy tight grotesque, one vermilion), Blue ink (every line, word and fill one blue on paper, tints and hatching for the rest, serif italic numerals), Evergreen (deep green rail, chalk ground, soft cards, lime as a highlighter only).
- **Round 5 not picked; a new approach (user, 2026-12-19):** look at Framer's gallery for inspiration, the layout may change, build it "the way you see fit", three wireframes first. Seen there (the gallery and its Software category, 2026-12-19): a plain sentence as a large serif headline, one object presented on a tinted stage, a floating pill nav or dock in place of a sidebar, bento grids of unequal tiles, a lot of air, large radii, and type as the identity. Those are marketing pages; taken from them is the hierarchy and the type, not their length or their pictures.
- **Round 6, three structures** (same canvas, the bottom row, greyscale, Home and thread each): Briefing (a sentence headline built from the vault's state, pill nav, bento tiles, the fullest thread a dark tile), Stage (the one thing that needs you on a tinted stage with fullness as a ring, the rest in a strip, a floating dock), Index (an editorial index: a huge date, numbered sections on hairlines, no boxes, a 150 px fullness numeral on the thread page). All keep the timeline, the three-bar mark and the project tiles. These reopen the layout pick above (Home B's side rail goes in all three).
- **Round 6 rejected (user, 2026-12-19):** "I am still not happy, in fact I think it became worse", and asked why every round reads generic: the layout, the content, or too little creativity.
- **Council on that question (`llm-council`, 2026-12-19):** none of the three. The target was never defined, and rounds 2 to 5 were one template with the same markup recoloured, shown on thin placeholder content, while `DIRECTION.md` still asked for "quiet". Layout was not the cause. Recommended: stop the rounds, get a reference and a description of what worked, then build one direction by hand on dense content. It would be overturned by a hand-built frame on dense content that still reads generic.
- **The target (user, 2026-12-19):** a reference, the AdVantage Marketing site from Framer's gallery ("though it may not be a good match with the content of our website"), and what Marigold had: "easy to look at, certain important parts attracted my eyes, it looks clean and theres a clear separation, like not everything is blended in"; Blueprint is the counter-example, where everything blended. Whether the page is for living in or for showing is not a question to branch on (user: "pointless").
- **Read from the reference (the live site, 2026-12-19):** near-black ground with a hairline grid, one warm paper region, one red, Anton for huge condensed capitals, Montserrat for text, DM Mono for small spaced labels, outlined dark cards with the selected one tinted red, a red pill for the one action, and a drawn mountain with a dotted red route and labelled waypoints. Shared with Marigold: regions that differ sharply in value, one loud colour spent on few things, a clear focal point.
- **Round 7, "Ridge"** (same canvas, the bottom row; Home at 1280 and the thread page at 400, written by hand, not from the round 2 to 6 template): black ground and grid, a side rail, a sentence headline in Anton with the count in red, a row of large numerals, the fullest thread as the one paper panel, other threads and Waiting as outlined dark cards, the timeline as today. The reference's route becomes the thread's history: a hatched ridge of how the context grew, a drop at each compaction, red dots with mono labels at the costliest moments, a dashed line where it compacts. Red means three things only: needs you, where you are, the one action. Open on it: light appearance, long-note reading, three bundled fonts and a paper role (both ask-first in `DIRECTION.md`), and v15's themes.
- **Ridge accepted as the direction (user, 2026-12-19):** "we are getting close", with changes: it read as selling something, so "sharper, quieter and professional"; no sentence headline; no "Compact now" button unless compacting is almost certainly the right move; the context bar back on every thread, coloured by what fills it; the full breakdown back on the thread page; a better side rail.
- **Round 8, Ridge quieter** (replaces round 7 on the canvas): the date at text size in a header band beside the four counts; titles in sentence case; 8 px and 4 px corners, no pills; red only for what waits on you and the current point on the ridge. Every thread carries a bar in five segments (conversation, tool results, servers, memory, system) plus the hatched reserve, with a legend; the colours are placeholders until checked for contrast and colour-blind safety. Compaction is a sentence ("Compacts by itself at 900k") with a plain link. The thread page has the breakdown tree again, with per-item sizes and a switch per server. The rail holds search, counts per destination, each project's objectives done and thread state, and machines. Five bar colours beside one accent is a new set of roles in `themes.py` (ask-first).
- **Round 8 accepted with changes (user, 2026-12-19):** "So far it looks amazing". Swap Waiting on you and Today on Home (Waiting wider, the timeline a longer column); "Compact" as a plain button that keeps what it frees beside it (the link was too hidden); more of the accent; show the Project view.
- **Round 9** (replaces round 8 on the canvas; Home, Project, thread): Waiting on you under the threads in two columns, Today as one long column on the right; a "Compact" button with "frees 610k" on the featured thread and the thread page; red also on the mark, the fullness number when near the limit, the ridge line, a square before each section label, the newest timeline dot and the one filled button (Answer). Project view, facts left and work right as picked: a header band with the project's counts, then Why, State, Decisions (decision, why, the option it beat) and Links on the left; on the right what waits on you for this project, Objectives with progress (open first, the one in a thread marked), its threads with the bar, and Activity as the timeline. This is S5.
- **Round 9 accepted (user, 2026-12-19):** "okay looks good", with one change: the project's Links should work like Obsidian's graph.
- **Round 10, Links as a graph** (the Project frame on the canvas): a panel across the work side, the project as the red node, one node per linked note (shape and fill by kind: note, memory, daily, project, web link), faint dots for notes one step further, and the plain list behind "As a list". New capability, part of S5. To settle when grilling: it needs link data `home.py` does not build today (outgoing links and backlinks per note); a node is drawn only if `access.AccountView` lets the account see that note, hidden ones are left out and not counted, and the route joins the canary sweep; the layout is computed in the page with no library download unless asked; keyboard and screen-reader users get the list.
- **Round 11 (user, 2026-12-19: "looks good"):** the Links graph moves to the bottom of the facts column on the left (320 px wide), and Activity runs the full height of the work side, ending in a link to the earlier lines. Each objective's state ("in a thread now", "next", the date done) sits under its title.
- **Round 12, the Project layout the user drew (2026-12-19):** three columns. Facts (Why, State, Decisions) | work (what waits on you, Objectives, Threads) | Activity at full height. The Links graph spans the first two columns under them. Open from the user: what the work column shows when nothing waits (drawn so far: the card is absent and Objectives starts at the top).
- **Round 13, panes (user, 2026-12-19: carry the rail's separation into the rest, "be creative with it"):** every view is cut into panes as the rail is. Hairlines run edge to edge, each pane has a header strip, a small cross marks where dividers meet, and a timeline is always the solid pane (no grid) while working areas keep the grid. Home: threads and Waiting on you as two bands on the left, Today as a full-height pane on the right. Project: facts | work | Activity at full height, the Links graph as a band across the first two. Thread: What fills it and Story as full-width bands, Story solid to the bottom.
- **Round 13 not taken as is (user, 2026-12-19):** "its good but you kinda copied the left sidebar", asked for other ideas.
- **Round 14, three other separations** (Home only, a new row on the canvas): Tape (the timeline is a strip of paper torn at both ends, entries in mono, so the record of what happened is paper and what you act on stays dark), Ruler (dividers are measuring edges with ticks, the ridge chart's axis reused as the separator), Slabs (the ground between areas is hatched, the pattern of the ridge and the bar's reserve, and each area is a solid slab on it).
- **Separation pick (user, 2026-12-19): Ruler.** It beat Tape (my recommendation: a second paper region) and Slabs (hatching over the whole page), and the hairline panes of round 13.
- **Round 15, Ruler on every view** (the Ridge row on the canvas): a divider is a line with ticks, the ridge chart's axis reused. Vertical rulers stand left of Today (Home), of the work column and of Activity (Project); horizontal ones sit above Waiting on you (Home), Links (Project), What fills it and Story (thread). Header strips carry no line of their own, and the solid pane ground and the crosses of round 13 are gone.
- **Waiting on:** a light appearance, then `DIRECTION.md` and `DESIGN.md`; what happens to v15's themes and pickable accent; then the user's further v17 items and the grilling.

## Open before grilling

- S1 against S7's rule: T3 Code already searches threads.
- S6 and S7 may be one feature: a list of T3 threads only has no rows that can't open.
- Size: S3 and S4 are each a version's worth of work.
- P1 and P2 are access fixes; inside v17 they wait for its release.
- With the review, v17 is a page version: S5 to S7 and R1 to R12. S2 (subagent windows) fits it; S1, S3 and S4 don't and may each be their own version.
- F1, F2 and F4 are visible defects on the released page; like P1 and P2 they could go out first.
- Which of R3, R4 and R8 the user wants, before any canvas is drawn.

## Amendments

(none)
