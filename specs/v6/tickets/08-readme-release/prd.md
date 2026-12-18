# 08 readme-release

**Goal:** README documents the v6 model and the 0.7.0 release branch is ready for the user to publish.

## Behaviour

- README "Access" section replaces "Scopes": vocabulary (plan.md), the manifest example, onboarding a job (`scope add`), moving a project into a shared zone (`zone add` + `zone grant` + `access approve`), offboarding (`access export`, `purge`, archive, delete the config folder), migrating from 0.6.x, the credential note (Erudition blocks ungranted repos in the hook, but the work config should get its own git identity or token; an SSH host alias is recognised as long as `ssh -G` resolves it), what stays visible by design (repo folder names under `projects_root`; the work model can list them, not open them), "add the remote or a `repos` claim before the first commit in a new work repo", and the **upgrade order** from 0.6.x (09's sequence: install 0.7.0 everywhere, migrate and approve in one commit, pull, `bootstrap --scope` on each machine; the work account refuses between install and approve).
- Every command shown runs in a temp vault in `tests/test_readme_examples.py`, as v5/08.
- `__version__ = "0.7.0"`; release branch; the user publishes and tags.

## Files

**May touch:** `README.md`, `WHY.md` (one paragraph on accounts vs zones), `erudition/__init__.py`, `tests/test_readme_examples.py`.
**Must not touch:** other code.

**Depends on:** 07.

## Clarifications (build, 2026-12-09)

- **Release branch.** `v6/readme-release` is the release branch: it merges into `main` with `__version__ = "0.7.0"`, and the user publishes 0.7.0 to PyPI and tags `v0.7.0` on that merge commit. 09 (eru-cutover) waits for the publish.
- **Commands shown.** The README shows `access approve --yes`, because the test runs with no terminal; the text says approve asks first without it. Output lines that carry a hash, a temp path or this machine's git identity are left out of the README; every line shown must appear in the command's output.
- **Two vaults.** "Migrating from 0.6.x" runs in its own temp vault with a 0.6.x `[scopes]` manifest; every other console block runs in order in one fresh vault with a `Kestrel` note and repo under `projects_root`. The manifest example loads with `load_manifest`, and `scope add Acme` writes the same `config_dir`, grants and zone notes as it shows.
- **Host override.** The README names `account_config_dir` in `[hosts.<name>]`; 0.6.x's `scope_config_dir` is still read.
- **No-remote repos.** A new repo with no remote counts as personal (plan vocabulary), so the README says to add the remote or a `repos` claim before the work account's first commit.
- The strict xfail on the README test is gone; the test is `test_every_access_command_runs_as_shown`.

### From the PR #58 review (2026-12-09)

- **Memory mirror (fixed on 03's code, plan Amendments).** The Stop hook's refusal to copy the memory folder into a work account's config folder read only 0.6.x `[scopes]`, so a migrated vault lost it. It now also protects every non-personal account's folder from the live `[accounts]` and the approved lock. Covered by `test_the_memory_mirror_refuses_a_v6_accounts_config_folder`, which fails on the old code.
- **README.**
  - The example project is `Garden`, not a real one.
  - Offboarding runs `access purge acme --apply --yes` and says to drop the account's `account_config_dir` host entries.
  - `access show` is shown with its `Zones:` header, both zone lines and `Deny: none`.
  - Grants come from "the approved lock".
- **Tests and config.** The README test also runs a console block placed before the first `###`. `erudition.example.toml` points at "Access" and the `[accounts]`/`[zones]` tables.
