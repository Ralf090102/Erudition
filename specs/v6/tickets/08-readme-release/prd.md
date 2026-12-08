# 08 readme-release

**Goal:** README documents the v6 model and the 0.7.0 release branch is ready for the user to publish.

## Behaviour

- README "Access" section replaces "Scopes": vocabulary (plan.md), the manifest example, onboarding a job (`scope add`), moving a project into a shared zone (`zone add` + `zone grant` + `access approve`), offboarding (`access export`, `purge`, archive, delete the config folder), migrating from 0.6.x, and the credential note: Erudition blocks ungranted repos in the hook, but the user should give the work config its own git identity or token.
- Every command shown runs in a temp vault in `tests/test_readme_examples.py`, as v5/08.
- `__version__ = "0.7.0"`; release branch; the user publishes and tags.

## Files

**May touch:** `README.md`, `WHY.md` (one paragraph on accounts vs zones), `erudition/__init__.py`, `tests/test_readme_examples.py`.
**Must not touch:** other code.

**Depends on:** 07.
