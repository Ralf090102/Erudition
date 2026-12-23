# Sentences the tickets hand to this release

Each builder returns what README, DESIGN and CLAUDE.md need; the release ticket edits them in.

## 01 address

**README**

- The page keeps one address per vault (`.erudition/ui-address.json`), and a tab stays logged in for 7 days, also when the server restarts. A login counts only at the address it was made at: when another program holds the port, the server takes the next free one and tabs log in again. Only hashes of the keys are on disk.
- When the server stops, the tab says so and comes back by itself. It sends its key only to a server that has just proved it knows the login, and a tab that closes or reloads never sends it, so another program at that address doesn't get it.
- Not protected against: a program that runs as your own user, which can read the logins file; the text (not the key) that a tab sends as it closes, in the seconds before it noticed that the server stopped; and a hostile program that held the address while no server ran and whose page was opened there. That one can keep a key from the tab's storage, or a script in the browser (a cached file or a service worker), until the server is at that address again.
- What such a program can catch from a tab that closes is a value for the goodbye. With it, it can add a line to the inbox, and approve or discard a draft whose text it knows, for up to 7 days and at that address only.
- A server started for a thread stops 8 hours after its last use. One started with `erudition ui` ends as before.
- `erudition upgrade` stops the page's server before it installs and starts it again afterwards, for the same account.
- After an update the page reloads by itself, once no text you typed is unsaved.

**DESIGN**

- The bar at the top is `error` when Erudition has stopped or another program has its address, and `panel` with `panel-text` when it was updated and waits for your text.

**CLAUDE.md**

- `/api/hello` is the only route a tab asks without its key; a new request that carries the key goes through `ask()` in `server.js`, which proves the server first. A tab that closes or reloads sends its farewell (`X-Erudition-Leaving`) instead, which the server takes for `_LEAVING` in `ui.py` only.
- `.erudition/ui-logins.json` holds key hashes only, each good at its own `port`, and is written with `_write_private`. Nothing in the browser's storage but the entry `key` may hold the key; `dropKey()` removes it.
- Text a person types is an open edit (`edits` in `state.js`), so the page doesn't reload over it; a new field also goes into `TEXT_OF` in `tests/test_ui_static.py`.
- A test that starts a real server takes its port from `OWN_PORTS` or `keeps_a_port_of_its_own` (`tests/test_ui_server.py`): several suites run on one machine.

## 05 small-fixes

**README**

- Signing out first sends the drafts still held. If one gets no answer within 5 seconds or is refused, the page stays and says so; signing out again leaves anyway. The message goes if the late answer did save the draft. The same when the server doesn't take the sign-out itself: the login then ends by itself within 7 days.
- `[checks] shared_identity = ["acme"]` declares that an account shares the personal git email; `doctor` then reports it as ok.
- The share prescan names every file and folder it couldn't read (over 1 MB, not text, unreadable), the projects folder included, and asks before going on.
- A setting's change record is kept for 90 days after a newer one replaced it. Undo never claims a setting made by hand.
- `redact` also masks keys that begin with `sk_` or `rk_`, after every other rule.
- A work account's MCP server ignores an `erudition.toml` in the working folder; the personal account's still reads it.
- A repo's origin is read without its own `include`, `includeIf` and `insteadOf`; your global rewrites still apply.

**CLAUDE.md**

- Whoever judges a repo by its origin asks `denyrules.origin_of`, never git directly.
- A work account's MCP server takes its config from `from_machine`; only the personal account's reads the working folder.

## 28 guard-reader (only when it ships in this release; its builder returns the final words)

**README**

- `git-guard` refuses a work account `erudition ui` with `CLAUDE_CONFIG_DIR` unset or changed, and a command that opens the vault's `ui.json` or `ui-logins.json`, or its `.erudition` folder as a whole. Its other files, named one by one, stay readable. This stops accidents; a script that hides it gets through.
- A command split over lines is judged as the one it is, and a quoted value hides no git command. A command too big to judge in time is refused for a work account.
