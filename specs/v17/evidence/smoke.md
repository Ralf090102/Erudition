# v17 ticket 14: smoke run

## Mac, work account (2026-12-21, 0.18.0)

Installed copy: `erudition 0.18.0` (uv tool), page started by the agent hook, opened through `erudition ui --link` in a separate tab. Personal-account steps (the 0.18.0 pin, `erudition doctor`, `erudition upgrade`) not run here: `erudition upgrade` refuses the work account by design ("only the personal account can run erudition upgrade").

| Step | Result |
|---|---|
| 1 upgrade, config, `ui --link` | partly: 0.18.0 installed and serving; `ui --link` prints a working login link. The upgrade itself is the personal account's (pin still 0.16.0, so Health shows "Version failed", as expected) |
| 2 walk | done: Home (1280 and 400, night and day), three real threads (37–51 %; none near its limit), the Erudition project with its graph, all six Settings tabs, a note, a search, Memories, Log, Health. No horizontal scroll on any view; no console error from the page (one 403 came from a hand-made request) |
| 3 nothing personal, as the work account | pass: every note and project link on Home, the project view, its `/api/project` links (8 notes, all under `01-Projects/Erudition`, `01-Projects/Libra`, `00-Inbox/Shared`) and the search results sit inside the account's zones; the rail lists only the seven projects it may log to |
| 4 real Compact, server off and on | not run: needs a throwaway thread, and switching a server writes the work account's live `settings.json` |
| 5 other machines | open: wingoat11 still on 0.16.0 (waiting upgrade). "A linked machine's thread on Home" can't pass as written: `linked_machines` was dropped in 01 (facts §8), Settings › Home says so |

### Findings (for 0.18.1, each with its own test)

1. **The project view drops inline code from Why and State.** `project._paragraph` reads `note.section`, which comes from `lint.Note.prose`, where inline code is blanked for linting (`lint.py:179`). On the Erudition note: "( on PyPI, MIT)", "stdlib , ;", "pinned in .".
2. **Home's bars stay uncoloured until the thread's own page has been opened.** Cards read "In use, what fills it isn't known yet" and draw one grey segment; the Erudition card turned coloured only after its thread page had asked for the split. D6 says every thread shown carries its bar coloured by what fills it.
3. **The split is slow:** "Asking what fills it…" for 15–30 s on a 146k thread at 400 px.
4. **The breakdown's groups and labels:** under Tool results sit `skill_listing`, `deferred_tools_delta`, `instructions` and "Meta text"; T3 puts skills under Memory and notes and MCP tools under Connected servers. Raw ids also label the ridge's points (`SKILL_LISTING`, a full note path in capitals); "Bash ×4" and "Bash ×2" are two rows.
5. **Thread titles keep skill words:** "Bug reports $assignment 1) Model: N/A…" on Home (R9).
6. Small: after a search, Home's status region still announces "6 results".
