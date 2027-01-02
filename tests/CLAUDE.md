# Rules for `tests/`

How they are run, what may be rerun, and the stand-ins for servers and Tailscale: the root's `CLAUDE.md`, "Tests".

## Any test

- It stands in the file of what it tests, never in one named after a version or a sweep (`test_code_rules.py`).
- One that reads a text of the repo (`specs/**/*.md`, an `.md` at the root, a `CLAUDE.md`) carries the marker `texts`: when only texts changed, only those run (`pytest -m texts`).
- A run is in UTC or UTC+8, whichever is at least four hours before midnight. A test about a day plays it: `in_zone` sets a zone in which the day isn't UTC's.
- Tell whether a started program is gone by a connection that ends with it (`lifelines.py`), never by its number, which Windows gives away again at once. Tests see only their own processes (`only_own_processes`).
- One that starts a real server takes its port from `OWN_PORTS` or `keeps_a_port_of_its_own` (`test_ui_server.py`), since several suites run on one machine, and sets `T3CODE_CLI_PATH`.
- None starts the program behind a session's start: the fixture `behind_the_start` keeps what would have begun, and `play()` plays it. A test that runs a start as a process waits until the program is done.
- A passed test's folders are emptied after 60 seconds, so `tmp_path_retention_policy` isn't set. Use `short_path` for paths that Windows has to open.
- `pytest -m wheels tests/test_versions.py` upgrades between releases built from the repo, and from PyPI's newest. It needs the network.

## Tests held to a time

- It carries the marker `speed`, holds its time with the fixture `within`, and claims the answer to all of the long text, since a reader that gives up early is quick too.
- What gives up, or is ended, after its time is no speed test: it stands in `TIMEOUTS` in `test_code_rules.py`.
- Run `pytest -m speed -n 0` after a change to the guard, a reader or the page's documents.
- `Speed` runs them one at a time. A miss counts after two more; on `main` it only reports, on a release PR it blocks.

## Operations that write

- `moments.py` interrupts each at every moment, in CI's jobs `moments`; at home one at a time: `pytest tests/test_moments.py --moments all -k "<name>"`. A new one joins its area in `operations/` (rules: `__init__.py`).
- A fault goes into `KNOWN` only with its ticket and the lines that differ.

## Tests under load

- `New tests`, which `main` requires, plays a PR's new and changed tests once, then in five copies at once. Cure what "Failed under load" in the same PR. At home: `env -u CLAUDE_CONFIG_DIR uv run python scripts/new_tests.py --copies 2 --workers 2`.
- `Stalls` runs the tests each day that `main` changed, with seeded pauses where one part waits for another. Play a red one again (`pytest -p stalls --stalls=<seed> <test>`). Judge first whether it is true of Erudition as released, then cure its cause, never by a longer limit alone.
- Run a new or changed test that waits with three seeds before its PR. `own_clock(reason)` marks one held to a time that Erudition promises.
