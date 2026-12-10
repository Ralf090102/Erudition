# 05 release-docs: eval

- **Claude-runs: accuracy.** Every command and message quoted in the new sections appears verbatim in the built code or workflows:
  - Grep each quoted string (`release-check:` lines, the Release reasons, the `upgrade` lines) in `scripts/release_check.py`, `release.yml` and `erudition/upgrade.py`.
  - A quote that isn't found fails this check.
- **Claude-runs: no stale claim.** `grep -n -i -E 'push(ing)? (the |a )?tag|git tag v' README.md CLAUDE.md` finds nothing that tells a reader to push a tag.
- **Claude-runs: no private names.** The diff adds no vault name, personal note name or machine name. Check with a grep of the added lines against the names in `specs/backlog.md`'s privacy note. Also run `tests/test_code_rules.py` and the full suite.
- **User-checks:** read `## Releasing` in `CLAUDE.md` and the three README sections once.

**Done when:** the checks pass and the change is on `v8/build`.
