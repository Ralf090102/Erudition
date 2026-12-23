# 01 address: eval

## Checks

1. **Claude-runs.** Server tests, on real sockets: started, stopped and started again → the same port; the kept port held by another listener → another one, kept, one stderr line; two vaults → two ports; a start of another version while the old server still holds the port → the same port; bound again within a second of closing on this Mac and on Windows and Linux in CI (macOS runs there on the release PR only); on Windows a second listener on the port is refused.
2. **Claude-runs.** Logins: a key works after a restart; not after 7 days (clock passed in), a sign-out, its account's removal from the lock, or another account's bind to its thread while no server ran; the file holds no key (searched for each key given) and its mode is 0600; a broken file starts a server with no logins. A lock that can't be read for a moment ends no login. A fresh server says `thread-open` for a thread with a live login. Broken variants that fail it: the bind check dropped, `until` ignored.
3. **Claude-runs.** `hello`: right proof for a known id, `null` for an unknown one, 403 for a wrong origin; it doesn't move the deadline; a server without the logins file can't give a right proof.
4. **Claude-runs.** Page checks in a real browser: the server is killed under an open tab and started again → the bar shows and goes within 6 s with no reload, typed text and scroll kept, and the thread the test starts in between is on Home; a stand-in listener on the port, one that answers by itself and one that passes `hello` on to the real server at another port with Host and Origin set, gets no request with the key's header, and after a reload the tab's storage holds no key; another version → one reload; with typed text → none until it is saved.
   - Also: a stand-in takes the port and the tab is closed or reloaded **before** its bar shows → no request holds the key, and the value it got opens nothing but a goodbye, a capture and a draft, at that address only; a stand-in that hangs up on `hello` and serves a page that reads the storage → the key it finds is refused by the server at its new port, and by one that later comes back to the old port. A version change with text in the compact box, and in the moment a draft says "Saving…" → no reload until it is gone.
   - A listener on every address (`0.0.0.0`, `::`) at the kept port → the server takes the next one.
   - The logins file is private when it is created (the mode is looked at then, not after), and `PROTOCOL` is higher than the last release's: both fail on the broken variant.
5. **Claude-runs.** Background: with short limits, alive after its last page closed, gone after the idle limit; `erudition ui` in a terminal ends as before. With no page for a minute it starts no process and opens no transcript (counted).
6. **Claude-runs.** `upgrade` with a server running: it is told to stop before uv is called, and runs again after success and after failure, for the same account; on Windows' path (the child) as well.
7. **Claude-runs, live.** On this Mac, from the branch, on a built vault: a tab left open while the server is stopped for ten minutes, then a new thread's session start brings it back at the same address.

## Done when

1 to 7 pass, 1 to 4 shown failing first.
