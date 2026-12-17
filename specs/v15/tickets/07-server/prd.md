# 07 server

The page's routes over 02–06, a page per thread, and the hook that opens it.

## Behaviour

1. **Binding.** New module `erudition/threadpage.py`. At every Claude session start in T3 Code (`T3CODE_THREAD_ID` set), each account's hook writes `.erudition/threads/<sha256(thread)[:24]>.json`: thread, session, transcript, account, cwd, provider, at. `lookup(thread)` returns it only when the transcript lies inside `<config folder of that account>/projects`; a viewer that isn't personal gets another account's thread answered as unknown. Files older than 60 days are dropped.
2. **Opening.** In the same hook, when all hold: the setting is on; the source is `startup`; T3 Code says `createdBy` isn't `agent` and there is no parent (can't tell: open). It starts the server when none runs (detached, through `launch`'s way, no output with a token in it), asks it for a login link for this account and thread, valid 15 minutes, and adds fact 1's text:
   > Erudition has a page for this thread, and the user has asked for it to open beside every thread they start. Open it once, before you answer their first message: call the T3 Code tool `preview_open` (load it with ToolSearch if you don't have it) with
   > url: <link>
   > Then answer as usual. Don't read, snapshot or click in that page, and don't mention it in your answer.

   Source `resume`: nothing when the server has a page open for this thread. Else, when the thread's page was opened before: the link, with the instruction to call `preview_status` and use it only in a tab that still shows an Erudition page on 127.0.0.1, else to leave it. `clear` and `compact`: only the binding. The whole addition has 5 s; over it or on any error the session starts without it (detail to stderr, for an account through `_scoped_error`).
   It runs in: the personal vault hook, `repo-start` (02), the scoped session start.
3. **On request.** `erudition ui --link` starts the server if needed, prints this thread's link and returns. The session-start text of every account carries one line when the page wasn't opened by it: "If the user asks to open Erudition: run `erudition ui --link` and open the link it prints with `preview_open`." Outside T3 Code nothing is added.
4. **The setting** is per account and machine, `.erudition/ui-settings.json`, changed from the page: `{"open_in_threads": bool}`, default on.
5. **Routes.** All need the key, build the view anew, and are POST with a JSON body unless noted. Errors for an account are fixed sentences.

| Route | Answers |
|---|---|
| `GET /api/home` | as today, plus `threads` (04's `recent`, with the T3 Code thread id where bound), `sync` (state; `lines`, `files` for personal only), `settings`, `counts` for personal |
| `/api/thread` `{thread}` | `title, provider, context {tokens, window, compactions, growth, split|null}, project {name, note, state, objectives, decision}|null, drafts, story, sync`, `state: ok|waiting|unknown|unreadable` |
| `/api/split` `{thread}` | the split, running it if needed; `null` when it can't be had |
| `/api/note` `{path}`, `GET /api/image?path=` | 03 |
| `/api/search` `{query, project?, archive?}` | 03, with 06's outside memories as `extra` |
| `/api/objectives` `{path, request}` | 05 |
| `/api/memories`, `/api/memories/change`, `/delete`, `/undo` | 06 |
| `/api/sync` `{push_access?}` | starts 02 in the background, answers the state; `push_access` only on the personal page |
| `/api/settings` `{open_in_threads}` | saves it |
| `/api/count` `{what: "obsidian"|"search"|"open"}` | counts it |

6. **The thread's project:** from the session's `cwd` through the existing repo-to-project lookup (the scoped brief's), for the personal account too. A session in the vault has none. `state` is the note's `State`/`Status` section's first paragraph; `decision` the first line under `## Decisions`.
7. **The story** joins 04's events, with the thread's Log lines known by event, and folds nothing: folding is the page's. At most 300 events, newest first, `more: bool`.
8. **Home's activity** gets each line's time when the Log has one; otherwise the day.
9. **Sync:** a background sync starts when a page logs in and after each write route (within 2 s, joined). A finished sync shows in the next poll. `held` on access files is never pushed by it.
10. **Counts:** `.erudition/ui-counts.json`, a number per day and kind, 60 days, this machine.
11. **The sweep:** `tests/test_canary_v6.py` covers every new route for each account, plain and with things broken.
12. The wording of CSP gains `img-src 'self' blob:` and nothing else. `PROTOCOL` goes up.

## Edge cases

The agent opens the link after 15 minutes (the page says it isn't logged in and how to get a link). Two threads starting at once with no server: one server, two links. A forged binding file naming another account's transcript. A thread whose transcript was deleted. A thread that ran on both accounts: the last session's account owns it. A bound session on a provider without an adapter: `unknown` with the rest shown. Windows: no console window.

## Files

**May touch:** `erudition/ui.py`, `erudition/home.py`, `erudition/threadpage.py` (new), `erudition/hooks.py`, `erudition/launch.py`, `erudition/threads.py` (`show`), `erudition/cli.py`, `erudition/guard.py` only if `erudition ui --link` is refused, tests, `scripts/make_snapshot.py`.
