# 02 tab-login: eval

- **Claude-runs:** `POST /api/login` with the link's token gives a key; the same token again: 403; after its limit: 403. No response carries `Set-Cookie`.
- **Claude-runs:** every `/api/` path but login refuses a request with no key, a wrong key, and a 0.13.0 cookie. Remove the key check: the test fails.
- **Claude-runs:** v13/05's refusal table runs against `/api/login` as well.
- **Claude-runs, real browser (`scripts/ui_check.py`):** follow the link: logged in, and the address holds no token. Reload: still in. A second tab in the same browser context on the bare address: the logged-out sentence, and no request to `/api/home` answered 200. Run this check against 0.13.0's code first: it must fail there.
- **Claude-runs:** a logged-out tab stays open while the logged-in one closes: the server stops after 10 s.
- **Claude-runs:** a running server of the released 0.13.0 (its `ui.json` edited to this version string) is stopped and replaced, never asked for a link.
- **Claude-runs:** all 25 existing browser checks pass, closing a tab with a draft waiting included.
- **Claude-runs, T3 Code's own browser:** the sample vault, opened with `preview_open` in one tab; a second tab on the same address is logged out (the failure of `evidence/facts.md` 1, gone).

Done when pasted on the board and the suite, ruff and mypy are clean.
