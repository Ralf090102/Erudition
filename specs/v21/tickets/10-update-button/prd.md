# 10 update-button

The page says that a version is ready and installs it when a person clicks.

## Behaviour

1. **What is compared.** The vault's pin and this machine's installed version, at every look. PyPI's newest version once a day by the page's server, only while a page is open; kept in `.erudition/latest.json` with when it was asked. Setting "Look for new versions": daily (default) or off; settings are per account and the look is one server's, so off for any account is off. A failed look is said only in Health ("Last looked 2 days ago") and tried again after an hour.
2. **States**, one line in Health's row for this machine, the first two also as an item in "Waiting on you":

   | State | Words | Buttons |
   |---|---|---|
   | pin above installed | "Erudition 0.23.0 is ready to install." | Install |
   | last install failed | "0.23.0 wasn't installed: <which check>. 0.22.0 is still in use." | Try again |
   | newer on PyPI than the pin | "0.24.0 is out, not pinned yet." | none |
   | held back | "0.23.0 is held back on this machine." | Install |
   | level | "0.22.0, up to date." | Go back to 0.21.0, when it is kept |
   | installing | "Installing 0.23.0. This page comes back by itself." | none |
   | a source install | "Runs from source; update it there." | none |
3. **Install** asks once in place ("Install 0.23.0? Running sessions keep 0.22.0 until they end."), then `POST /api/upgrade {"to"}`: the server starts `erudition upgrade` detached, with `_personal_env()` as doctor's run has it (the command refuses a work account, and a server that a work session started carries that account), and answers. It takes only the pin or, for "Go back", the version before; anything else is a 400. A second click while one runs changes nothing.
4. The server is stopped by the upgrade and comes back at its address (01); the tab reloads into the new version and shows the outcome from `state.json` once, as a toast for success and as the line above for a failure.
5. **A work login** may click Install and Try again: what can be installed is fixed by the pin and by who published it (08). "Go back" is the personal login's alone: it puts both accounts on an older version. The line a work login sees holds no path or name of the personal account.
6. **The session start** (personal and work) says, when the pin is above the installed version and not held: "Erudition 0.23.0 is ready and 0.22.0 is installed: click Install on Erudition's page." The personal account's adds "or run erudition upgrade", which a work account's shell is refused.
7. Nothing installs without a click or a command.

## Non-goals

Alerts for other projects; release notes on the page; installing on another machine from here (that machine's own page does it).

## Files

**May touch:** `erudition/ui.py`, `erudition/updates.py` (new), `erudition/home.py`, `erudition/health.py`, `erudition/hook_start.py`, `erudition/hook_account.py`, `erudition/threadpage.py` (the setting), `erudition/ui_static/health.js`, `waiting.js`, `settings.js`, `views.css`, `tests/test_updates.py` (new), `test_ui_routes.py`, `test_home.py`, `test_health.py`, `test_hooks*.py`, `test_portable_hooks.py`, `test_doctor_brief.py`, `scripts/ui_checks/views.py`, `home.py`, `settings.py`.
**Must not touch:** `upgrade.py`, `versions.py`, `pins.py` (their functions are called), `sessions.py`, `memories.py`.

## Depends on

09, 26, and 15's merge (both change `ui.py`).
