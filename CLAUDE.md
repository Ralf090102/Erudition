# CLAUDE.md

This file orients a fresh Claude Code session working in this repository.

## What this repo is

Erudition (`erudition-mcp` on PyPI, MIT) is an MCP server and CLI that gives an agent typed, git-portable, human-readable memory in a plain markdown vault. Beyond the MCP tools it ships Claude Code hooks (`erudition hook …`), `bootstrap`/`doctor` driven by a vault's machine manifest, `lint` and rendered views driven by a vault's note interface, and (0.5.0) an optional transcript digest. `README.md` is the user-facing reference; `WHY.md` holds the architecture reasoning.

## Where the context lives

- **Versions are planned with `/ticket`:** `specs/board.md` (every version's tickets and status), `specs/vN/plan.md` (goal, scope, decisions, amendments), `specs/vN/tickets/*/{prd,eval}.md`, `specs/backlog.md` (deferred work). Read the newest `plan.md` before changing code; the ticket gate blocks edits unless it says `building` (or the change is polish on a `done` version).
- **Project state and history** live in the user's private vault, reached through the `eru` MCP server: `01-Projects/Erudition/Erudition.md` (one note: Why, State, Objectives, Decisions, Links). Events go to that day's Daily `## Log`, not into this repo.

## Naming

Originally "Mnemos", renamed to "Erudition" on 2026-08-01 after a name check found severe PyPI/GitHub collisions. "Eru" (the private vault this tool dogfoods against) is short for "Erudition" on purpose, but they are different things. Never use "Eru" as the example vault in public docs (README, WHY, docstrings, tests): a stranger can't tell the two apart. Use a generic name (`my-notes`, `my-vault`).

## Conventions

- Tests: `uv run pytest -q -n auto` (parallel, as CI runs them on Windows, macOS and Linux). Tests never touch a real vault: fixtures build temp vaults, and fake secrets are generated at run time, never stored. From a work account, run them as `env -u CLAUDE_CONFIG_DIR uv run pytest -q -n auto`: the fixtures approve a lock as the personal account.
- Flakes: a red run under xdist blocks the merge. A flaky test is fixed, or put in an `xdist_group` with the tests it races, in the same PR; nothing is rerun to green, and no rerun plugin is added.
- Hooks fail open: a hook problem goes to stderr and the session carries on. The exceptions are the account checks: `thread-filter` hides the answer when it fails (Claude Code would show it whole), and `git-guard` refuses a work account's command it can't judge.
- Any new place that shows vault data or another account's work asks `access.AccountView` what the account may see, and joins the sweep in `tests/test_canary_v6.py`.
- Every hook and command must survive running twice and a crash at any step: derive the change from current state, write to a temp file, rename it into place.
- Concurrent writers (parallel sessions, hooks, obsidian-git) each get their own file or key and are merged where they're read; a lock is the last resort.
- Reading the config, the manifest or the note interface goes through `config.from_working_folder` / `from_project_folder` / `from_machine` and `vault.Vault` (R6 in `tests/test_code_rules.py`). A session can write an `erudition.toml` in the working folder, so a hook that runs in any repo or for a work account uses `from_machine`. Each hook step and each request makes its own `Vault`: a pull or another session changes the files in between.
- `hooks.py` only dispatches; a hook's steps are in `hook_start.py`, `hook_inputs.py`, `hook_stop.py`, `hook_digest.py`, `hook_repo.py` and `hook_guard.py`, what they share in `hook_account.py`.
- Before changing a hook, name the one fact the change is safe because of (what else runs at that moment, which git state it assumes) and prove it by running it. Hook bugs surface far from the diff: `index.lock`, `DETACHED_PROCESS`, `SystemExit`.
- Comments in `erudition/` start with `# platform:` (git, Windows, Claude Code, Obsidian or another external behavior that forces the code's shape), `# type: ignore` or `# noqa`; anything else about our own code becomes a name, a type, a test or a docstring. `tests/test_code_rules.py` (R5) enforces it; MCP tool docstrings are the tools' interface and change only on purpose.
- Anything derived (search index, renders, digest state) lives under the vault's `.erudition/` or is rendered and untracked; the vault tracks only authored files.
- The page has three layers: a module builds a JSON-ready dict from the vault (`home.py` for Home and the rail, `threadpage.py` for a thread, `loadtree.py` for how its context came to be, `project.py` for a project, `roadmap.py` for its roadmap, `inputsread.py` for its declared inputs against what was read), `ui.py` serves it (login, lifecycle, actions), `ui_static/` draws it. New content starts in the module; the page holds no vault logic.
- `ui_static/` is one script and one stylesheet per view (`home.css`, `thread.css`, `project.css`, `settings.css`, `views.css`) over the shared `tokens.css` and `style.css`; a view's style goes in its own file, and what two views share goes in `style.css`, `ridge.js` (bar, legend, ridge, thread card) or `compact.js`.
- The page's look: `DESIGN.md` holds the binding tokens and `DIRECTION.md` where a change may wander. Stylesheets use colour roles only, and `erudition/themes.py` derives them for every theme; a new colour is a new role in `themes.py` first. A new kind of divider (anything but the ruler, or Settings' tabs) or a new face or weight is ask-first.
- The fonts are bundled in `ui_static/fonts/` with their OFL texts, and the page fetches nothing from another host; the UI check fails any request that leaves the page's own server.
- Page checks live in `scripts/ui_checks/<view>.py`, built from the helpers in `scripts/ui_check.py`, which the check files import with `*` (so never `ruff --fix` that file). After a change to `ui_static/`, run `env -u CLAUDE_CONFIG_DIR uv run --with playwright --with axe-playwright-python python scripts/ui_check.py --shots <folder>` and look at the screenshots; CI doesn't run it.

## Releasing

- A release is a PR from `release/<x>` that sets `__version__` to `<x>`, which must be greater than the current version. Other PRs never change `__version__`: `release-check` rejects that.
- Merging is the release. After Tests passes on `main`, the Release workflow publishes `<x>` to PyPI and creates the tag `v<x>`.
- Never push a tag by hand. It starts nothing.
- After merging, confirm that the Release run for **your** merge SHA says "releasing <x>" and went green. A red "already exists" means another release PR took the number: open a new one.
- A failed or missing Release run is recovered as the README's Recovery section says (rerun, or dispatch Release on the full merge SHA from `main`).
