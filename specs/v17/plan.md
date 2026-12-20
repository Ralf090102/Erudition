---
version: v17
status: building
build: orchestrated
---

# v17: the page, redrawn as Ridge, with a project view and settings (Erudition 0.18.0)

**Goal:** every view of the page is rebuilt in the Ridge design the user picked, Home lists the threads that are working now with what fills each, a project opens as a view of its parts with its links as a graph, and the look and behaviour are set from a Settings view.

Scope source: the 2026-12-19 planning thread (the UI review, design rounds 1–16, the scope answers). Builds on 0.17.1. The frames the user accepted are in `specs/v17/design/` (HTML and PNG, night and day: home, project, thread, settings); they are the reference for layout, spacing and wording, and `DESIGN.md` (ticket 02) is the reference for tokens.

## Before v17: 0.17.2 (polish on v16, the user's answer 2026-12-19)

Five fixes go out first as 0.17.2, logged under Post-release in `specs/v16/plan.md`, so they don't wait for the redesign: P1 (split cache keyed by account), P2 (`/api/count` asks which account calls), F1 (search snippets), F2 (one percentage base for legend and tree), F4 (note headings). v17's tickets assume they are merged.

## Facts this plan starts from (2026-12-19, 0.17.1)

- The page is `home.py` → `ui.py` → `ui_static/` (one `style.css`, 384 lines; `home.js`, `thread.js`, `context.js`, `note.js`, `search.js`, `memories.js`, `objectives.js`, `drafts.js`, `server.js`, `app.js`, `dom.js`). `scripts/ui_check.py` holds 98 checks in one file and passed on main; every fault in the review passed them, so each fix needs a check that fails first.
- A theme is already JSON: `canvas` and `accent`, every other role derived in `themes.py` with WCAG AA checked, single roles overridable, a vault's own files in `System/erudition-themes`. Five built-ins (`erudition`, `paper`, `slate`, `moss`, `dusk`), nine accent swatches, three context-bar roles.
- Settings are kept per account by `threadpage.save_settings` (`DEFAULTS`: `open_in_threads`, `theme`, `appearance`, `accent`) and changed through `/api/settings`; there is no settings view, only controls on Home.
- Home's threads come from `sessions.recent` (the 12 newest sessions per account, any state); a row links only when its session is bound to a T3 thread (`threadpage.listing`).
- `threadpage._waits_on_answer` asks T3 Code whether a thread holds a request open. It returns yes, no or unknown, not the question's text.
- A project row on Home opens the note reader on the whole note. Notes follow the vault's note interface (`## Objectives`, `## Decisions`, `## Links`, with Why and State before them); `objectives.py` already reads and changes objectives through `AccountView`.
- No module builds links between notes for the page.

## Decisions (the user's, 2026-12-19)

| # | Decision |
|---|---|
| D1 | The look is **Ridge**: near-black or warm-paper ground with a hairline grid; one contrasting panel a view (paper on night, black on day) for the thing that leads it; one accent, red by default; Anton for numbers and short section labels, Montserrat for text, DM Mono for small spaced labels; 8 px and 4 px corners, no pills; hatching for the reserve and the ridge. It beat fifteen earlier rounds (Design record below). `DIRECTION.md`'s "calm and exact" thesis is replaced. |
| D2 | The accent marks three things only: what waits on you, where you are, and the one action of a view. It is also the fullness number of a thread near its limit, the ridge line, the square before a section label and the newest timeline dot. |
| D3 | Areas are separated by **ruler** dividers (a line with ticks, the ridge chart's axis). It beat hairline panes, a paper tape and hatched gaps. **Settings has no rulers**: tabs across the full width. |
| D4 | No sentence headline. The top of a view is a header band: the view's name at text size and up to four counts. |
| D5 | **Home:** Working now (the fullest thread as the panel with its ridge, the rest as cards), Waiting on you under it at full width, Today as one long column on the right. |
| D6 | Every thread shown carries its context bar, coloured by what fills it, in five groups plus the hatched reserve. |
| D7 | Compacting is a plain "Compact" button with what it would free beside it, on the featured thread and on the thread page. Never a filled accent button. |
| D8 | **Thread page:** the number, the bar and legend, "How it grew" as the ridge, Compact, then "What fills it" as the full breakdown with a switch per server, then Story. |
| D9 | **Project view** in three columns: facts (Why, State, Decisions) \| work (what waits on you, Objectives, Threads) \| Activity at full height; Links across the first two columns under them. It replaces opening the whole note; the note stays one click away. |
| D10 | A project's Links are a **graph** like Obsidian's: the project in the middle, a node per linked note by kind, one step further as faint dots, a list behind "As a list". Its own ticket, cut to the list if it runs long. |
| D11 | Home lists **active and working threads**, not recent sessions. Erudition does not repeat what T3 Code does: no thread search, no archive. |
| D12 | A **Settings view**. The accent is changed there. Tabs: Appearance, Home, Context window, Account and access, Machines, About. |
| D13 | Themes: the user left it to Claude (see T1). |
| D14 | Out of v17: searching T3 threads (S1), a subagent's own window (S2), approving and editing access from the page (S3), the desktop app (S4). |
| D15 | The three fonts are bundled in the package. The page never fetches from the network. |
| D16 | Day appearance: the two grounds swapped, the same structure. |
| D17 | **New since you last looked:** memories saved and decisions recorded since the user last marked them seen, listed at the top of Memories with one "Mark seen" button, and counted beside Memories in the rail. |
| D18 | **The tab's title carries the count:** "(N) Erudition" for N items waiting on you, and "Near limit · " before it while a listed thread is at or past `near_limit`; the page is useful as a background tab. |

Technical choices (Claude's; each can be overturned at sign-off):

| # | Choice |
|---|---|
| T1 | **Themes stay, as JSON, colours only.** The format already derives every role from `canvas` and `accent`, so the redesign costs new derived roles, not a new mechanism. Built-ins become one, `ridge` (night canvas `#0b0b0c`, day canvas `#f4f1ec`, accent `#d42a20`); a kept setting that names a removed built-in gets `ridge`. A vault's own theme files keep working unchanged: the new roles are derived for them and can be overridden like any role. Fonts, rulers, hatching, grid and corner sizes are not themeable. Beat: dropping themes (it would delete working, tested code and the vault's own files would stop loading) and keeping five built-ins (four more palettes to tune against a design drawn for one). |
| T2 | New roles in `themes.py`: `panel`, `panelText`, `panelMuted` (the contrasting panel); `rule` (ruler edge and ticks); `ok` (a working thread's dot); five bar roles `contextConversation`, `contextToolResults`, `contextServers`, `contextMemory`, `contextSystem`, each in a canvas and a panel form. They replace `contextSetup` and `contextNotes`, which stay as aliases (of `contextSystem` and `contextMemory`) until 13 removes them, so the 0.17 views draw until their tickets land; a vault theme that sets one of the two has it applied to its alias with a note in `Theme.notes`. The four removed built-in ids resolve to `ridge` from 02 on. Every pair passes the existing ratios; the five bar colours also pass a colour-blind separation check (02) and are never the only signal (legend, order, labels). |
| T3 | The five groups are assigned in the data, not in the page: Conversation (prompts, replies, the compaction summary), Tool results (tool results, files read, subagent returns, hook text, attachments), Connected servers (MCP tools), Memory and notes (memory files, CLAUDE.md, skills, vault notes read), System (system prompt, built-in tools). Sums stay v16's: the five add up to the same total. |
| T4 | A thread is **working** when its transcript was written in the last 2 minutes, **waiting** when T3 Code says it holds a request open, **idle** otherwise. Home shows working and waiting threads, and idle ones for 2 hours (a setting, 0 to 24). Only sessions bound to a T3 thread are listed, so every row opens. 01 confirms the signals on real threads; if T3 Code gives a better running signal it replaces the 2-minute rule. |
| T5 | "A thread stopped to ask" shows the question's text only if 01 finds a documented way to read it; otherwise the card reads "<thread title> is waiting on your answer". Its button is labelled "Open in T3 Code" (never "Answer", which the frames show) and is the view's one filled button; if 01 finds no way to focus a thread from the page, the card has no button and a second line, "Answer it in T3 Code". Erudition never answers for the user. The search field reads "Search notes" (the frames' "notes, threads" is not built, D11). |
| T6 | "Frees about N" is the Conversation and Tool results groups minus the size of the last compaction summary (or 8 % of them when the thread has never compacted), marked `≈`. "About N turns left" is the room before the compaction point over the median growth of the last 10 steps, shown only from 5 steps on. |
| T7 | Project data comes from one new module, `erudition/project.py`, behind `/api/project`: the note's sections by the vault's note interface, its waiting items, its threads (T4), its activity (its Daily Log lines, objective ticks and dated decisions, newest first) and its links. Why and State show their first paragraph with "more"; Decisions the newest 3 with "All N". Nothing in the view writes except objective ticks, through `objectives.change`. |
| T8 | The graph is laid out in the page by a fixed, seeded force layout written in `ui_static` (no library, no download), capped at 40 first-step nodes (largest link count first, "N more in the list"). A node exists only if `AccountView` lets the account read that note; a note it may not read is left out of nodes, edges, dots and every count. Web links are nodes of their own kind. The list holds the same items and is what keyboard and screen-reader users get. |
| T9 | `style.css` is split by view, `scripts/ui_check.py`'s checks move into `scripts/ui_checks/<view>.py`, and the shared drawing code and every route are created up front (04), so the view tickets of one wave touch disjoint files (Shared contracts). |
| T10 | At 400 px (beside a chat) the rail becomes a menu button in the header band, counts wrap two by two, and columns stack: Home as Working now, Waiting on you, Today; Project in its wide reading order (facts, work, Activity, Links) with Why and State folded to one line each, so the document order and the focus order are the same at every width. The thread page is drawn at 400 first. |
| T11 | Settings keys added to `threadpage.DEFAULTS` per the table under Shared contracts (its type widens to hold whole numbers). Account and access, and Machines, are read-only in v17. |
| T12 | A view is never "done" by tests alone: each view ticket ends with screenshots at 400, 560 and 1280 px, night and day, saved beside the frame in `specs/v17/design/`; the coordinator shows them to the user once a wave (Shared contracts). |

Added beyond the ask, as a practitioner would: every view reachable and operable by keyboard with a visible focus ring; reduced motion honoured; the ridge and the graph each have a text alternative. Outside checks, other than Claude or the user: axe on every view in both appearances, the contrast and colour-blind scripts on the palette, and the canary sweep over every new route.

## Shared contracts (fixed here so tickets built side by side agree)

**Thread state** (T4). One state a thread, decided in this order:

| State | When | Notes |
|---|---|---|
| waiting | T3 Code says the thread holds a request open | beats working. When T3 Code doesn't answer, the thread is not waiting and carries `waiting_known: false` |
| working | the transcript's last write is under 2 minutes old | 01 may replace the rule |
| idle | otherwise, while the last write is under `idle_hours` old | measured from the last write |
| not listed | older than that, or not bound to a T3 thread | there is no "finished" state and no count of finished threads; the frames' "3 finished" is not built |

Order: by share full, largest first; a thread whose share isn't known sorts last, by last write.

**Context groups** (T3). The id is the value of `group` in the data and the suffix of the role:

| id | Role | Label in the breakdown | Label in the legend |
|---|---|---|---|
| `conversation` | `contextConversation` | Conversation | Conversation |
| `tools` | `contextToolResults` | Tool results | Tool results |
| `servers` | `contextServers` | Connected servers | Servers |
| `memory` | `contextMemory` | Memory and notes | Memory |
| `system` | `contextSystem` | System | System |

"Free before it compacts" is a last, uncoloured row of the breakdown. Where a frame's wording differs from this table or from a ticket, the table and the ticket win; the frames are the reference for layout and look.

**Active threads** come from a new route, `/api/active`; `/api/threads` keeps its 0.17 shape until 06 lands and 13 removes it. A row: `{"thread","title","project":{"letter","name","path"}|null,"machine","state","since","waiting_known","tokens","compacts_at","share","near","groups":{"conversation","tools","servers","memory","system"}|null,"reserve","frees","turns_left","ridge":{"points":[[iso,tokens]],"marks":[{"at","tokens","label","kind"}]}|null}`. `groups` comes from the kept split and is null until one exists; the route never asks the program for a split and never calls T3 Code inline (waiting state is read from a cache a background refresh keeps, with its age). `ridge` is given for the fullest thread only.

**Rail data**, the key `rail` in `/api/home`: `{"counts":{"memories":214,"log_today":12,"health_to_fix":2},"projects":[{"letter":"B","name":"Bakery site","path":"…","threads":"1 thread working","done":2,"total":5}],"machines":[{"name":"This Mac","state":"ok","threads":2,"last_seen":"…"}],"account":{"vault":"my-notes","name":"Work","reads":5}}`. A machine other than this one gives `threads: null` unless 01 §8 finds a source.

**New since you last looked** (D17). One mark per account on this machine, `.erudition/ui-marked.json` for the personal account and `ui-marked-<account>.json` for another, named as `home.SeenStore` names its files (`{"marked_at": iso}`; its own file: `ui-seen*.json` already holds the Log lines a visit showed, and a file of another shape resets that store), written only by "Mark seen" (`POST /api/seen`), atomically. With no mark, everything of the last 7 days counts as new. New items: memory files the account may read whose `created` (else the file's time) is after the mark; dated lines in the Decisions of project notes the account may read (and their spill notes) whose date is on or after the mark's date. `/api/home`'s `rail.counts` gains `new` (that total), `waiting` (the Waiting on you total) and `near` (listed threads at or past `near_limit`); `/api/memories` gains `new: [{"kind":"memory"|"decision","title","path","project"|null,"at"}]`, newest first, 50 and the total.

**Settings keys** (T11), kept for the account on this machine (`.erudition/ui-settings.json`):

| Key | Type | Values | Default |
|---|---|---|---|
| `idle_hours` | whole number | 0 to 24 | 2 |
| `linked_machines` | true or false | | true (dropped if 01 §8 finds no source) |
| `today_lines` | whole number | 5 to 50 | 12 |
| `near_limit` | whole number | 50 to 95 | 80 |
| `motion` | text | `system`, `on`, `reduced` | `system` |
| `breakdown_open` | text | `largest`, `all`, `none` | `largest` |

`/api/settings` refuses a request that names any unknown key.

**Static files and routes.** 02 makes the server serve whatever is in `ui_static/` by extension, so no later ticket edits `ui.py` to add a file. 04 creates every v17 module as a stub and registers every route in `state.js`; a view ticket fills its own file and never edits `app.js`, `state.js` or another view's file. Owners: `rail.js`, `ridge.js` (the bar, the ridge and the thread card), `compact.js` (the Compact control, moved out of `context.js` and `thread.js`), `state.js`, `app.js`: 04. `home.js`, `waiting.js`, `drafts.js`: 06. `thread.js`, `context.js`, `server.js`: 07. `settings.js`: 09. `note.js`, `search.js`, `memories.js`, `objectives.js`, `health.js`, `log.js`: 10. `project.js`: 11. `graph.js`: 12. The shared calls, as `ridge.js` and `compact.js` document them at their tops: `bar(groups, reserve, {ground, tokens, total})` (`tokens` drawn as one neutral part when `groups` is null, `total` the whole, by default used plus reserve), `ridge(points, marks, limit, {ground, interactive})`, `threadCard(row, {ground})` and `compactControl({thread, compactions}, frees)`, with `seen(thread, compactions)` called on every answer about the thread.

**Fixtures.** `tests/fixtures/page/*.json` are whole-visit snapshots the server is held to; only 05 and then 08 regenerate them, by the documented command. A view ticket builds its browser worlds inside its own `scripts/ui_checks/<view>.py` from the helpers 04 leaves in `scripts/ui_check.py`, and touches neither the snapshots nor `tests/page_world.py`.

**The user's look.** A view ticket is finished by its builder at "checks pass and screenshots are saved beside the frames"; the coordinator shows each wave's screenshots to the user once, and a change the user asks for is a small change logged under Amendments.

## In scope

| # | Ticket | Depends on | Wave |
|---|---|---|---|
| 01 | facts | 0.17.2 merged | 1 |
| 02 | design-system | 0.17.2 merged | 1 |
| 03 | fixes | 01 | 2 |
| 04 | shell | 02 | 2 |
| 05 | page-data | 01, 03 | 3 |
| 06 | home | 04, 05 | 4 |
| 07 | thread | 04, 05 | 4 |
| 08 | project-data | 01, 05 | 4 |
| 09 | settings | 04, 05 | 4 |
| 10 | other-views | 04, 05 | 4 |
| 11 | project | 04, 05, 08 | 5 |
| 12 | links-graph | 08, 11 | 6 |
| 13 | docs-release | 01–12 | 7 |
| 14 | smoke-run | 13 | 8 |

D17 is built by 05 (data), 04 (rail count) and 10 (the list); D18 by 05 (counts) and 04 (the title).

If 12 is cut (its own first paragraph), the coordinator marks it `cut` on the board with the evidence, and 13 and 14 read "the links list" wherever they say "the graph".

## Non-goals

- Searching T3 Code threads, threads not bound to a T3 thread, any archive of threads (D11, D14).
- A subagent's own context window; approving or editing access; unlinking a machine; the desktop app (D14, T11).
- Editing Why, State, Decisions or Links from the project view (T7).
- A whole-vault graph, dragging nodes, saved layouts (T8).
- A second accent, per-view themes, themeable fonts or shapes (T1).
- New context controls beyond v16's.

## Where the review's findings went

F1, F2, F4, P1, P2: 0.17.2. P3–P6 and the slow hostile-text check: 03. P7 (Ctrl-C on Windows): a User-check in 14. F9, R2, R11: 04. F6, F7, R7, R8, R9, S6, S7: 05 and 06. F3, F12, F14, R3–R6: 05 and 07. F5, F8, F10, F11, R10, R12: 10. F13: 02. R1, S5: 08 and 11.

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


## Design record (`design-system`, 2026-12-19; the rounds that led to Ridge)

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
- **Round 16 (user, 2026-12-19):** the light appearance drawn (the two grounds swapped: paper page, black panel) and a Settings view. Settings as tabs across the full width with no ruler dividers (user, same day); Appearance is the tab drawn.


## Amendments

- 2026-12-19 (the user, at sign-off): **0.17.2 builds in parallel** with waves 1 and 2 on its own branch (no shared files), ships as planned, and is merged into the version branch before wave 3. Wave 1 no longer waits on it.
- 2026-12-19 (the user): **PR shape**: the waves merge into the version branch `v17/build`; PRs to `main` are the 0.17.2 fixes, release 0.17.2, v17 whole (after 13), release 0.18.0, and 0.18.1 if the smoke run finds faults. Each merges on the user's ship through the merge gate.
- 2026-12-19 (the user): **T12 without pauses**: each wave's screenshots are posted to the user and the build continues; a change the user asks for is logged here.
- 2026-12-19 (the user): **01's fallbacks apply without asking**: no way to focus a thread from the page gives the no-button waiting card; no source for another machine's thread sizes leaves those threads off Home and drops `linked_machines`.

(none)
- 2026-12-19 (01's evidence, `evidence/facts.md`): **T4's rule replaced.** The 2-minute transcript rule misses long tool calls (283 s with no write while running) and wakes on bookkeeping writes. A thread is *waiting* when `t3 thread show --json` gives `pendingRequestCount > 0`, *working* when its `status` is `preparing`, `queued`, `starting`, `running` or `waiting`, *idle* otherwise. Only when T3 Code doesn't answer does the transcript rule apply, with `waiting_known: false`. The answers come from 05's background refresh, never inline. 05 also accepts T3 Code's delegated-task thread ids (`%`, over 128 characters), which `threads._THREAD_ID` rejects today, by a separate pattern that admits them without admitting path characters.
- 2026-12-19 (01 §2): **T5 settled.** "Open in T3 Code" is a link to the thread's `link` URL from T3 Code (the desktop app routes it to the thread). The question's text is shown only when the open request's id matches an unanswered question tool call in the transcript; otherwise the fallback sentence. That the app comes to the front is a User-check in 14.
- 2026-12-19 (01 §8, fallback as agreed): **other machines' threads stay off Home** (no source gives their tokens); `linked_machines` is dropped from the settings keys. The Machines tab and the rail still list machines with their state.
- 2026-12-19 (01 §9): **About shows the running version**, and the vault's pinned version when it differs; no newer-version check.
- 2026-12-19 (01 §3): 08 builds links from the search index's `page_links` (wikilinks and in-vault markdown links) and syncs the index once per request; web links aren't stored, so the graph has none.
- 2026-12-19 (01 §6): the slow check's fix is a 500-character word instead of 10,000 (04 item 10).
- 2026-12-19 (01 §4, §7): fonts are OFL 1.1 (ship each `OFL.txt`); DM Mono has no arrows and Anton four, so arrows fall back to Montserrat; the day canvas sits in the theme's `variants.light.canvas`.
- 2026-12-19 (01): `erudition ui` refuses to start from the work account on this machine today (the reason is shown only to the personal account). The smoke run (14) needs it started; if it still refuses then, the user runs `erudition doctor` from the personal account first.
- 2026-12-19 (coordinator, before 05): D17's mark file renamed to `ui-marked*.json`; the planned name was already `home.SeenStore`'s.
- 2026-12-19 (the user, after 02): **a fill role.** `accentFill` with white `accentFillForeground` is the one filled button's colour in both appearances, as the frames draw it (`accent` stays the canvas form for text and lines). **Error and accent stay both red**; an error always carries a word, never colour alone. A focus ring on the panel is `panelAccent`. `DIRECTION.md` accepted as written.
- 2026-12-19 (02's critic): the release check compares the installed wheel's page files with the source folder's, since files are no longer a fixed list. The panel forms of the bar roles are `panelContext*` (`themes.PANEL_BARS`); later tickets read them from there.
- 2026-12-19 (04's report, routed): `note.js` still draws its own "Back to the thread" beside the band's links (R2) and its back words lack the new routes: 10 fixes it. Home at exactly 900 px leaves about 220 px for the main column: 06 lays Home out so it holds at 900. Ridge marks two minutes apart have overlapping hover areas: 07 makes the nearest mark win. The Compact button's label becomes "Compact" (D7) with its checks, done by the coordinator in `compact.js` before wave 4. The slow check now takes 16 s; three other checks take 21 to 36 s from their own waits, accepted.
- 2026-12-19 (04's critic): the rail polls `/api/home?poll=1` and never while the tab is hidden; on the server a poll answers without recording a visit in `home.SeenStore` (the coordinator adds this once 05 lands, since 05 owns `ui.py` and `home.py` now).
- 2026-12-19 (05's evidence, `evidence/page-data.md`): **T6's `frees` subtracts what a compaction keeps.** Measured on two throwaway threads, the planned formula was +27.7 % off on a thread compacted before; `frees` now subtracts the last compaction's `postTokens`, and is within 12 % on both. Names that differ from the contract because 0.17 already uses the planned ones: `/api/thread` gives the state as `thread_state`, and a split's parts and items give their group as `fill_group`. Extra keys: `link` (T3 Code's thread URL) on rows and the thread document, `problems` in `/api/active`. `today_lines` is stored and validated; 06 cuts Today's list with it.
- 2026-12-19 (09's report): three server or shell changes 09 couldn't make in its files, done after wave 4 by the coordinator: "Sign out of this page" ends the login on the server (today `/api/bye` only closes the page, and the key stays valid until it runs out); `/api/look` names a stored vault theme whose file is gone, so Settings can say which file is missing in any tab; the page honours `motion` (reduced turns transitions off). Two timing tests in `tests/test_page_data.py` failed under another session's parallel run on the same machine; by the flake rule they are made load-proof in the same follow-up.
- 2026-12-20 (07's and 09's critics, both PASS; routed to the coordinator's follow-up after wave 4): the ridge's nearest mark wins the hover, in `ridge.js` (04's file, so not 07's), with a check that a mark's label and running total show; the base `.tip` style moves from `thread.css` to `style.css`; message items carry the full tool name (`mcp__<server>__<tool>`) so the thread page counts a server's calls exactly; the page checks that `link` is T3 Code's own host before it becomes an href; the bulk "Turn off the N unused" keeps focus and is checked for a refusal part-way; Settings' machine names never go raw into element ids; Settings re-reads `/api/look` every 10 s rather than 5 s, still inside the 10 s the eval allows only if measured, else kept at 5 s.
- 2026-12-20 (08's critic): `/api/project` on the real vault wasn't timed: `erudition ui` refuses to start from the work account until the personal account runs `erudition doctor`. The timing on the real vault moves to the smoke run (14); synthetic vaults of 2,000 and 5,000 notes held the work account under 300 ms warm (evidence/project-data.md). Fixed by the coordinator: an index error during use reaches the caller as itself; an objective under 12 characters is never dropped as named by a Log line; a note git doesn't track yet gives its file's time as State's date.

- 2026-12-20 (06's critic, FAIL, fixed by the coordinator): Home said "Nothing waits on you." when the fullest thread's question was the only waiting item; it now says "Only the thread above waits on you." The panel opens T3 Code from the row's `link` when the question item is missing, the list's filled button goes to the first question with a link, and an item's drawn number is hidden from screen readers (the `ol` numbers it). Routed: the 900 px check pins the 820 px two-column switch; Home recovers from its own first-load failure.
- 2026-12-20 (10's critic, FAIL, fixed by the coordinator): **Mark seen keeps the newest decision day.** A decision has a day and no time, so marking at its day's end swallowed memories saved after the list was drawn, and `>=` on the mark's day brought today's decision back. `/api/seen` now takes `at` (the newest memory shown, or the decision day's start when only decisions show) and `decided` (the newest decision day shown); `ui-marked*.json` keeps `decided`, never moving back, and decisions through it are seen. A decision written later on a marked day isn't new: a day has no finer order. Also: one mark at a time. 10's change to `scripts/ui_checks/shell.py` (outside its list) is approved: the note's back button went as the 2026-12-19 amendment said, and the check follows the band's "Thread" link. Health's Copy stays personal-only (matches 04's home check). The real-page check as the work account (three longest notes, three searches) moves to 14 with 08's timing, for the same reason. Routed to the follow-ups: the heading says "New in the last 7 days" without a mark and the mark's time with one (`/api/memories` sends it); `nameOf` only rewrites `_` names; the inline-code check at 400 px uses a name that fits; axe at every width; R12's "0 next" check belongs to 06's `home.js:53`; a note's "long" re-measured on resize; a search line not found says so; `views.css` raw 13 px and the table fade's `color-mix` become tokens or roles; a Log day with no lines shows no count.
- 2026-12-20 (11's critic, FAIL, fixed by the coordinator): a re-read of the project (a tick, a rail poll) put a new line on top of Activity while the "earlier" pages already open kept their old lines, so one line was lost and one repeated. The view now reads the open pages again when Activity changes, with a check that opens earlier lines, ticks, and counts each line once. Approved departures: the band's tile drawn by `project.css` from a variable (rail.js untouched); the progress bar and "In a thread now" in the text colour (DIRECTION.md keeps red to its three marks); "N earlier" reads 20 at a time; the view re-reads on each rail poll; 11's change to `scripts/ui_checks/thread.py` ("Open project" leads to the project view). The real-page check moves to 14 with 08's and 10's. Routed to the follow-ups: a check each for "In a thread now", Decisions' "All N" and its close, Why and State folding at 400 px, and Links grouped by kind; the objective's status line inside its `<label>`; `forced-color-adjust: none` on `.progress b`; drop the dead "web" link kind; reuse waiting.js's kind labels and app.js's unknown-page text; spacing off the scale in `project.css`; the view's style on `#page`; Home's sync watcher reloading another view after Home is left (`sync.js` `watch`); Memories' group names show raw folder names ("-code-garden").
- 2026-12-20 (follow-ups critic, PASS): the 24 follow-ups from 06, 07, 09, 10 and 11's critics are built (`v17/followups`); the `/api/look` re-read stays at 5 s, measured (9.7 to 9.8 s at 10 s). **The rail's current-place count is in the text colour, day and night**: axe found the accent count below 4.5:1 on the current place's tint, and DIRECTION.md's accent marks the place itself already. Fixed by the coordinator: a 3 s wall-clock bound beside the CPU timings, the answers helper drops only a closed page's answer, a T3 Code link with a user name is refused, a tool whose server has no key counts by its name. Left for 13's sweep: "7 days" sent by the server, not written in the page; the motion setting before the first `/api/look`; a test that another tab's key outlives one tab's sign-out; Memories' groups named by project, not folder.
