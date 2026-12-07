# 03 mcp-scope-mode: eval

- **Claude-runs:** tool tests through a `scoped_server` fixture (a fixture vault with a `tuncarp` scope, a personal area note, `Memory/user_profile.md` and a Daily holding one Tuncarp line and one `[[Fitness]]` line), green (paste). There is one test per row of the PRD table, plus:
  - `read_note("02-Areas/Fitness/Fitness.md")` → refusal, with no file text in the result;
  - `search_notes("Fitness")` → `No matches in scope 'tuncarp'.` even though the word is in the vault;
  - `list_notes("")` lists only notes and shared paths;
  - `write_note("Templates/x.md")` is refused, and `read_note("Templates/Project.md")` is allowed;
  - `append_log_line("Fitness", …)` is refused, and `append_log_line("Amblee", …)` writes the line;
  - `list_pending` hides a `[[Fitness]]` pending line;
  - `resolve_pending(approve=["all"])` leaves it in place;
  - `recent_log()` returns the Tuncarp line and not the Fitness line;
  - `scope_info()` lists Tuncarp, Amblee and Amblee-Rewrite.
- **Claude-runs:** `scripts/make_snapshot.py`, run in a `main` (0.5.4) worktree, generates the committed snapshot. `tests/test_personal_snapshot.py` is green on the v5 branch. A deliberately changed refusal-free personal output (e.g. `list_notes` sort order) makes it fail once (paste).
- **Claude-runs:** more cases:
  - `list_notes("01-Projects")` returns only Tuncarp paths;
  - `list_notes("02-Areas")` and `list_notes("02-Nope")` return the identical refusal;
  - `resolve_pending(approve=["<personal id>"])` and `approve=["zzzz"]` return the identical refusal;
  - `recent_log(days=1)` counts calendar days;
  - a junction or symlink from `01-Projects/Tuncarp/link` → `02-Areas` makes `read_note("01-Projects/Tuncarp/link/Fitness/Fitness.md")` refuse;
  - a manifest broken mid-session makes every tool refuse in scope mode, while in personal mode `read_note` still works with a warning.
- **Claude-runs:** unknown `ERUDITION_SCOPE=nope`, then start `erudition` over stdio. It exits non-zero and stderr names `tuncarp` as the known scope (paste).
- **Claude-runs (bite):** remove the `readable` filter from `search_notes`' result loop. The Fitness search test fails (paste). Revert.
- **Claude-runs:** `pytest -m smoke` green with `list_tools` = 15; full `pytest`, `ruff` and `mypy` green.

**Done when:** all of the above pass.
