# 07 readme-release: eval

- **Claude-runs:** `tests/test_readme_examples.py` passes. A grep of README and WHY for the real vault's name and for personal note names comes back empty (the coordinator supplies the term list by reading it from the scope's readable notes only).
- **Claude-runs:** `python -c "import erudition; print(erudition.__version__)"` prints `0.8.0`, and the CI tag guard (if present) accepts it.
- **Claude-runs:** the `v7/build` PR is open, and its CI is green on every job, the compat job included. Paste the check summary.
- **User-checks:** merge, tag `v0.8.0`, publish (Trusted Publishing), and pin in the vault manifest.

**Done when:** the PR is open with green CI. Publishing is the user's step.
