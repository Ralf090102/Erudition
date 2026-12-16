# 05 ui-server

`erudition ui` starts the local server, opens the browser and stops by itself.

## Behaviour

1. `erudition ui [--no-open]` runs in the foreground. It prints `Erudition is open in your browser. Ctrl-C stops it.` With `--no-open` it prints the login link instead.
2. **Account:** it is on the list of commands `cli.main` refuses for a non-personal account, with the same sentence and exit 1. `ui` then checks again, against the vault it will serve (`access.current_account`), because the CLI's check reads an `erudition.toml` in the current folder and T4 doesn't.
3. **No vault, or a broken config:** one line with the error, exit 1.
4. **Already running for this vault:** it asks the running server for a new login link, opens it and exits 0. The running server is found through `.erudition/ui.json` (`pid, port, control, version`), mode 0600 where the OS has modes. If that server doesn't answer within 2 s, the file is stale and this run takes over. If its version differs from this one's (an upgrade meanwhile), it is told to stop (`POST /control/stop`) and this run takes over. A file lock covers the check and the start, so two starts at once end in one server.
5. **Login:**
   - `GET /login?t=<token>`: the token works once, within 60 s. It sets a session cookie (`HttpOnly`, `SameSite=Strict`, the port in its name) and answers with a small page that moves on to `/` by itself (a meta refresh, not a redirect: a `Strict` cookie can be lost on a redirect from a link clicked in another page). A used, old or wrong token gives a page saying "Run `erudition ui` again", status 403.
   - Every other path without the cookie: 403 and the same page. `/api/*` answers JSON.
   - `POST /control/login-link` and `POST /control/stop` take the `control` secret from `ui.json` in a header, not the cookie.
6. **Every request:** listens on `127.0.0.1` with a port the OS picks. A `Host` other than `127.0.0.1:<port>`: 403. A POST needs `Origin: http://127.0.0.1:<port>` and `Content-Type: application/json`, body at most 64 KB. Responses carry `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` and a CSP of `default-src 'self'; frame-ancestors 'none'`.
7. **API:**
   - `GET /api/home`: 04's document, plus `doctor_running`;
   - `POST /api/refresh`: the same, and reruns doctor when a failed check is shown and its result is over a minute old (D12);
   - `POST /api/ping {page}`: the page is open;
   - `POST /api/bye {page}`: the page closed.
8. **Static files** come from `erudition/ui_static/` through `importlib.resources`, by a fixed list of names; they are read once at start, and no path from the URL ever reaches the file system. They ship in the wheel. This ticket's `index.html` is a placeholder.
9. **Stopping:** 10 s after the last open page says bye with no new page; 10 min without any request from a page (a crashed browser, a frozen tab, sleep); 2 min after the start if no page ever loaded; Ctrl-C. It removes `ui.json` if it is still its own, and exits 0. Before any exit, Ctrl-C included, it stops taking requests and waits for writes in progress (up to 15 s; the vault lock's limit is 10 s). When the clock jumps by more than 2 min between two checks (sleep), the 10 min start again.
10. **Doctor (D12):** the first `/api/home` after a start, when the personal cached result is over 24 h old or missing, runs `[sys.executable, "-m", "erudition", "doctor", "--json", "--vault", <vault>]` in a daemon thread through `subprocess.run` (timeout 120 s), then the same with `--scope <account>` for each approved account whose config folder is on this machine. `--vault` is needed because doctor ignores the env var. Exit 1 with valid JSON means "a check failed" and is a good run. `doctor_running` is true meanwhile. A run that gives no JSON shows as the health panel's message and isn't retried until Refresh. A vault with no manifest never runs doctor.

## Non-goals

HTTPS, several users, a config file for the port, running at login, draft actions (07).

## Data, state, persistence

`ui.json` only. Tokens, the cookie secret and open pages live in memory.

## UI states

The 403 page. The rest is 06.

## Edge cases

- The browser can't be opened (`webbrowser.open` returns False): print the link.
- A reload sends bye and then loads: inside the 10 s.
- Two tabs: closing one doesn't stop the server.
- Windows: Ctrl-C works while a request is being served; a running page makes `erudition upgrade` refuse, naming the pid, as for any other erudition process.
- Doctor still running at the stop: the server exits and leaves it to finish; its cache write is atomic.
- Two vaults: two servers; the cookie name holds the port, so they don't mix.
- Request logging is off: the login token must not be printed.

## Files

**May touch:** `erudition/ui.py` (new), `erudition/ui_static/` (placeholder), `erudition/__main__.py` (only if `-m erudition doctor` needs it), `erudition/cli.py`, `pyproject.toml` (package data), `scripts/release_check.py` (the `wheel` check asserts the static files are in the installed wheel), `tests/test_ui_server.py` (new), `tests/test_cli*.py`, `tests/test_release_check*.py`.

**Must not touch:** `upgrade.py`, `server.py`, `launch.py`.

## Depends on

04.
