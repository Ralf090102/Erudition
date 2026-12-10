# 05 doctor-brief: eval

- **Claude-runs: the line.** Cache files are written with 02's real writer, and each test asserts the exact line:
  - all ok → no line
  - 2 fails (one with two subjects) + 2 warns → 3 IDs, fails first, the repeated ID once, `+1 more`
  - missing file
  - an 8-day-old all-ok file → the stale line
  - bad JSON → unreadable
  - schema 2 → unreadable
  - an unknown ID → unreadable
  - an unknown status → unreadable
- **Claude-runs: isolation.** A scoped brief with a `personal.json` full of fails and no scope file shows the missing-file line. A sentinel string placed in a `detail` never appears in the brief.
- **Claude-runs: limits.** A worst-case brief (every section at its cap, plus a 200-byte doctor line) fits `BRIEF_LIMIT` and keeps both the doctor line and Gotchas. Show this failing once against the old caps.
- **Claude-runs: fails open.** With the reader made to raise, the hook still returns a valid payload and writes one stderr line.
- **Claude-runs: the real hook.** Run `erudition hook session-start --scope <account>` as a subprocess on a fixture vault, with the hook's JSON on stdin and `CLAUDE_CONFIG_DIR` set to the fixture account's folder. `additionalContext` contains the doctor line.
- **Claude-runs:** full suite, ruff, mypy.
- **Claude-runs (08, Mac):** the same subprocess call against the real work config, after a personal-account `doctor --scope tuncarp` with one skill link removed. Expect `doctor (today): ❌ skills`. Restore the link and rerun doctor; the line is gone.

**Done when:** the checks pass and the change is merged into `v7/build`.
