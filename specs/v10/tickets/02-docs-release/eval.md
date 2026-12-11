# 02 docs-release: eval

- **Claude-runs:** `tests/test_readme_examples.py` passes; every behaviour the README states for the summarizer default, the opt-out and the doctor check matches a 01 test (listed in the PR body).
- **Claude-runs:** `grep -nowiE 'eru|wingoat11|tuncarp|v13|hillclimb' README.md WHY.md` → no output (baseline on `main` 2026-12-11: no output; `-w` keeps "Erudition" from matching `eru`). The builder adds any machine or account name the coordinator supplies from the scope's readable notes.
- **Claude-runs:** the release PR's `release-check` passes (0.10.1 → 0.11.0); the Release run for the merge SHA logs `release-check: publish: releasing 0.11.0` and goes green; `git ls-remote --tags origin 'v0.11.0*'` names the merge SHA; `pip download erudition-mcp==0.11.0 --no-deps` succeeds.

Done when 0.11.0 is on PyPI and tagged by CI.
