# 03 smoke-run: eval

- **Claude-runs (steps 1–2):** the commands and their JSON pasted into the board: step 1's `llm`, `fallback`, `refused`, `errors`, the one synthetic `would_write` line and the `modelUsage` key; step 2's `fallback` and both doctor `summarizer` lines.
- **Claude-runs, on the personal account (step 3, Mac):** `doctor --json`'s `summarizer` record; the manifest's `summarizer` setting recorded; the `digest.log` count line of the first hook run after the upgrade. Counts only on the board.
- **User-checks (step 3):** the owner's read of two or three new drafts.
- **User-checks (step 4, wingoat11):** the install and bootstrap (plain terminal, sessions closed). **Claude-runs there afterwards** (a personal-account session on that machine): both doctors' JSON and the `digest.log` count line.

Done when steps 1–2 pass; steps 3–4 can close the version as leftovers on the owner's call, as in v9.
