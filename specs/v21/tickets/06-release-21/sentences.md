# Sentences the tickets hand to this release

Each builder returns what README, DESIGN and CLAUDE.md need; the release ticket edits them in.

## 01 address

**README**

- The page keeps one address per vault (`.erudition/ui-address.json`), and a tab stays logged in for 7 days, also when the server restarts. A login counts only at the address it was made at: when another program holds the port, the server takes the next free one and tabs log in again. Only hashes of the keys are on disk.
- When the server stops, the tab says so and comes back by itself. It sends its key only to a server that has just proved it knows the login, and a tab that closes or reloads never sends it, so another program at that address doesn't get it.
- Not protected against: a program that runs as your own user, which can read the logins file; the text (not the key) that a tab sends as it closes, in the seconds before it noticed that the server stopped; and a hostile program that held the address while no server ran and whose page was opened there. That one can keep a key from the tab's storage, or a script in the browser (a cached file or a service worker), until the server is at that address again.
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
