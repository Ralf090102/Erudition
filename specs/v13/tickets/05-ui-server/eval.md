# 05 ui-server: eval

Checks start the real command as a subprocess on `ui_world` under T5's environment; short limits are passed in by the tests, not by waiting 10 minutes.

- **Claude-runs:** `--no-open`, follow the link, get `/api/home`: 200 and schema 1. The same link again: 403. `/api/home` without the cookie: 403 JSON.
- **Claude-runs:** each of these is refused: wrong `Host`, wrong `Origin`, missing `Origin` on a POST, a form content type, a body over 64 KB, `GET /..%2f..%2fpyproject.toml`, a login token after its limit, a control request with the cookie but no secret. Remove the `Host` check: its test fails.
- **Claude-runs:** the server's socket is bound to 127.0.0.1 only (`lsof` on the Mac, the socket's own address in the test).
- **Claude-runs:** a second `erudition ui` exits 0 with a working new link and one server is left; two started at the same moment leave one; after `kill -9` the next start takes over.
- **Claude-runs:** bye from the only page stops it; bye from one of two doesn't; a reload doesn't; no page at all does; Ctrl-C exits 0. `ui.json` is gone each time.
- **Claude-runs:** with `CLAUDE_CONFIG_DIR` set to a work account's folder: the refusal sentence, exit 1, no `ui.json`.
- **Claude-runs:** an `erudition.toml` in the current folder naming another vault changes neither the vault served nor the account check.
- **Claude-runs:** a stub doctor counts its runs: one for a 25-hour-old result, none for a fresh one, one more per approved account present here, one on Refresh with a failed check showing, none on Refresh with none. One run uses the real doctor: fix the failing check, Refresh, and it leaves Needs you.
- **Claude-runs:** a server whose `ui.json` names another version is replaced.
- **Claude-runs:** `python scripts/release_check.py wheel` passes; without the package-data line it fails naming the missing file.
- **Claude-runs:** CI green on Windows, macOS and Linux.

Done when pasted on the board and the suite, ruff and mypy are clean.
