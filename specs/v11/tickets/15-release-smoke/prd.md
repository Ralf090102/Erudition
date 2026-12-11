# 15 release-smoke

Ship it (plan D9) and run it on the real setup. Built inline by the coordinator.

## Behaviour

1. PR `refactor/v11-shrink` into `main` with the floor report linked. CI: the tests workflow on Windows, macOS and Linux, both Pythons, and the smoke job.
2. All green: merge as a merge commit. Any red job, Windows included (D7): fix if the cause is in the diff, otherwise stop with the PR open.
3. Release PR `release/0.12.0` that sets `__version__`, with README's Status line and upgrade notes ("0.12 no longer reads the 0.6.x `[scopes]` manifest; migrate with 0.11.0 first"). Merge; confirm the Release run for that merge SHA says "releasing 0.12.0" and is green; confirm `erudition-mcp==0.12.0` installs clean in a temp venv and `erudition --version` prints it.
4. Smoke on the Mac from the work account with a temp vault (the real vault's access files are out of this account's reach): `uv tool run --from erudition-mcp==0.12.0 erudition …` for `hook session-start`, `hook stop`, `hook git-guard`, `lint`, `doctor`, and an MCP `list_tools` (15 tools).
5. The vault's pin is not changed: moving the real vault to 0.12.0 is the user's step, from the personal account, listed in the hand-over.

## Depends on

12, 14; 13 unless it is still open.
