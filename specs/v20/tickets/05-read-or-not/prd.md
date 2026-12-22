# 05 read-or-not

The project page's Inputs: what the note declares, how often sessions that called for it read it, and what they read often without it being declared (D1, D7, D8, D9).

## What the user sees

1. A section "Inputs" on the project page, after Roadmap, when the note declares inputs or something is read often undeclared. Its head says "last 30 days, 109 sessions".
2. A row per declared input, in the note's order: its label ("always", "when planning, version, backlog"), its why muted, and under it a line per target: the target, "read in 38 of 60 matching sessions", and its size as "≈6k tokens".
   - A target never read although 3 or more sessions matched says "never read" in place of the count, in the page's ordinary text with the words doing the work; nothing is red.
   - An input no session matched says "no session matched".
   - A target that isn't there says "not in the repo" or "no such note". A note the viewer may not read isn't listed at all.
3. Below, "Read often, not declared": notes and Markdown files read in 3 or more of the sessions, the most read first, at most 8 and then "N more": the name, "in 16 sessions", its size.
4. The closing line: "Reads by subagents aren't counted. A search in a file counts as reading it."
5. A note's name opens the peek; a repo file is text.

## Behaviour

1. `inputsread.py` (`Comparison` from the seam) answers `/api/inputs` `{path}`: refusals as `/api/roadmap`'s; null when there is no section to draw; else `{"state": "ready" | "reading", "done", "of", "days": 30, "sessions", "repo": "here" | "away" | absent, "inputs": [{"label", "why", "matched", "targets": [{"said", "kind", "path"?, "read", "tokens"?, "missing"?}]}], "undeclared": [{"name", "path"?, "sessions", "tokens"?}], "more"}`.
2. **Which sessions**: those of the accounts the viewer may see (`threadpage.config_dirs`), written in the last 30 days, the newest 200 of the project, that `provider.glance` lists (one with a prompt), not Erudition's own runs. A session is the project's when `sessionrepo.of` says so for its first folder; each distinct folder is asked once per answer, since that walks the vault for an account.
3. **What a session read**: `Record.reads`, made comparable: `sessionrepo.repo_path` under the session's roots gives the repo path, so a file of another repo the shell went to is left out; a vault path a note (`reader`'s resolution; a declared archived note counts, an undeclared one is left out of 5); any other path is left out. Where the note says `vN`, any `v<number>` counts, so v18's plan read in v18 counts for `specs/vN/plan.md`; a version it spells out counts for itself alone (D9).
4. **Matched**: `always:` by every session, `when` by one whose `Record.words` hold one of its words (`inputs.matched`).
5. **Undeclared**: notes and `.md` files read in 3 sessions or more that no input names. Left out: archived notes, the project's own note, `CLAUDE.md` and `AGENTS.md` files (loaded by the program), notes the viewer may not read, and Daily notes. A file the session wrote and then read counts like any read.
6. **Sizes**: characters now / 4, `≈`; for `vN` the newest version's file. **What is said of the repo**: unless the viewer may read the note's repo (`roadmap._may_read`, judged before the folder is looked for), `repo` is absent and its targets carry neither `missing` nor `tokens`, whether or not the folder exists. When the repo isn't on this machine, `repo` is `away`, the targets carry neither, and the section says "The repo isn't on this machine."
7. **Work**: sessions are read in one background thread per server, the newest first, each kept in memory by path, size and modification time; asked again, only changed ones are read. While it works the answer says `reading` with `done` and `of`, and gives what it has; the page asks again every 2 s until `ready`. A changed note only recounts. Nothing is written to disk. `stop()` ends the thread, and an error in one transcript skips it.
8. The numbers are a function of its own (`inputsread.compare(declared, sessions) -> …`) that the walk test can call later.
9. The page asks when the project's view opens or is loaded again, never with the home poll; until the first answer nothing is drawn.

## States

- Reading: the rows with their labels and targets, no counts, no "never read" and no "Read often" list, and "Reading sessions: 40 of 109" in the head.
- No block in the note, but often-read files: "This note declares no inputs." above the list.
- No session in 30 days: the declared rows with "no session yet".
- The route fails: the section says why with "Try again"; the rest of the page as it is.
- 400 to 1280 px, night and day.

## Non-goals

Subagents' files; a chart; a per-session drill-down; editing the note; scoring what is undeclared and read once or twice; areas.

## Files

**May touch:** `erudition/inputsread.py`, `erudition/ui_static/project.js`, `erudition/ui_static/project.css`, `tests/test_inputsread.py` (new), `tests/test_ui_routes.py` (its own cases), `tests/test_canary_v6.py` (its own section at the end), `tests/page_world.py` and `tests/fixtures/page/*.json` (its own data), `scripts/ui_checks/project.py`.
**Must not touch:** `erudition/sessions.py`, `erudition/inputs.py`, `erudition/threadpage.py`, `erudition/loadtree.py`, `erudition/project.py`, `erudition/ui.py`, `thread.*`, `style.css`, any hook module, `README.md`.

## Depends on

01, 02, the seam.
