# 05 release-docs

**Goal:** an agent in a fresh clone knows how to release, upgrade and recover without reading anything outside the repo.

## Behaviour

- **Repo `CLAUDE.md`** gains `## Releasing`, at most 8 lines:
  - A release is a PR from `release/<x>` that sets `__version__` to `<x>`, which must be greater than the current version.
  - Other PRs never change `__version__`, because `release-check` rejects that.
  - Merging is the release. After Tests passes on `main`, the Release workflow publishes `<x>` to PyPI and creates the tag `v<x>`.
  - Never push a tag by hand. It starts nothing.
  - After merging, confirm that the Release run for **your** merge SHA says "releasing <x>" and went green. A red "already exists" means another release PR took the number, so open a new one.
- **README:**
  - **Releasing** (new, for maintainers): the flow above, plus the Release run's three outcomes (released, nothing to do, red with a reason).
  - **Upgrading** (rewritten):
    - `erudition upgrade` and `--check`.
    - The first move from 0.8.x to 0.9.0 is the manual line `uv tool install --force erudition-mcp==0.9.0`, because 0.8.x has no `upgrade`.
    - Windows, per 03's verdict.
    - Keep the existing manual repair for a half-finished Windows install.
  - **Upgrading**, Windows: under the "Check and print" verdict, `upgrade` run inside a Claude session always refuses, because that session's MCP server holds the files. Run it from a plain terminal with every session closed.
  - **Recovery** (new):
    - A failed or partial Release run: rerun it, or dispatch Release with the release merge's full SHA from `main`. Files already uploaded are skipped, and it finishes only what's missing.
    - No Release run, or a skipped one, after a release merge: Tests on that merge failed or was cancelled. This includes the non-required `compat` job. Rerun Tests on the merge, or dispatch Release on it.
    - "v<x> is unpublished": dispatch on the release merge.
    - A bad release: yank it on PyPI, then open a new release PR with the next patch. A version number is never reused.
    - Rolling back a machine: `erudition upgrade --to <previous>`.
  - The status paragraph is unchanged apart from anything that says a tag push publishes.
- No vault, note or machine names (repo rule; the README uses `my-vault`).

## Non-goals

- A project skill or slash command (Q3): the procedure is short enough for `CLAUDE.md`.
- `release.yml`'s own comments (02 owns them).

## Files

**May touch:** `CLAUDE.md`, `README.md`.
**Must not touch:** code, workflows, tests.

**Depends on:** 01, 02, 04 (the docs describe what they built, including 03's verdict through 04).
