# 02 tab-login

A login works in the tab that used the link, and nowhere else.

## Behaviour

1. The login link becomes `http://127.0.0.1:<port>/#login=<token>`. The token still works once, within 60 s. In the fragment it never reaches a request line or a referrer.
2. The page reads the fragment, removes it from the address (`history.replaceState`), and sends `POST /api/login {"token": …}`. A good token answers `{"key": …}`; a used, old or wrong one answers 403.
3. The key is stored in the tab's `sessionStorage` and sent as `X-Erudition-Key` with every `/api/` request. No cookie is set or read any more.
4. Each login has its own key. Keys live in the server's memory and end with it.
5. `/`, `/app.js`, `/style.css` and `/icon.svg` are served without a key: they hold no vault data. Every `/api/` path but `/api/login` needs one.
6. A reload keeps the tab logged in. A new tab on the same address shows the logged-out text: "This tab isn't logged in. Run `erudition ui` again, or go back to the tab that is."
7. A page without a key doesn't count as an open page: it neither keeps the server running nor stops it. So static files no longer call `session.seen()`.
8. The request rules of v13/05 (Host, Origin, content type, size, headers) hold for `/api/login` too.

## Non-goals

Stopping an agent from reading a page its own thread has open: the account page (03) is the answer to that.

## Data, state, persistence

`sessionStorage`, one key. Browsers copy it when a person uses "Duplicate tab"; accepted.

## UI states

- Logging in: the page's loading state.
- Not logged in: the sentence of 6, and nothing else on the page.
- The server stopped: v13's banner, unchanged. A 403 answer carries a `reason`: `login` on a tab that had a key means the server was replaced, and shows the same banner; 03 adds `access`.
- `sessionStorage` blocked: the key stays in memory; a reload then logs out.

## Edge cases

- The link opened twice: the second tab shows 6, the first keeps working.
- A tab that has a key opens a new login link (an agent or the person opened one in the same tab): the new login replaces the old key.
- Closing the tab still saves waiting drafts and says bye: `fetch` with `keepalive` carries the header.
- **An older server still running.** Version strings can't tell them apart on the branch, so `ui.json` gains `protocol: 2`. A state without it is another version: told to stop, and replaced.

## Files

**May touch:** `erudition/ui.py`, `erudition/ui_static/app.js`, `erudition/ui_static/index.html`, `erudition/ui_static/style.css`, `tests/test_ui_server.py`, `tests/test_ui_drafts*.py`, `scripts/ui_check.py`.

## Depends on

–
