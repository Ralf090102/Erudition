# CLAUDE.md

Erudition (`erudition-mcp` on PyPI, MIT) is an MCP server and CLI that gives an agent typed, git-portable, human-readable memory in a plain markdown vault. It also ships Claude Code hooks (`erudition hook …`), `bootstrap` and `doctor`, `lint` and rendered views, and an optional transcript digest. `README.md` is the users' reference, `WHY.md` has the architecture's reasons.

## The rules of each folder

They bind as much as those here:

| Read | before you change or judge |
|---|---|
| `erudition/CLAUDE.md` | anything in the package: hooks, git-guard, access, the vault's files, installs, the page's server |
| `erudition/ui_static/CLAUDE.md` too | how the page looks or behaves |
| `tests/CLAUDE.md` | a test, or a red `Tests`, `New tests`, `Stalls` or `Speed` |
| `scripts/CLAUDE.md` | a page check, a walk, a measurement |
| `.github/CLAUDE.md` | a workflow, a dependency, what CI runs |

Claude Code loads it once you read or write a file of that folder, not after a search over the folder or a `sed` in a chain of commands: then read it yourself before you edit. An agent of another program always does.

A new rule goes to its folder, or in here when two need it, and only when no test can hold it. `tests/test_code_rules.py` limits the length of all six files: shorten another rule for it.

## Where the context lives

- **Versions are planned with `/ticket`:** `specs/board.md` (all tickets and their status), `specs/vN/plan.md`, `specs/vN/tickets/*/{prd,eval}.md`, `specs/backlog.md` (deferred work). Read the newest `plan.md` before changing code: the ticket gate blocks edits unless it says `building`, or the change is polish on a `done` version.
- **Project state and history** are in the user's private vault, through the `eru` MCP server: `01-Projects/Erudition/Erudition.md`. Events go to that day's Daily `## Log`, not into this repo.
- **Names:** the example vault in public texts (README, WHY, docstrings, tests) is `my-notes` or `my-vault`, never "Eru", the private vault this tool is tried on: a stranger can't tell that from Erudition. ("Mnemos" is Erudition's old name.)

## Tests

- Run `uv run pytest -q -n auto`; from a work account `env -u CLAUDE_CONFIG_DIR uv run pytest -q -n auto`, since the fixtures approve a lock as the personal account.
- Tests never touch a real vault: fixtures build temp ones. Fake secrets are made at run time, never stored.
- **A red run blocks the merge, and nothing is rerun to green.** A flaky test is fixed in the same PR, or put in an `xdist_group` with the tests it races. No rerun plugin is added.
- **The one exception is a macOS job whose machine GitHub lost.** It shows all three signs: it ended `cancelled`; the step it was in has no result, or it has no steps; there is no log. Only such jobs may be rerun, once the run is over: with `gh run rerun <run> --failed` when nothing else is wrong in it, else one after the other with `gh run rerun --job <id>`.
- Before a ticket that changes `erudition/` or `tests/`, read the last run of `Daily Mac` (the whole suite on macOS). A red one is cured at its cause in the next PR, unless GitHub lost the Mac.

For tests, walks and page checks alike:

- A server that one of them makes is a `ui_world.LocalServer` (R11 in `tests/test_code_rules.py`).
- They use `ui_world.Tailnet` and `Machines`, never the machine's real Tailscale. One that starts a server in a process of its own makes `tailscale.installed` return None there first, as `conftest.py` does.
- On macOS a run that builds files with old dates lies outside the system's temp folder, as the walks do and pytest's folders don't: each night at 03:35 that is emptied of what nobody read or wrote for three days.

## Releasing

Before a release:

- A finished part of a version is a release of its own, once its own checks are green. CI runs neither the page checks, nor the walks, nor the speed on a Mac, so these come first, with their output in `specs/vN/evidence/`:
  - the ticket's Claude-runs checks;
  - on the Mac the tests of the changed modules, `pytest -m speed -n 0` (CI holds no time on macOS), and three seeds of `stalls` for a new test that waits;
  - all page checks, with a look at the screenshots;
  - `scripts/walks/run.py --saved`, and a new walk of 20 minutes when a view changed;
  - a fresh reviewer who gets the diff and the ticket;
  - what else `plan.md` says.
- One that changes how a version is installed also has the whole suite run on the Mac, and all of `scripts/install_proof.py`.
- No release waits for a whole run on macOS: its PR runs only `upgrade` there, and `Daily Mac` starts by itself on the tag. Look at main's last `Speed` run before the merge.

The release:

- It is a PR from `release/<x>` that sets `__version__` to a greater `<x>`. No other PR changes `__version__` (`release-check`).
- Merging is the release: after Tests passes on `main`, the Release workflow publishes `<x>` to PyPI and creates the tag `v<x>`. Never push a tag by hand; it starts nothing.
- Confirm that the Release run for **your** merge SHA says "releasing <x>" and went green. A red "already exists" means that another PR took the number: open a new one. A failed or missing run: the README's Recovery section (rerun, or dispatch Release on the full merge SHA from `main`).
- Then `erudition pin <x>` from the work account raises the vault's version, and Install on each machine's page puts it in use.

After it:

- The thread that released sets itself one task in T3 Code, 80 minutes later: read the `Daily Mac` run on `v<x>`. Green: say nothing. Still going on: look again after 40 minutes. Over, with Macs lost: start those jobs again, alone and once, and look after 40 minutes. Red: find out whether the fault is Erudition's.
- If it is: set the pin back to the version before by editing `System/pins.toml` in the vault (`erudition pin` only raises it), so that no other machine is offered this one. The fix is the next release. The user hears of both, with `erudition upgrade --back` for a Mac that installed it.
- If it is a test's: cure it in the next PR, and tell the user in one sentence.
