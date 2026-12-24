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
- Whatever starts a program gets its full path from `programs.find` (None when it isn't there) or `programs.require` (fails as the system does; Windows' own with `programs.of_windows()`), names its stdin, and gives Python `-P` with `-m`: else a repo's own `git.exe` or `erudition/` runs (R7 and R8 in `tests/test_code_rules.py`). The command line begins with `programs.leave_out_the_current_folder()`; a program that is the person's own and outlives Erudition (the browser) gets `programs.environment_given()`. `upgrade.py`'s child can't import it and is given `uv`'s path.
- `versions.py` and `launcher/` own the version folders. `current` and `state.json` are written only by `versions.put` and read only by `launcher.windows.read`. A folder named as a version is whole and compared with its wheel. An upgrade reads what it says and writes under the lock.
- The launchers use only the standard library or plain `sh`, and read nothing from the current folder or the environment. Both ask a version about a work account's guard with the lines in `launcher/windows.py` (`ASK`): only its `YES` becomes 0, every other end is 2.
- `current` is `x.y.z` and one line break. Shell, Python and `pins` are held to one table of forms.
- What a hook starts in the background goes through `launch.digest_command` or `launch.launch_server`, which name the version's folder: an upgrade sees by that path that the version is in use. Tests see only their own processes (`only_own_processes`).
- A new check in `doctor` that only the new version's `bootstrap` can mend is a warning at first: an upgrade stops when the new version's doctor fails something the old one's didn't.
- `updates.py` says what can be installed here and starts the upgrade. A process is known by its number and when it began, never by the number alone.
- The version a vault wants is read through `Vault.pin` (R9 in `tests/test_code_rules.py`) and compared with `pins.older`. `erudition pin`, `erudition upgrade` and the page's daily look ask PyPI, never a hook.
- A warning after a write uses `commit_write(…, quoting=False)` for anyone but the personal account.
- `shellread.scripts` is the one reader of shell commands: a guard rule takes its commands from `guard.walk` or `shellread.commands` and never parses one itself. The checks on the raw text stay, so a new reading only adds refusals. A question to git or to a disk inside a judgement goes through the guard's own clock, which ends the git it waited for.
- Whoever judges a repo by its origin asks `denyrules.origin_of`, never git directly.
- A change of access is a plan and an apply (`erudition/access_plan.py`): the plan writes nothing, `apply` writes the plan's text or raises `Changed`. The access commands write the manifest only through `access_plan.write_manifest`. A plan names personal notes, so it never goes into a log, an error's text or anything another account can read.
- `tests/test_access_runs.py` holds the access commands to their recorded runs. Record again (`RECORD_ACCESS_RUNS=1`) only when their words are meant to change.
- `denyrules.live_hints` raises `HintsUnread` when the live manifest can't be read: never take that for "no hints". A deny rule on a folder that a link may lead to is made for both places, and `_Worktrees.keeps_open` says which links close nothing.
- Anything derived (search index, renders, digest state) lives under the vault's `.erudition/` or is rendered and untracked; the vault tracks only authored files.
- The page has three layers: a module builds a JSON-ready dict from the vault (`home.py` for Home and the rail, `threadpage.py` for a thread, `loadtree.py` for how its context came to be, `project.py` for a project, `roadmap.py` for its roadmap, `inputsread.py` for its declared inputs against what was read, `memoryuse.py` for the memories to tidy), `ui.py` serves it (login, lifecycle, actions), `ui_static/` draws it. New content starts in the module; the page holds no vault logic.
- `vaultscan.py` keeps the vault for the page's process: a reader takes the `scan` it is given and never changes a note in it. Hooks and commands read for themselves.
- `changes.py` keeps the page's documents by viewer and topic. A builder names on `changes.Sources` what it reads before it reads it: a file or folder by its path, everything else (an account's rights too) by `value`, and every moment its document gets old by the clock. A part that is kept goes through `made`; a part whose error is caught is reported with `part_failed`, so the document isn't kept. `tests/test_changes.py` fails on a file that isn't named. A document holds times, never ages.
- `sessions.story` tells every event; what costs more per event (`with_unnamed`) is added only for those a page shows, with a `sessions.Files` that knows where each path leads; `threadpage._Asked` keeps what was found of outside files between two looks.
- `subagents.py` reads a session's subagents, only when asked. Of the documents only a project's Inputs name their folders on `changes.Sources`, one listing for each session they count; the thread's never does. A call `is_open` until the subagent's end is known: its result, or, for one in the background or one that a message resumed, the report whose `task-id` is its `agentId`. While a call is open, `threadpage._at_work` puts how far the subagents got into the thread's document, which the clock makes old every ten seconds (every five minutes once all stood still for `subagents.STILL_FOR`), and `thread.js` asks for the tree again when that changed.
- A lint rule sees the vault through `lint.Reach`, so a work account's run finds nothing it may not know of. The command and the Stop hook get their findings from one function.
- `filesight.py` says which files outside the vault a viewer may know of, judging a path as written and with its links followed. Any new place that names such a file asks it. What a tool or a command named becomes a path only through `shellfiles.place` / `reach`: anything else has no place, isn't looked up on the disk and isn't told to an account.
- `/api/hello` is the only route a tab asks without its key; a request that carries the key goes through `ask()` in `server.js`, which proves the server first. A tab that closes sends its farewell (`X-Erudition-Leaving`) instead, which the server takes for `_LEAVING` in `ui.py` only. Nothing in the browser's storage but the entry `key` may hold the key; `.erudition/ui-logins.json` holds hashes, each good at its own `port`.
- `live.js` is the one place where the page asks whether anything changed; no view gets a refresh timer. A view that stays current names its documents in `follows(route)` (`name`, `held`, `load`, `lost`), loads them through `loading(name, read(…))` and passes on the `limit` it is given. `read` is for a document that is only looked at; `call` is for what a person did, and holds back the reload for another version until it is answered.
- Text a person types is an open edit (`edits` in `state.js`), so the page doesn't reload over it; a new field also goes into `TEXT_OF` in `tests/test_ui_static.py`. What was typed is compared with `unsaved` / `editsWithout` before it is dropped.
- A control's `data-k` names what it acts on, so that a redraw finds the same one again; focus that lost its control goes only to a place in `LEADS`. A focused control keeps the handler it was drawn with, which therefore looks up what it needs when it is pressed. A panel keeps the subject it was opened for.
- `ui_static/` is one script and one stylesheet per view (`home.css`, `thread.css`, `project.css`, `settings.css`, `views.css`) over the shared `tokens.css` and `style.css`; a view's style goes in its own file, and what two views share goes in `style.css`, `ridge.js` (bar, legend, ridge, thread card) or `compact.js`.
- The page's look: `DESIGN.md` holds the binding tokens and `DIRECTION.md` where a change may wander. Stylesheets use colour roles only, and `erudition/themes.py` derives them for every theme; a new colour is a new role in `themes.py` first. A new kind of divider (anything but the ruler, or Settings' tabs) or a new face or weight is ask-first.
- The fonts are bundled in `ui_static/fonts/` with their OFL texts, and the page fetches nothing from another host; the UI check fails any request that leaves the page's own server.
- Page checks live in `scripts/ui_checks/<view>.py`, built from the helpers in `scripts/ui_check.py`, which the check files import with `*` (so never `ruff --fix` that file). After a change to `ui_static/`, run `env -u CLAUDE_CONFIG_DIR uv run --with playwright --with axe-playwright-python python scripts/ui_check.py --shots <folder>` and look at the screenshots; CI doesn't run it. A check that changes an answer on an open page calls `poll(page)` after it, closes its tabs with `ends_with` / `close_tab`, and plays another version with `another_version`.
- `scripts/page_speed.py` measures the page's speed targets on the real vault; `tests/test_page_speed.py` holds them on a built one. A test that starts a real server takes its port from `OWN_PORTS` or `keeps_a_port_of_its_own` (`tests/test_ui_server.py`): several suites run on one machine.

## Dependencies and workflows

- `scripts/dependency_check.py` holds the rules for Dependabot's PRs, and `.github/workflows/dependencies.yml` runs it daily from `main`. What it can't read or look up counts as a no. A new or renamed required check also changes its `REQUIRED_CHECKS`.
- A workflow job whose token can write holds `main`'s copy only (`ref: main`), and no `${{ }}` stands inside a `run:` except a matrix value or `env.SHARDS`. `tests/test_release_workflow.py` lists each job's rights; a new job is added there.
- Actions are pinned to a full commit with the version in a comment. A dev package whose releases name no publisher on PyPI goes into the `no-publisher` group in `.github/dependabot.yml`.
- `pytest -m wheels tests/test_versions.py` upgrades between releases built from the repo. It needs the network, and the CI job `upgrade` runs it.

## Releasing

- A release is a PR from `release/<x>` that sets `__version__` to `<x>`, which must be greater than the current version. Other PRs never change `__version__`: `release-check` rejects that.
- Merging is the release. After Tests passes on `main`, the Release workflow publishes `<x>` to PyPI and creates the tag `v<x>`.
- Never push a tag by hand. It starts nothing.
- After merging, confirm that the Release run for **your** merge SHA says "releasing <x>" and went green. A red "already exists" means another release PR took the number: open a new one.
- After a green Release run, `erudition pin <x>` from the work account raises the vault's version, and Install on each machine's page puts it in use.
- A failed or missing Release run is recovered as the README's Recovery section says (rerun, or dispatch Release on the full merge SHA from `main`).
