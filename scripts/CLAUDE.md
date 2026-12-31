# Rules for `scripts/`

A script's docstring says what it does. The stand-ins for servers and Tailscale: the root's `CLAUDE.md`, "Tests".

## Page checks: `ui_check.py`, `ui_checks/<view>.py`

- The checks import the helpers of `ui_check.py` with `*`: never run `ruff --fix` on that file.
- A check that changes an answer on an open page calls `poll(page)` after it, closes its tabs with `ends_with` or `close_tab`, and plays another version with `another_version`, two machines with `Two` in `ui_checks/machines.py`.

## Walks: `walks/`

- They click through a made-up vault's page at random and hold every state to the rules in `oracle.py`. `maps/` says what each view has.
- A fault that a walk finds gets a path in `paths/open/`, whose `name` says rule, view and a cause that `oracle.py` checks (never `*` for a view), and its file name in `known.json`. Whoever cures it moves the path up to `paths/`: `run.py --saved` is red while an open path holds.

## Measuring

- Compare two versions side by side, or by bare starts of Python (`specs/v23/evidence/before.md`): milliseconds say nothing without the machine's state.
- `hook_speed.py` measures the hooks and the page's server, `tabs_replay.py` many tabs, `page_speed.py` the page's targets (`tests/test_page_speed.py` holds them on a built vault).
