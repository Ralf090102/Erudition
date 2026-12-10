# 01 pr-release-check: eval

- **Claude-runs: the rules.** `tests/test_release_check.py` builds a temp git repo with a base and a head commit and a local bare `origin` for tags, and stubs the PyPI lookup (a fake HTTP server or an injected opener, never the real PyPI). One test per rule asserts the exact line and exit code:
  - ordinary PR, version unchanged → ok, and the PyPI stub records zero requests
  - version changed on `feat/x` → rule 2
  - `release/0.9.0` with the version unchanged → rule 3
  - `release/0.9.1` setting 0.9.0 → rule 4
  - `release/0.7.0` going from 0.8.0 to 0.7.0 → rule 5
  - `release/0.9.0` with tag `v0.9.0` in `origin` → rule 6
  - PyPI stub answers 200 → rule 7, "already on PyPI"
  - PyPI stub answers 503, then a timeout → "PyPI unreachable", exit 1
  - `0.9.0rc1` → rule 1
  - `release/0.9.0`, 0.8.0 → 0.9.0, no tag, PyPI 404 → ok, "new release 0.8.0 → 0.9.0"
  Write the tests first and show them failing before the script exists.
- **Claude-runs: the wheel (by hand on the Mac).** After `pip install build`, `python scripts/release_check.py wheel` on the real tree exits 0 and prints the version. Then edit `__version__` in a scratch copy of the tree after the build step, or pass a wrong expected version through the script's test hook: it exits 1 and the message holds both versions.
- **Claude-runs: workflow shape.** `actionlint .github/workflows/tests.yml` passes (binary release or `brew install actionlint`). A grep shows no `run:` line in `release-check` interpolating `github.head_ref` or `github.event`.
- **Claude-runs: on GitHub.** On the `v8/build` PR, the `release-check` job runs and passes with "version unchanged".
- **Claude-runs: after step (c) of `plan.md` Build.** `gh api repos/<repo>/branches/main/protection` lists 12 contexts, including `release-check`, with `strict` false.
- **Claude-runs:** full suite, ruff, mypy.

**Done when:** the checks pass, except the step (c) protection read, which goes to 06's preconditions, and the change is on `v8/build`.
