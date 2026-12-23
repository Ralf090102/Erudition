# 01 address

The page's server keeps its address, and a tab finds it again by itself (D3, D4).

## Behaviour

1. **One address.** The server listens on a port it keeps in `.erudition/ui-address.json` (`{"port": N}`, this machine's: the folder is untracked). Without one it starts from a number derived from the vault's path in 21600–21699, below every system's range for outgoing connections, and takes the first free one from there on, round the range. It writes the file once it listens. A kept port that another program holds: the next free one, kept from then on, and one line on stderr. When none of the hundred is free: port 0, as today, and nothing is kept.
   - A port counts as held when a connection to it on 127.0.0.1 is accepted (asked with a short limit), or when it can't be bound: macOS lets a server take 127.0.0.1 beside another program's listener on every address, and would then stand in front of it.
   - A server that was told to stop holds its port a moment longer. A start that told one to stop waits up to 20 s for the kept port before it counts as taken, so a new version keeps the address.
   - `# platform:` on macOS and Linux a port that just closed can't be bound for a while without `SO_REUSEADDR`, which there still refuses a second listener; on Windows that option lets a second program take the port, so there `SO_EXCLUSIVEADDRUSE` is set instead.
2. **Logins outlive a restart.** `.erudition/ui-logins.json` holds `[{"hash", "account", "thread", "until", "port"}]`, with `hash` the SHA-256 of the key (256 random bits), never the key. Readable by this OS user only from its first byte, as `ui.json` is, and replaced by rename. Written at a login, a sign-out, a `bound` that ends logins, and when one runs out.
   - A login is good for 7 days from when it was made, in a server that never restarted too. One that ends later than a login made now would is no login, at every look and not only at the start (the clock was set back).
   - **A login is good only at the port it was made at.** A tab can't use its key anywhere else, since its storage belongs to that address. A server at another port knows none of the old port's logins and drops them from the file, so a key that another program got at the old address opens nothing.
   - A login whose account a readable lock no longer holds ends at its next request, in the file too: the same key doesn't work again when the account comes back.
   - At start the server takes the file's entries but for: those run out; those of an account the lock doesn't hold; and those for a thread that another account is bound to now (`threadpage.lookup`'s record), since a session may have started there while no server ran.
   - When the lock can't be read, the entries are kept and each is judged at its next request.
   - A file that can't be read is no logins, one line on stderr, and is written anew at the next login.
   - `/control/thread-open` says yes for a thread with a live login too, so that after a restart a session start doesn't tell the agent that the page's login has ended.
   - What a login may see is asked per request, as today.
3. **Proof before the key.** A tab that lost its server asks `POST /api/hello {"id", "nonce"}` first, without its key: `id` is the first 16 hex digits of the key's hash, `nonce` 32 random hex digits. The answer is `{"version", "proof"}`, `proof` the HMAC-SHA-256, with the key's hash, of the nonce and the server's own origin, port included, or `null` for an id the server doesn't know. The tab checks it against the address it is at and sends its key only when it is right: another program on the port that passes the question on to the real server gets the proof of another address. The route answers the same whoever asks, checks Host and Origin as the others do, and is no "use" of the server.
   - A wrong proof also takes the key out of the tab's storage (the page keeps it in memory while it goes on asking), so a reload doesn't hand it to that program's page.
   - **A closing or reloading tab can't wait for a proof, so it never sends the key.** What it sends (the goodbye, a line still in its undo time, held drafts) carries `HMAC-SHA-256(key's hash, "leaving " + origin)` with the login's id, made at the last right proof. The server takes that value for those requests only, and only for its own origin.
   - A program that hangs up on `hello` can't be told from a stopped server, so the key stays in the tab's storage then: a reload while the server is stopped must not end the login. The port rule above makes such a key worthless once the server runs elsewhere.
   - Not covered, and said in the README: a program of the same OS user, which can read the logins file; the text (not the key) that a tab sends as it closes, in the seconds before it noticed the stop; and a hostile program that held the address while no server ran and whose page was opened there: it can keep a key from the tab's storage, or a script in the browser, until the server is at that address again.
4. **The tab comes back.** When a request finds no server, the bar at the top says "Erudition has stopped. This page is from 10:42 and comes back by itself." The tab asks `hello` every 5 s while visible, every 30 s while hidden, and at once when it becomes visible.
   - Right proof: the bar goes, the view and the rail are read again, and what is typed, open or selected stays.
   - `null`: today's "This tab's login has ended. …".
   - A wrong proof or an answer that isn't Erudition's: "Another program uses Erudition's address." and what to do, once; it goes on asking.
   - The page is served with the version it belongs to. A `hello` with another version: the page reloads itself; with an unsaved edit (`isChanged`), text typed in any other field (the compact box too, the search field not), or a held draft or capture it waits and says "Erudition was updated. This page reloads once your text is saved."
5. **When it stops.** A server started in the background stops 8 hours after its last use: a logged-in request, a page's ping, or a login link asked for. A closed last page no longer ends it in 10 s. One started in a terminal (`erudition ui`) keeps today's rules, so the terminal comes back. While no page asks, it asks T3 Code nothing and reads no transcript.
6. **Upgrade.** `erudition upgrade` tells the vault's running server to stop before it installs (`/control/stop`), waits at most 10 s for it to end, and starts it again after a finished or failed install when one was running, for the account it ran for (`ui.json` gets the field `account`; a server is never started for a wider one than before). On Windows this comes before other running copies are counted, and the child that installs after `upgrade` has ended starts it, told so by an argument.
7. `ui.json`'s `PROTOCOL` goes up by one.

## States

Server gone and never back; back with the login known, unknown, or its account revoked; back as another version with and without unsaved text; laptop asleep for a day; two tabs of two accounts; the port taken.

## Non-goals

Starting the server from a tab; reaching it from another machine; more than one server a vault.

## Files

**May touch:** `erudition/ui.py`, `erudition/upgrade.py`, `erudition/ui_static/server.js`, `app.js`, `state.js`, `compact.js`, `index.html`, `style.css`, `tests/test_ui_server.py`, `test_ui_accounts.py`, `test_ui_interrupt.py`, `test_ui_static.py`, `test_thread_hook.py`, `test_upgrade.py`, `scripts/ui_check.py`, `scripts/ui_checks/shell.py`.
**Must not touch:** `threadpage.py`, `home.py`, `access.py`, the hooks.

## Depends on

Nothing.
