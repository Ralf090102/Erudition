# 06 release: eval

1. **Claude-runs.** The design.md linter: 0 errors. `grep -n "grid" DESIGN.md DIRECTION.md README.md` shows no claim that the page draws a grid.
2. **Claude-runs.** `release-check` on the release branch: 0.18.3 > 0.18.1.
3. **Claude-runs.** The bug sweep's result recorded in Eru by the skill; every confirmed finding fixed with a failing-then-passing test.
4. **Claude-runs.** After the user merges: the Release run for the merge SHA says "releasing 0.18.3" and is green; PyPI shows 0.18.3.

Done when 1 to 4 hold.
