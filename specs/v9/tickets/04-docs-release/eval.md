# 04 docs-release: eval

- **Claude-runs:** `tests/test_readme_examples.py` passes; every behaviour the README states for `auto:git` and `--stats` matches a 02/03 test (listed in the PR body).
- **Claude-runs:** grep of README and WHY for the maintainer's vault name and machine names: 0 hits.
- **Claude-runs:** the release PR's `release-check` says ok (0.9.x → 0.10.0); the Release run for the merge SHA logs `release-check: publish: releasing 0.10.0` and goes green; `pip download erudition-mcp==0.10.0 --no-deps` succeeds.

Done when 0.10.0 is on PyPI and tagged by CI.
