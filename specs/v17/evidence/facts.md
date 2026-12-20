# v17 ticket 01: facts

Measured 2026-12-19 on the Mac, work account, Erudition 0.17.1 (installed) and the worktree at `d114362`, T3 Code `t3 v0.1.17-nightly.20261214.6235`. Throwaway scripts lived in the session's scratch folder, outside the repo; nothing under `erudition/`, `tests/` or `scripts/` changed.

The four plan items 01 rules on:

| Item | Verdict | Reason (section) |
|---|---|---|
| T4 (thread state) | **change to:** state from T3 Code's own `status` and `pendingRequestCount`; the 2-minute transcript rule only when T3 Code doesn't answer | a working thread's transcript went 283 s unwritten during one tool call, and an idle one's was rewritten 2 min after its turn ended (1) |
| T5 (the question card) | **change to:** show the question's text when the transcript's open `AskUserQuestion` matches an id T3 Code reports; the "Open in T3 Code" button **holds** (T3 Code's own `link`) | (2) |
| T8 (40-node cap, link build time) | **holds**, with one build rule: sync the search index once per request | 131 notes readable; about 0.1 s for a 40-node graph at 2,000 to 5,000 notes when synced once, 1.6 to 2 s when each backlink lookup re-syncs (3) |
| T1's canvases | **holds**: both canvases sit inside `CANVAS_BAND`, nothing moves; the day canvas must be set as `variants.light.canvas` | (7) |
| `linked_machines` (§8) | **change to:** dropped; another machine's threads are left off Home | no source of their tokens (8) |

Changes to log under the plan's Amendments before 05 or 08 starts: T4's rule (1), T5's text rule (2), `linked_machines` dropped (8), and the build notes for 02 in (4), 03 in (6) and 05 in (1).

## 1. Thread state

**Answer: `_waits_on_answer` is right for all three states, but the 2-minute rule is wrong both ways. T3 Code gives a running flag (`status`, `activeRunId`). Recommended rule for T4: decide each thread from `t3 thread show <id> --json`. Waiting when `pendingRequestCount > 0`. Working when `status` is one of `preparing`, `queued`, `starting`, `running` or `waiting`. Idle for any other status. Use the transcript's age only when T3 Code doesn't answer, and then set `waiting_known: false`.**

Threads (created for this spike, in this project, ids as T3 Code gives them):

| Role | Thread | Session (transcript) | What it was asked |
|---|---|---|---|
| running | `mcp:e0340701-cff5-4791-9d89-4dbe87e69140` | `13360cc4-8f56-42cb-858b-0ac8299f9a60` | one foreground `sleep 300` |
| asking | `mcp:ed4d3762-0abe-466e-86a9-cff7aaa85155` | `b9922fa7-4d67-4207-89fb-3294cda746e1` | one `AskUserQuestion`, then wait |
| idle | `mcp:05a3ec4f-aac5-4658-929d-f758bc6c33cc` | `6656ce0e-3e9e-478c-a842-3900da4433fc` | reply "ok", no tool |

```
t3 thread start --json --provider claudeAgent_claude_work --model claude-sonnet-5-5 --title "v17 spike 01: running" . "…sleep 300…"
{"threadId":"mcp:e0340701-cff5-4791-9d89-4dbe87e69140", …}     (and the two others alike, at 09:28:15Z)
```

A watcher (`watch.py` in scratch) called `threadpage._waits_on_answer(T3, id)` from the worktree's code, `t3 thread show <id> --json --messages 0`, `t3 thread list --json`, and the transcript's mtime, every 20 s for 5½ minutes. Excerpt (UTC, the asking thread's request id cut to `[1 id]`):

```
09:28:59 running waits=False show.status=running   pending=0 activeRun=yes list.status=running   waitingForInput=False transcript_age=40s
09:29:00 asking  waits=True  show.status=running   pending=1 q=[1 id] activeRun=yes list.status=running waitingForInput=True  transcript_age=39s
09:29:00 idle    waits=False show.status=completed pending=0 activeRun=no  list.status=completed waitingForInput=False transcript_age=40s
09:30:26 running waits=False show.status=running   pending=0 activeRun=yes list.status=running   waitingForInput=False transcript_age=127s
09:30:27 idle    waits=False show.status=completed pending=0 activeRun=no  list.status=completed waitingForInput=False transcript_age=7s
09:32:18 running waits=False show.status=running   pending=0 activeRun=yes list.status=running   waitingForInput=False transcript_age=239s
09:33:02 running waits=False show.status=running   pending=0 activeRun=yes list.status=running   waitingForInput=False transcript_age=283s
09:33:02 asking  waits=True  show.status=running   pending=1 q=[1 id] activeRun=yes list.status=running waitingForInput=True
09:33:24 running waits=False show.status=completed pending=0 activeRun=no  list.status=completed waitingForInput=False transcript_age=3s
```

What it shows:

- `_waits_on_answer`: running → `False`, asking → `True`, idle → `False`, every sample; each call took 0.22 to 0.8 s.
- **The 2-minute rule calls a working thread idle.** The running thread's transcript was last written when the `sleep` started and stayed unwritten for 283 s while T3 Code said `running`. Any tool call longer than 2 minutes (tests, builds, a subagent) makes a working thread read as idle.
- **It also calls an idle thread working.** The idle thread finished its turn at 09:28:19. At about 09:30:20 Claude Code appended three untimestamped records (`last-prompt`, `api-request-route`, `cost-state`) to its transcript, so its age dropped to 7 s with no work done.
- A thread waiting on a question also shows `status: running` (its run is open), so `pendingRequestCount` must be checked before `status`, as the contract's order already says.
- T3 Code's own running flag: `thread.status` (`running` while a run is open, `completed` after) and `thread.activeRunId` (set only while a run is open). T3 Code's thread tool lists the full set of statuses: `idle, preparing, queued, starting, running, waiting, completed, interrupted, failed, cancelled, rolled_back`. `waiting` was seen on the coordinator thread of this build while it waited on its delegated tasks (`pendingBackgroundTasks` non-empty). The user would call that working.
- `t3 thread list --json` also gives `status` and `waitingForInput` for every thread of one project in one call. It has no all-projects flag, so the page calls `show` per bound thread, about 0.23 s each. That belongs in the background refresh the `/api/active` contract already names.
- A builder must also know this: `threads._THREAD_ID` (`[A-Za-z0-9][A-Za-z0-9:_.-]{0,127}`) rejects T3 Code's delegated-task thread ids. Those ids hold `%` and are longer than 128 characters, for example `thread:delegated-task:command%3Amcp%3A…`. `_t3()` therefore never asks T3 Code about such a thread, which falls back to the transcript rule. The `mcp:` ids above and plain UUIDs pass:

```
$ uv run python -c "…threads._THREAD_ID.fullmatch(t)…"
True mcp:e0340701-cff5-4791-9d89-4dbe87e69140
True 02297d24-7428-4171-99f1-76a83385943f
False thread:delegated-task:command%3Amcp%3Aab
```

The three spike threads were left `completed` (the asking thread got its answer from this session, which created it).

## 2. The question's text and focusing a thread (T5)

**Answer, question's text: T3 Code: no. Claude Code's transcript: yes. No T3 Code command prints the open question's text. `t3 thread show --json` gives the open question's request id, and that id carries the Claude `tool_use` id. The transcript holds that `tool_use` with the full question and options, unanswered. Recommendation: show the text only when the transcript's last `AskUserQuestion` without a `tool_result` has an id that appears in `pendingQuestionRequestIds`. Otherwise show the fallback sentence. A changed id format then fails safe.**

**Answer, focusing: yes. T3 Code gives every thread a `link` (`https://app.t3.codes/threads/<environment>/<thread>`), and the desktop app registers `t3code://` and routes `t3code://threads/<environment>/<thread>` and that https form to the thread. The button holds, as a link to the `link` value. That it visibly brings the thread forward is for the user to see (a User-check in 14): this session cannot capture the screen, and T3 Code's logs are closed to it.**

Question's text:

```
$ t3 thread show mcp:ed4d3762-0abe-466e-86a9-cff7aaa85155 --messages 5
v17 spike 01: asking
mcp:ed4d3762-0abe-466e-86a9-cff7aaa85155  running  claudeAgent_claude_work/claude-sonnet-5-5
Waiting for 1 answer(s).

[user]
Throwaway test thread for a spike. Use your AskUserQuestion tool to ask me exactly one question: …
```

The `--json` form has the same messages (the user's prompt only) and adds:

```
"pendingRequestCount": 1,
"pendingQuestionRequestIds": ["runtime-request:provider:claudeAgent:provider-turn:…:native-request:toolu_01VpxH2aY1ovik5J4UvRrqdN:a4100fc3-…"]
```

The transcript's last entry (`b9922fa7-….jsonl`, read with a short Python loop over its lines):

```
assistant tool_use {"questions": [{"question": "Which colour for the spike?", "header": "Colour", "multiSelect": false,
  "options": [{"label": "Red", "description": "Red"}, {"label": "Blue", "description": "Blue"}]}]} toolu_01VpxH2aY1ovik5J4UvRrqdN
```

The id in T3 Code's request matches the `tool_use` id. `pendingRequestCount` counts approvals too, but only questions appear in `pendingQuestionRequestIds`. An approval, or a Codex thread, has no matching `AskUserQuestion`, so it gets the fallback sentence. `t3 thread --help` lists `list, start, send, show, configure` and nothing else that reads requests. T3 Code's agent tool `t3_pending_request` is an MCP tool for agents, and the page's server cannot call it.

Focusing:

```
$ t3 thread show <id> --json   →  "link": "https://app.t3.codes/threads/87c23a58-f777-43d3-aca4-ab4094b499a4/mcp%3Ae0340701-cff5-4791-9d89-4dbe87e69140"
$ plutil -extract CFBundleURLTypes json -o - "/Applications/T3 Code (Nightly).app/Contents/Info.plist"
[{"CFBundleTypeRole":"Editor","CFBundleURLName":"T3 Code","CFBundleURLSchemes":["t3code","t3code-dev"]},{"CFBundleTypeRole":"Viewer","CFBundleURLName":"Web site URL","CFBundleURLSchemes":["http","https"]}]
$ strings -n 6 ".../Resources/app.asar" | sed -n '586140,586160p'     (packages/shared/src/promptLinks.ts)
const APP_SCHEME = /^t3code(?:-[a-z]+)?:$/;
const THREAD_PATH = /^\/([^/]+)\/([^/]+)\/?$/;
function promptLinkAppPath(value, hostedAppUrl = DEFAULT_HOSTED_APP_URL) {
  if (APP_SCHEME.test(url.protocol)) { … const thread = url.host === "threads" ? THREAD_PATH.exec(url.pathname) : null; return thread ? `/${thread[1]}/${thread[2]}${url.search}` : null;
  if (url.origin !== parseUrl(hostedAppUrl)?.origin) return null;
  const thread = url.pathname.startsWith("/threads/") ? THREAD_PATH.exec(url.pathname.slice(8)) : …
handleOpenUrl = (url) => startProviderAuthHandoff(url) || resumeProviderAuth(url) || openWebLink(url) || openAppLink(url);
$ open "t3code://threads/87c23a58-f777-43d3-aca4-ab4094b499a4/mcp%3A05a3ec4f-aac5-4658-929d-f758bc6c33cc"; echo $?
0
$ screencapture -x -t png …/after-open-idle.png
could not create image from display
```

Tried and ruled out: `/control/thread-open` is Erudition's own route and answers only whether the page is open for a thread (`ui.py:866`). It does not focus T3 Code. `t3 app [path]` opens a project, not a thread.

For the builder: the server reads `link` from the same `t3 thread show --json` call the background refresh makes, and the page draws "Open in T3 Code" as a plain link to it. From T3 Code's own browser pane or the desktop app the link opens the thread. From another browser it opens T3 Code's web app at that thread.

## 3. Links

**Answer: `lint.VaultScan` holds each note's wikilinks and embeds as `(is_embed, raw target)` in `Note.links`, and markdown image targets in `Note.md_embeds`. It holds no markdown links and no web links. The page already has a better source: the search index's `page_links` table holds every wikilink and in-vault markdown link per note, indexed by the note names each may mean, and `reader._linked_from` already builds backlinks through the account's view. The work account may read 131 notes. A 40-node graph with its second-step dots takes about 0.1 s at 2,000 to 5,000 notes when the index is synced once per request. Called as the reader calls it today, it takes 1.6 to 2 s. T8's cap holds.**

What exists (code read):

- `lint.Note.links`: `(bang == "!", target)` from `_WIKILINK_RE` over prose (fenced code and inline code left out). `Note.md_embeds`: `![…](target)` only. Nothing keeps `[text](target)` or `https://…`.
- `search_index._links(note)`: wikilinks plus `_MD_LINK_RE` markdown links whose target has no scheme (`_EXTERNAL_RE` drops `https:`, `mailto:`, `//`). These are stored in `page_links (page, name, target, wiki)` with an index on `name`. `links_named(conn, name)` answers backlinks. **Web links are in no table**, so T8's web-link nodes need a parse of the project note itself, which is cheap: one note.
- `reader._Files` resolves a link over the readable files only (`find`: "by lint's resolver over the readable files only") and hides what the view may not read. That is the rule T8 asks for, already written.
- `reader._linked_from` calls `_links_named`, which opens `search_index.current_index`, and that runs `sync_index` (a stat walk of the whole vault) **on every call**. One call per node makes a graph cost about 41 walks.

The count, through the work account's own tool (`list_notes("")` from the vault tools, which lists only what the account may read), by zone as `scope_info()` names them:

```
scope_info(): Account: tuncarp · Zones: professional/tuncarp (read, write, log); shared/reference (read); shared/erudition (read, write, log);
              shared/lyra (read, write, log); shared/libra (read, write, log); shared/skills (read, write) · Deny entries: 0
list_notes(""): 131 notes — professional/tuncarp 54, shared/erudition 8, shared/lyra 1, shared/libra 1, shared/skills 60, shared/reference 7
```

The time. Reading the real vault from a script would mean reading the vault folder outside the vault tools, which this account does not do. So the time was measured on synthetic vaults with the same reader code: notes of about 4.8 KB, each with 15 wikilinks, 3 markdown links and 2 web links. 130 of the notes were readable through a stub view. The project note has 60 links. The graph is the project's outgoing links and backlinks, capped at 40 first-step nodes, then the same for each node (the dots).

```
$ uv run python links.py <total> 130 <scratch>
vault 130 notes  … index build cold 0.05s, warm sync 2 ms
  project graph (as reader calls it today): 40 first-step nodes, 89 second-step dots, in 199 ms (again 168 ms)
  one sync a request: 40 first-step, 89 dots, in 16 ms
vault 2000 notes … index build cold 3.90s, warm sync 353 ms
  project graph (as reader calls it today): 40 first-step, 89 dots, in 1626 ms (again 1613 ms)
  one sync a request: 40 first-step, 89 dots, in 101 ms
vault 5000 notes … index build cold 17.24s, warm sync 81 ms
  project graph (as reader calls it today): 40 first-step, 89 dots, in 1947 ms (again 1953 ms)
  one sync a request: 40 first-step, 89 dots, in 103 ms
```

For 08: `project.py` builds links from one `current_index` per request (`page_links` by page for outgoing links, `links_named` for backlinks, `_Files.note_for` and `_Files.readable` for resolution and the view), plus a parse of the project note for its web links. It does not call `reader._linked_from` once per node. The cold index build (seconds at thousands of notes) is shared with search and done once, so the graph should not wait on it: if the index is unavailable, give the list without dots.

## 4. Fonts

**Answer: all three are SIL Open Font License 1.1. Ship each family's `OFL.txt` beside the fonts. Cut to the page's characters as WOFF2: Anton 16.1 KB, Montserrat 31.9 KB (variable, 400 to 700) or 16.1 to 16.4 KB a static weight, DM Mono 14.3 KB (400) and 14.6 KB (500). The page's CSP (`default-src 'self'`) loads them from its own origin and blocks any outside font. Two build traps for 02: the wheel leaves out `ui_static/fonts/` as `pyproject.toml` stands, and DM Mono has no arrows.**

Sources (Google Fonts' own repository, `github.com/google/fonts`, `ofl/`):

```
$ curl -sfL -o … https://raw.githubusercontent.com/google/fonts/main/ofl/{anton/Anton-Regular.ttf, anton/OFL.txt, montserrat/Montserrat%5Bwght%5D.ttf, montserrat/OFL.txt, dmmono/DMMono-Regular.ttf, dmmono/DMMono-Medium.ttf, dmmono/OFL.txt}
ok anton_Anton-Regular.ttf 170812 · ok montserrat_Montserrat[wght].ttf 744936 · ok dmmono_DMMono-Regular.ttf 49744 · ok dmmono_DMMono-Medium.ttf 50360
$ grep license METADATA.pb   →   license: "OFL" (all three)
$ head -3 */OFL.txt
Copyright 2020 The Anton Project Authors (https://github.com/googlefonts/AntonFont.git)
Copyright 2024 The Montserrat.Git Project Authors (https://github.com/JulietaUla/Montserrat.git)
Copyright 2020 The DM Mono Project Authors (https://www.github.com/googlefonts/dm-mono)
  … This Font Software is licensed under the SIL Open Font License, Version 1.1.
$ shasum -a 256 *.ttf
a4ba3a92350ebb031da0cb47630ac49eb265082ca1bc0450442f4a83ab947cab  anton_Anton-Regular.ttf
fd327daf461db87b44a87def475d251bf03b997f7c07d9680592d75dbbfaad0b  dmmono_DMMono-Medium.ttf
55b4c98f123daebb3ed27947ba47b2af00554fc6284d639a540bcef5e6258ad2  dmmono_DMMono-Regular.ttf
0f7b311b2f3279e4eef9b2f968bcdbab6e28f4daeb1f049f4f278a902bcd82f7  montserrat_Montserrat[wght].ttf
```

The files to ship: one `OFL.txt` per family (the three differ only in their copyright line, so all three ship, for example as `ui_static/fonts/<family>-OFL.txt`). The OFL allows bundling and subsetting. A subset is a Modified Version, so it may not use a Reserved Font Name. None of the three `OFL.txt` declares one, so the names may stay.

Weights the frames use (from the frames' own Google Fonts URL): `Anton`, `DM Mono` 400 and 500, `Montserrat` 400, 500, 600, 700.

The cut: Basic Latin, Latin-1, `ı Œ œ ˆ ˚ ˜`, general punctuation U+2010 to 2027 and 2030 to 203A, `⁄ € ™`, arrows U+2190 to 2199 and `↩ ↪`, `− ≈ ≠ ≤ ≥`, `■ □ ●`. Features kept: `kern liga tnum lnum case calt`.

```
$ uv run --no-project --with fonttools --with brotli python -I subset.py <downloads> <out>
anton-400.woff2                     16,080 bytes  glyphs= 266  arrows 4/10  ≈ − ›
montserrat-var-400-700.woff2        31,916 bytes  glyphs= 294  arrows 10/10  ≈ − ›
montserrat-400.woff2                16,144 bytes  glyphs= 294  arrows 10/10  ≈ − ›
montserrat-500.woff2                16,292 bytes  glyphs= 294  arrows 10/10  ≈ − ›
montserrat-600.woff2                16,244 bytes  glyphs= 294  arrows 10/10  ≈ − ›
montserrat-700.woff2                16,384 bytes  glyphs= 294  arrows 10/10  ≈ − ›
dm-mono-400.woff2                   14,340 bytes  glyphs= 228  arrows 0/10  ≈ − ›
dm-mono-500.woff2                   14,568 bytes  glyphs= 228  arrows 0/10  ≈ − ›
anton-400.woff2 arrows: ←↑→↓ · dm-mono-400.woff2 arrows: none · montserrat-400.woff2 arrows: ←↑→↓↔↕↖↗↘↙
```

Total for the frames' set: Anton 16.1 KB + Montserrat variable 31.9 KB + DM Mono 400 and 500 28.9 KB = **76.9 KB**. Four static Montserrat weights would cost 65.1 KB, so the variable file is the smaller choice. **DM Mono has no arrows and Anton has only four**, so an arrow in a mono label falls back to a system font. Either draw arrows in Montserrat, or let 02 accept the fallback.

CSP. `ui._HEADERS` sets `default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'`. No `font-src` is given, so `default-src 'self'` covers fonts. A page served with that exact header (read from `erudition.ui`), with `@font-face` from `/fonts/` and one font from `fonts.gstatic.com`, in Chromium through Playwright:

```
$ uv run --with playwright python csp.py <out>
CSP: default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'
fonts loaded: ['Anton normal loaded', 'Montserrat 400 700 loaded', 'DM Mono normal loaded', 'Outside normal error']
requests: ['/', '/s.css', 'https://fonts.gstatic.com/s/anton/v25/…woff2', '/fonts/anton-400.woff2', '/fonts/montserrat-var-400-700.woff2', '/fonts/dm-mono-400.woff2']
outside requests sent: ['https://fonts.gstatic.com/…'] | failed: ['https://fonts.gstatic.com/…']
console: ["Loading the font 'https://fonts.gstatic.com/…' violates the following Content Security Policy direc…"]
```

The outside font is refused before it leaves the browser (a CSP violation, request failed). The local fonts load with no network request beyond the page's own origin. The CSP needs no change.

The traps for 02, both run on a copy of the repo in scratch (`git archive HEAD`) with one font added:

```
$ uv build --wheel …; unzip -l dist/*.whl | grep -E "ui_static/(fonts|style)"
    26387  erudition/ui_static/style.css                     ← no fonts/: package-data is ["ui_static/*"], which does not recurse
$ (package-data set to ["ui_static/*", "ui_static/fonts/*"]) uv build --wheel …; unzip -l … | grep ui_static/fonts
    16080  erudition/ui_static/fonts/anton-400.woff2
```

Also: `ui.static_files()` reads only the names in `STATIC`, and `STATIC` has no `.woff2` type. 02's "serve by extension" needs `font/woff2`, and it must read subfolders.

## 5. F14: a long thread's story with two events

**Answer: by design, not stale data. The story lists vault events only: notes read, notes written or changed, Log lines, compactions, the start, and setting changes from the page. Work outside the vault (code edits, shell commands, repo reads) is never an event. So an hour of repo work with one note read is "Read" plus "The thread started". The code that decides: `sessions.ClaudeReader._tool` (only `Read`, the file-write tools and the watched MCP tools can become events), `sessions.ClaudeReader._succeeded` (which results become `read`, `changed` or `logged`), and `sessions.story` (keeps only paths inside the vault that the view may read, and Log lines on projects the view may log to). `threadpage.Threads._story` merges these with setting changes and keeps the newest `STORY_LIMIT`.**

The page refuses to start as this account here:

```
$ erudition ui --link
⚠️ erudition ui stopped. The full error is in `erudition access show tuncarp`, from the personal account.
```

So the story was read with the page's own reader (`sessions.PROVIDERS["claude"].open(...).read()`, then `sessions.story(record, vault, None)`) over this machine's real work transcripts longer than an hour. Only counts were printed. With no view, nothing an account view would hide is dropped, so the page shows at most these numbers:

```
$ uv run python -I story.py
session bd34ae91 span=1 day, 22:01:37, tool results=67,  record events={'started': 1, 'read': 54, 'changed': 85, 'logged': 12, 'compacted': 10}, story events={'started': 1, 'read': 8, 'logged': 12, 'compacted': 10, 'changed': 5}
session 6a8754ff span=3:46:37,         tool results=24,  record events={'started': 1, 'read': 57, 'compacted': 2, 'logged': 2, 'changed': 1}, story events={'started': 1, 'read': 4, 'compacted': 2, 'logged': 2}
session a49d6cc2 span=2 days, 10:54:11, tool results=202, record events={'started': 1, 'read': 11, 'changed': 45, 'compacted': 2, 'logged': 1}, story events={'started': 1, 'compacted': 2, 'logged': 1}
session 2f835dfc span=1:08:44,         tool results=168, record events={'started': 1, 'changed': 14, 'read': 6, 'logged': 2}, story events={'started': 1, 'logged': 2, 'read': 2, 'changed': 6}
… (11 sessions over an hour; full output in the run)
```

Session `a49d6cc2` is the pattern of F14: more than two days and 202 tool results give a story of 4 events, because all 56 of its file events (11 reads, 45 writes) were outside the vault. A thread whose only vault event is one note read shows exactly F14's two rows: "Read" and "The thread started".

For 07: the story is right as designed. What reads as stale is the missing frame. The Story heading needs a line saying it lists the thread's work on notes, for example "Notes this thread read and changed". The empty-state text in `story.js` already says this, but a non-empty story doesn't. No data change.

## 6. The slow check

**Answer: the cost is the third hostile text, one word of 10,000 characters, poisoned into every free text of every answer (answers of up to 1.3 MB). Chromium then spends minutes laying out hundreds of unbreakable 10,000-character words under `overflow-wrap:anywhere`, mostly on each `set_viewport_size`. That text takes 175 of the check's 182 s; the markup and `javascript:` texts take 3.4 s each. The cost grows faster than the word's length. A 500-character word, still wider than 1,280 px at the page's text sizes (about 4,500 px at 12 px), keeps the check's purpose at 4.8 s instead of 175 s. Fix for 03: use `"w" * 500`.**

```
$ uv run --with playwright … python slow.py           (wraps go, fits and the poisoning)
whole check 178.2s
10k word   go      42.3s  calls=5      js-address go 0.3s · markup go 0.3s · every fits() under 0.1s · poisoning 0.0s
largest answer per text and route (bytes): 10k word /api/thread 1,296,834 · /api/home 1,245,217 · /api/note 802,216 · markup /api/thread 13,649
```

The Python side waits on the browser (`cProfile`: 225 of 228 s in `select.kqueue.control`). Timing every Playwright call:

```
$ uv run --with playwright … python slow2.py
whole 182.7s
per text: {'markup': 3.4, 'js': 3.4, '10k': 175.0}
10k    #/search/oven   Page.set_viewport_size   34.6s x3
10k    #/              Page.set_viewport_size   34.2s x3
10k    #/note/…Oven.md Page.set_viewport_size   22.7s x3
10k    #/search/oven   Page.wait_for_selector   14.7s x1
10k    #/note/…Oven.md Page.wait_for_selector   11.6s x1
10k    #/thread        Page.set_viewport_size   11.6s x3
10k    #/thread        Locator.click             9.5s x1
10k    #/              Locator.count             8.4s x3
```

Length of the one word against the whole check (the other two texts left out):

```
$ uv run --with playwright … python scale.py 500 2000 5000
one word of    500 characters:    4.8s
one word of   2000 characters:   14.8s
one word of   5000 characters:   84.8s
(10,000 characters: 175 s, above)
```

The page itself takes about 12 s to draw a note whose every text is such a word. That is a fault of the test world, not of real notes. Real notes won't hit it: a 10,000-character unbroken word in a note is rare, and the search index already drops lines over `MAX_LINKED_LINE` (10,000) for the same reason.

## 7. Canvas band

**Answer: both sit inside `themes.CANVAS_BAND` and nothing moves. `#0b0b0c` has OKLCH L 0.150 (dark band 0.13 to 0.27) and C 0.002. `#f4f1ec` has L 0.959 (light band 0.94 to 0.985) and C 0.007. The chroma limit is 0.04. Every derived pair passes (no shortfalls). Two facts for 02: a theme's single top-level `canvas` can't give both grounds, so `ridge` sets the day canvas in `variants.light.canvas`; and the accent is moved for contrast, with the error role landing near it.**

```
$ uv run python band.py
CANVAS_BAND {'light': (0.94, 0.985), 'dark': (0.13, 0.27)} CANVAS_CHROMA 0.04
#0b0b0c: OKLCH L=0.1500 C=0.0021 h=286.1
#f4f1ec: OKLCH L=0.9591 C=0.0074 h=80.7
top-level canvas (banded)    dark  {'canvas': '#0b0b0c', 'surface': '#151516', 'text': '#ebebec', 'border': '#29292a', 'accent': '#ea4235', …} | shortfalls: none
top-level canvas (banded)    light {'canvas': '#f4f1ec', 'surface': '#f9f8f5', 'text': '#1a1815', 'border': '#cdcac5', 'accent': '#d0251c', …} | shortfalls: none
$ uv run python band2.py
one top-level canvas #0b0b0c, light appearance canvas -> #fafafb
dark  {'canvas': '#0b0b0c', 'surface': '#151516', 'text': '#ebebec', 'textMuted': '#aaaaac', 'border': '#29292a', 'input': '#636364', 'accent': '#ea4235',
       'accentForeground': '#111113', 'accentSurface': '#271412', 'focus': '#ea4235', 'error': '#f97770', 'codeBackground': '#1e1e1f', 'changeBackground': '#2b2b2c',
       'searchMatchBackground': '#5b4c0d', 'contextSetup': '#876fe4', 'contextConversation': '#449df0', 'contextNotes': '#efa831'} shortfalls: none
light {'canvas': '#f4f1ec', 'surface': '#f9f8f5', 'text': '#1a1815', 'textMuted': '#5d5a56', 'border': '#cdcac5', 'input': '#888681', 'accent': '#d0251c',
       'accentForeground': '#ffffff', 'accentSurface': '#f4dfd8', 'focus': '#d0251c', 'error': '#b7191c', 'codeBackground': '#e8e5e0', 'changeBackground': '#dbd8d3',
       'searchMatchBackground': '#fae8a2', 'contextSetup': '#6044b5', 'contextConversation': '#1a7acb', 'contextNotes': '#c38300'} shortfalls: none
(the second theme: canvas "#0b0b0c", accent "#d42a20", variants {"light": {"canvas": "#f4f1ec"}})
```

What the band would do if it moved them: nothing, since both are inside. A canvas set by `variants.<appearance>.canvas` is used as it is and never banded. With only a top-level `#0b0b0c`, the day appearance is not `#f4f1ec` but `#fafafb` (`_canvas`: a dark canvas in a light appearance gives the usual light ground), so the variant is required. The accent `#d42a20` is derived as `#ea4235` at night and `#d0251c` by day, to pass 3:1 and 4.5:1. The error role (`#f97770` night, `#b7191c` day) is a red close to the accent, which D2 reserves for three meanings. 02 should move `error` away from the accent's hue, or pair it with an icon or label everywhere.

## 8. Other machines' threads

**Answer: no source of tokens. From this machine, the only reach into a linked machine's threads is T3 Code's agent tool (`t3_thread_list` with `environmentId`), which gives titles and statuses but no tokens or context size. The `t3` command has no environment flag for `thread list` or `thread show`. The vault's synced files carry each machine's doctor results (`health.read_all`), not its threads: thread bindings live in the untracked `.erudition/` and transcripts stay on their machine. Per the pre-agreed fallback, another machine's threads are left off Home and `linked_machines` is dropped. The Machines tab still shows each machine's health and version from the synced doctor results, with `threads: null`, as the rail contract already allows.**

```
$ t3 environment list --json   →  1 linked environment; fields: access, environmentId, expiresAt, label, lastError, lastReachedAt, linkedAt, status, urls; status "reachable"
$ t3 thread list --help | grep -i environ ; t3 thread show --help | grep -i environ      →  (nothing)
t3_environment_links()        →  one link, status "reachable", access "full-access"
t3_thread_list(environmentId=<that link>, allProjects=true, limit=3)
   → per thread: threadId, projectId, title, link, createdBy, creationSource, status, latestRunId, providerInstanceId, model, runtimeMode, interactionMode,
     pullRequestCount, settled, snoozed, pinned, pendingBackgroundTasks, parentThreadId, itemCount, createdAt, updatedAt   (no token, usage or context field)
```

Titles from that machine are not copied here: they belong to another account. That is a second reason to keep such threads off a work account's Home. A title from another machine has no account view to pass through.

## 9. A newer version

**Answer: no. No module learns of a newer release without a network call. The only call is `upgrade.pypi_has(version)` (`https://pypi.org/pypi/erudition-mcp/<version>/json`), which `erudition upgrade` makes to ask whether one named version exists. It never asks for the latest. Known offline: the running version (`erudition.__version__`), the vault's pin (`manifest.erudition_version`, which doctor's `check_version` compares), and each machine's version from its last doctor run (`health.MachineHealth.erudition`). About therefore shows the running version, and may add "the vault expects X" when the pin differs. It shows no "newer release" line. T11 holds.**

```
$ grep -rn "pypi.org" erudition
erudition/upgrade.py:374:        with urllib.request.urlopen(f"https://pypi.org/pypi/{PACKAGE}/{version}/json", timeout=15):
$ grep -n "erudition_version\|def check_version" erudition/health.py erudition/doctor.py
erudition/health.py:151:        return MachineHealth(host, here, state, None, manifest.erudition_version)
erudition/health.py:159:    return MachineHealth(host, here, state, found.erudition, manifest.erudition_version, found.accounts)
erudition/doctor.py:230:def check_version(r: Report, manifest: Manifest) -> None:
erudition/doctor.py:235:        r.fail("version", f"{mine} installed, the vault expects {pin}", upgrade_fix(pin))
```
