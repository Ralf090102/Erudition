# 07 server

The page's routes over 02–06, a page per thread, and the hook that opens it.

## Behaviour

1. **Binding.** New module `erudition/threadpage.py`. At every Claude session start in T3 Code (`T3CODE_THREAD_ID` set), each account's hook writes `.erudition/threads/<sha256(thread)[:24]>.json`: thread, transcript, provider, at, nothing else, since a shell can forge it. `lookup(thread)` works the rest out: the account is the one whose `<config folder>/projects` holds the resolved transcript (`~/.claude` is personal, with or without a lock), else unknown, never from the environment; the session is the file's name and must be a UUID; `cwd` comes from the transcript. A viewer that isn't personal gets another account's thread answered as unknown. Only T3 Code's own session binds or opens: a `claude -p` run inside a thread inherits the thread's id, and `CLAUDE_CODE_ENTRYPOINT=t3-code` with it (measured), so a hook whose environment has `CLAUDE_CODE_EXECPATH` is a nested one: Claude Code sets it for the commands it runs (`CLAUDE_EFFORT` only for models with effort levels), and T3 Code's own session start lacks it. When a session of another account binds a thread, the hook tells a running server (`/control/bind`), which drops the thread's keys of other accounts. Files older than 60 days are dropped.
2. **Opening.** In the same hook, when all hold: the setting is on; the source is `startup`; T3 Code says `createdBy` isn't `agent` and there is no parent (can't tell: open). It starts the server when none runs (detached, through `launch`'s way, no output with a token in it), asks it for a login link for this account and thread, valid 15 minutes (it keeps the server alive that long, and a closing page never shortens that), and adds fact 1's text:
   > Erudition has a page for this thread, and the user has asked for it to open beside every thread they start. Open it once, before you answer their first message: call the T3 Code tool `preview_open` (load it with ToolSearch if you don't have it) with
   > url: <link>
   > Then answer as usual. Don't read, snapshot or click in that page, and don't mention it in your answer.

   Source `resume`, and `startup` in a thread that was opened before: nothing when the server has a page open for this thread. Else, when the thread's page was opened before: the link, with the instruction to call `preview_status` and use it only in a tab that still shows an Erudition page on 127.0.0.1, else to leave it. `clear` and `compact`: only the binding. The whole addition has 5 s; over it or on any error the session starts without it (detail to stderr, for an account through `_scoped_error`).
   It runs in: the personal vault hook, `repo-start` (02), the scoped session start.
   Between page and server: `/control/login-link` takes `{account, thread?}`; `/api/login` answers `{key, thread: id|null}`; `/api/ping` and `/api/bye` take `{page, thread?}`; `/control/thread-open {account, thread}` answers `{open}`. The first login from a thread link writes `.erudition/threads/<hash>.opened`. The server the hook starts prints no link: its output goes to a log file.
3. **On request.** `erudition ui --link` starts the server if needed, prints this thread's link and returns. The session-start text of every account carries one line when the page wasn't opened by it: "If the user asks to open Erudition: run `erudition ui --link` and open the link it prints with `preview_open`." Outside T3 Code nothing is added.
4. **The setting** is per account and machine, `.erudition/ui-settings.json`, changed from the page: `{"open_in_threads": bool}`, default on.
5. **Routes.** All need the key, build the view anew, and are POST with a JSON body unless noted. Errors for an account are fixed sentences.

| Route | Answers |
|---|---|
| `GET /api/home` | as today, plus `sync`, `settings`, `counts` for personal |
| `/api/thread` `{thread}` | `title, provider, context {tokens, window, compactions, growth, split|null}, project {name, note, state, objectives, decision}|null, drafts, story, sync`, `state: ok|waiting|unknown|unreadable` |
| `/api/threads` | 04's `recent`, with the T3 Code thread id where bound; its own route because a first read is slow |
| `/api/split` `{thread}` | the split, running it if needed; `null` when it can't be had |
| `/api/note` `{path}`, `GET /api/image?path=` | 03, plus `open`: the absolute path for Obsidian |
| `/api/search` `{query, project?, archive?}` | 03, with 06's outside memories as `extra` |
| `/api/objectives` `{path, request}` | 05 |
| `/api/memories`, `/api/memories/change`, `/delete`, `/undo` | 06 |
| `/api/sync` `{push_access?: version}` | starts 02 in the background, answers the state; with `push_access` from an account, 403 |
| `/api/settings` `{open_in_threads}` | saves it |
| `/api/count` `{what: "obsidian"|"search"|"open"}` | counts it |

   `sync` is `{state: syncing|synced|failed|conflict|held|off, at, lines, files, version}`; for an account only `{state: syncing|synced|failed, at}`, with `conflict` and `held` as `failed` and `off` as null. Every `note` in Home's document becomes `{path: vault-relative, open: absolute}` or null, and `SCHEMA` goes up. `NoNote` and `NoMemory` are 404 with one sentence. `warnings` become one fixed sentence for an account.
6. **The thread's project:** from the session's `cwd`: the mapped folder, then a note's `repo:`, and no fallback (the scoped brief falls back to a top project; leave it as it is). One lookup with `view | None`. A session in the vault has none. `state` is the note's `State`/`Status` section's first paragraph; `decision` the last top-level bullet under `## Decisions`, as `_last_decisions` reads it.
7. **The story** joins 04's events, with the thread's Log lines known by event, and folds nothing: folding is the page's. At most 300 events, newest first, `more: bool`.
8. **Home's activity** gets each line's time when the Log has one; otherwise the day.
9. **Sync:** a background sync starts when a page logs in and after each write route (within 2 s, joined). A finished sync shows in the next poll. `held` on access files is never pushed by it.
10. **Counts:** `.erudition/ui-counts.json`, a number per day and kind, 60 days, this machine.
11. **The sweep:** `tests/test_canary_v6.py` covers every new route for each account, plain and with things broken.
12. **Left by wave 2:**
    - `context` gains `limit` (plan, A2): `sessions` learns it from automatic compactions and caches it beside the windows; `recent` rows carry it too. `share` (0 to 1) is `tokens / limit`, null without one.
    - `transcript.py` unwraps `{"result": "…"}` as `sessions` does (plan, A3), one shared helper.
    - `recent` leaves out `claude -p` runs started inside a thread: they carry `entrypoint: t3-code` but not T3 Code's `promptSource: sdk`; check on real transcripts of this account, numbers only.
    - An image answer carries `Content-Security-Policy: sandbox; default-src 'none'; style-src 'unsafe-inline'`.
    - Refused changes from an account go to the refusal log, as over MCP. `/api/objectives` takes project and area notes only.
    - `story` gets the vault's projects folder, `split_for` the vault, `recent` the cache folder. One `Reader` per transcript lives in the server. `record.events` never leaves the server unfiltered.
13. The wording of CSP gains `img-src 'self' blob:` and nothing else. `PROTOCOL` goes up.

## Edge cases

The agent opens the link after 15 minutes (the page says it isn't logged in and how to get a link). Two threads starting at once with no server: one server, two links. A forged binding file naming another account's transcript. A thread whose transcript was deleted. A thread that ran on both accounts: the last session's account owns it. A bound session on a provider without an adapter: `unknown` with the rest shown. Windows: no console window.

## Files

**May touch:** `erudition/ui.py`, `erudition/home.py`, `erudition/threadpage.py` (new), `erudition/hooks.py`, `erudition/launch.py`, `erudition/threads.py` (`show`), `erudition/cli.py`, `erudition/sessions.py`, `erudition/transcript.py`, `erudition/guard.py` only if `erudition ui --link` is refused, tests, `scripts/make_snapshot.py`.
