# 06 claude-md-refresh: eval

- **Claude-runs: approve.**
  1. In a fixture vault, run `bootstrap --scope acme`.
  2. Grant `acme` a new zone and approve.
  3. Expect: `acme`'s CLAUDE.md names the new zone, `doctor --scope acme`'s `claude_md` is ✅, and approve printed `CLAUDE.md: re-rendered for acme`.

  Show the test failing on the current approve.
- **Claude-runs: SessionStart.**
  1. Write a new approved lock directly, as a pull would.
  2. Run `erudition hook session-start --scope acme` as a subprocess with the hook JSON on stdin and `CLAUDE_CONFIG_DIR` set to the account's folder.
  3. Expect: CLAUDE.md re-rendered, and the status line present in `additionalContext`.

  A second run writes nothing and shows no line. Editing the template and running again re-renders the file.
- **Claude-runs: skips.** For each of these: no write, no crash, and the outputs the PRD gives.
  - no `claude_md`
  - a missing template
  - a lock with a bad sha
- **Claude-runs: one render.** The existing bootstrap scope tests pass unchanged, and `bootstrap --scope` and the refresh produce byte-identical files.
- **Claude-runs: canary.** Full suite, ruff, mypy, and `tests/test_canary_v6.py`: no new output names a path or zone the account can't read.
- **Claude-runs (08, Mac, personal-account session):** after step 5's approve, `~/.claude-work/.claude/CLAUDE.md` lists the new zone, and `doctor --scope tuncarp --json` has `claude_md` `ok`, with no bootstrap run.
- **Claude-runs (08, wingoat11, work-account T3 thread):** after the pull, the thread's own session start re-rendered the file. Read it with the file tools: it lists the new zone.

**Done when:** the checks pass and the change is merged into `v7/build`.
