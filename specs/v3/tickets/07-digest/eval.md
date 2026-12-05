# 07 eval

- [ ] End to end: two fixture sessions (one allowlisted, one not) + one vault session + a temp repo with 2 commits → 1 pending line, 2 git lines, report counts right.
- [ ] Rerun → nothing new; resumed session (extra records) with pending line → line replaced; after approve → untouched; after discard → never recreated.
- [ ] `ERU_AUTOMATION=1` → no output, no writes; disabled → one line; held lock → "already running".
- [ ] `--dry-run` writes nothing (state file unchanged); `--json` parses.
- [ ] Backfill skips a transcript modified within `quiet_minutes`; `last_run` advances.
- [ ] Live dry run on this machine against the real vault with a temporary allowlist prints a sensible report (noted under Amendments).

**Done when** the tests pass and the live dry run is noted.
