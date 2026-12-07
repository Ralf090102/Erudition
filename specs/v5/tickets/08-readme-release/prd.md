# 08 readme-release

**Goal:** scopes become Erudition's headline feature in the README, and 0.6.0 is ready for the user to publish.

## README

- **Top of the README:** a short "What it is" addition: one Erudition vault can serve a personal Claude account and any number of scoped work or client accounts, and a scoped account sees only its slice.
- **A new "Scopes" section** after "Tools":
  - the problem in two sentences: two Claude accounts on one machine, one second brain;
  - the manifest block, with defaults and one scope;
  - what scope mode does per tool: a table mirroring 03's;
  - the hooks in scope mode;
  - the guardrail line: what it protects against (accidental exposure through tools, hooks and injected context) and what it doesn't (shell reads, a determined admin);
  - onboarding: `scope add`, `bootstrap --scope` per machine, `/login`, then add the provider in the client (T3 Code fields as an example);
  - checking: `scope show`, `doctor --scope`;
  - offboarding: `scope export`, archive the folder, delete the config folder.
- The "Tools" table gains `recent_log` and `scope_info`. The "Configuration" section gains `ERUDITION_SCOPE`.
- **"Project folders"** under the note interface: nested projects (02), depth 2.
- The text follows the repo's existing README voice.

## Release prep

- Bump `erudition/__init__.py` to `0.6.0` on a `release/0.6.0` branch, open a PR, and merge on the user's word, as for 0.5.4.
- `uv build` succeeds. The full test suite, smoke and canary pass on CI.
- The tag `v0.6.0` and the PyPI upload are the user's.

## Non-goals

A CHANGELOG file; a docs site; the portfolio write-up (the vault's Portfolio-Site objectives).

## Files

**May touch:** `README.md`, `WHY.md` (one paragraph on why scopes are an allowlist), `erudition/__init__.py`, `erudition.example.toml` (a commented scope example points to the manifest).
**Must not touch:** any other `erudition/` module.

**Depends on:** 07.
