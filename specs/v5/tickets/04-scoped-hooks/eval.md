# 04 scoped-hooks: eval

- **Claude-runs:** hook tests on the 03 fixture vault plus a fake repo `Tuncarp-Playground` (with `specs/board.md` holding a ready row) mapped to `Amblee` in `[automation.projects]`, green (paste). They check:
  - session-start `--scope tuncarp` with cwd in the repo injects the header, Amblee's Now items, its last 3 Decisions, the ready ticket and Tuncarp/Amblee Log lines, and contains none of: `threads`, `Fitness`, `user_profile` text, the CURRENT.md header;
  - an unmapped repo gets the index-note brief;
  - an oversize brief is ≤ 1.2 KB and keeps the header;
  - session-start writes no `CURRENT.md`, `Dashboard.md` or `Installed.md` (the files' mtimes are unchanged);
  - stop `--scope` with no memory mirror: the mirror target folder stays empty;
  - stop `--scope` lints only scope notes: a lint error planted in `02-Areas` doesn't appear;
  - stop `--scope` commits and pushes to a bare remote;
  - session-end `--scope` launches the digest with `--scope tuncarp` and without `CLAUDE_CONFIG_DIR` in its environment (capture the launch argv and env);
  - ticket-gate `--scope` allows an edit in a repo with a `planning` plan;
  - an unknown scope → exit 0, stderr message, empty stdout.
- **Claude-runs:** digest `--scope tuncarp` on a fixture transcripts folder holding one Amblee session and one session in a personal repo. Exactly one draft is written, tagged `[[Amblee]]` (paste the line). A fake summarizer makes it deterministic.
- **Claude-runs:** every hook in personal mode (no flag, no env) matches the 0.5.4 snapshot (`scripts/make_snapshot.py` extended to hooks, regenerated in the `main` worktree; `test_personal_snapshot.py` green).
- **Claude-runs:** state isolation.
  - Watermark: a scoped digest backfill leaves `last_run` unchanged and writes `last_run_tuncarp`.
  - Lint baseline: after a scoped Stop, plant a new error in `02-Areas`; the next personal Stop reports it.
  - `digest_git`: not called in scope mode (spy).
- **Claude-runs:** status text. A conflicted `02-Areas/Fitness/Fitness.md` and a Daily line with a deny term are set up; the scoped session-start and stop output is exactly the fixed strings, with no file name or term (paste).
- **Claude-runs (bite):** re-enable the memory mirror in scope mode. The mirror test fails (paste). Revert.
- **Claude-runs:** full `pytest`, `ruff` and `mypy` green.

**Done when:** all of the above pass.
