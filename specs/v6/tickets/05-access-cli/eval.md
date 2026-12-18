# 05 access-cli: eval

- **Claude-runs:** `pytest tests/test_access_cli.py tests/test_prescan.py` as subprocesses, green (paste):
  - `migrate` on a sanitised v5 fixture shaped like Eru's (placeholder hosts and paths, committed) → `decide` answers match v5 on the v5 truth table; comments and `[hosts.*]` survive byte-for-byte; rerun refuses; a per-scope `shared` override → refusal naming it.
  - `approve`, `purge --apply` and a scan with hits, with stdin not a TTY and no `--yes` → exit 2, nothing changed; the approve diff prints one `+`/`-`/`~` line per change; `approve` calls `denyrules.regenerate` once per local non-personal config (spy).
  - `zone add shared/kestrel` on a clean Kestrel-shaped fixture (its own notes title "Kestrel", no other markers) → exit 0.
  - `transcript_grep.py --account tundra` on a migrated fixture: a transcript holding a granted shared note's title → 0 hits; holding `02-Areas` note titles → hits; holding a repo folder name → 0 hits.
  - `scope add Acme` output validates against `json_schema()` and prints the approve hint.
  - `access show tundra --path Memory/user_profile.md` prints read ✗ with its rule; refusal counts appear after three logged refusals.
  - `approve` from a work `CLAUDE_CONFIG_DIR` refuses; from personal it writes a lock whose hash matches `canonical()`.
  - `zone add shared/kestrel --notes 01-Projects/Kestrel --repos Kestrel` on a fixture holding an email and a personal note's title → exit 1, both hits listed, `machines.toml` unchanged; with `--yes` → written. A clean fixture → exit 0, no prompt.
  - `export professional/tundra` includes a `touched_by: [tundra]` note from `shared/kestrel`.
  - `purge tundra` lists exactly the fixture's tagged lines and stamped notes and changes nothing; `--apply` removes them and leaves every note file present.
- **Claude-runs (bite):** make `purge` without `--apply` write → the unchanged-tree assertion fails; skip commit messages in the repo scan → the commit-message hit test fails (paste). Revert.
- **Claude-runs (uncommitted):** on a temp copy of the real vault, `access migrate --dry-run`, then `access show tundra` (paste output here; the copy is deleted, nothing of it enters the repo).

- **Claude-runs:** ruff, mypy, full `pytest` green.

**Done when:** all pass.
