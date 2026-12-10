# 05 release-docs: eval

- **Claude-runs: accuracy.** Every message quoted in the new sections is checked against the built code or workflows (`scripts/release_check.py`, `release.yml`, `erudition/upgrade.py`). In the code's string, each `<x>`-style placeholder and each `{…}` f-string field becomes `.*`, and that pattern must match the quote. A quote that matches nothing fails the check. Commands with a concrete version, such as the first-move `uv tool install --force erudition-mcp==0.9.0`, are checked against the README's own template only.
- **Claude-runs: no stale claim.** `grep -n -i -E 'push(ing)? (the |a )?tag|git tag v' README.md CLAUDE.md`. Every hit must sit on a line that also says "never" or "starts nothing". Any other hit fails.
- **Claude-runs: no private names.** List every capitalised word and every path in the added lines (`git diff -U0 main -- README.md CLAUDE.md`). Each must be on an allowlist kept in this eval: Erudition, GitHub, PyPI, Claude, Code, Windows, macOS, Linux, Tests, Release, README, `my-vault`, and section words. Anything else is reviewed and either added with a reason or removed. Also run `tests/test_code_rules.py` and the full suite.
- **User-checks:** read `## Releasing` in `CLAUDE.md` and the three README sections once.

**Done when:** the checks pass and the change is on `v8/build`.
