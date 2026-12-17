# 03 account-page: eval

- **Claude-runs, the canary:** `tests/test_canary_v6.py`'s world plants a marker in every place an account must not see. First the world gains markers where the page reads and it has none today: a personal doctor result (name, detail, fix), another account's health entry, a blocked personal project, personal lint state, a pending access change. Its sweep gains the page: for each account, `/api/home`, `/api/refresh`, the answer to a forbidden draft id, and every error path. No forbidden marker appears; every allowed marker does. Skip the filter of one panel at a time: each turns it red.
- **Claude-runs:** a second non-personal account, added to the test lock only, gets its own page with no code change (D3).
- **Claude-runs:** the hand-written document for a work account on `ui_world` matches; the personal one is unchanged.
- **Claude-runs:** each panel broken in turn (unreadable Daily, broken interface, bad cached result): the account's page shows the fixed sentence and no path; the personal page shows the detail.
- **Claude-runs:** forbidden id and unknown id give the same answer, byte for byte, and the Daily is unchanged.
- **Claude-runs:** approve, edit and discard of an allowed draft over HTTP leave the same bytes as `resolve_pending` over MCP run as that account.
- **Claude-runs:** real processes: a personal start and a work `erudition ui` share one server and get different pages; the other way round too, where the personal page's background doctor gives a result and nothing personal is in the work shell's output. Foreign folder: exit 1, no `ui.json`.
- **Claude-runs:** approve a lock without the account while its page is open: the next request is 403 with the sentence.
- **Claude-runs, real browser:** a personal and a work tab side by side in one browser; screenshots of the work page, light, dark and 450 px, looked at.
- **Claude-runs, this work thread, real vault:** `erudition ui --no-open` from this shell with the branch's code, opened in T3 Code's browser: the projects listed equal `scope_info`'s list, and the header names the account.

Done when pasted on the board (the last one as counts, not content) and the suite, ruff and mypy are clean.
