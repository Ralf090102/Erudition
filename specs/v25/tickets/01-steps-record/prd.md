# 01 steps-record

A run of `erudition upgrade` writes down which steps it has done, so that a page can show them. Nothing about the install itself changes.

## Behaviour

1. **The file** is `steps.json` in the folder of the versions, beside `state.json`. It holds one run and is replaced as a whole at each step: written to a temporary file, then renamed into place. A run writes it for the first time just before its own first write of `state.json` (`begun`, or the failure when the publisher couldn't be checked). A run that never comes that far (nothing to do, `--check`, a refusal, another run was faster) leaves the record alone: it stays the one of the run that `state.json` tells of.
2. **What it holds:**
   - `states`: each `at` that this run gives to `state.json`. It is added here **before** `state.json` is written, so from the run's first write on the two match at any moment
   - `from`, `to`, and `back` (true for `--back`)
   - `at`: when the command began, with its offset from UTC. The seconds of the first step count from there, so all of them together are the time from `at` to `ended`
   - `plan`: the steps of this run in their order, by key
   - `done`: for each finished step its key and the seconds it took, by a clock that no change of the time of day moves
   - `again`: true once a version is made a second time without uv's cache
3. **The steps of an install,** by key, and what ends each:

   | Key | Ends with the installer's step |
   |---|---|
   | `published` | `swept` |
   | `fetched` | `fetched` |
   | `installed` | `compared` |
   | `checked` | `checked` |
   | `in use` | `launcher` |
   | `page` | `page started` |
   | `tidied` | a new step `ended`, the last thing `end()` does |

   `in use` ends with `launcher` and not with `switched`: when the launcher can't be put there, the run takes the switch back.
4. **The steps of going back:** `checked`, `in use`, `page`, `tidied`.
5. **A version that is there already** (`is_here`) needs no install: its plan has no `installed`. `take` gives the step `checked` for it too, which it doesn't today. If the folder turns out to be damaged and is made anew, `installed` joins the plan before `checked`.
6. **A second try without uv's cache** (`past the cache`): `installed` counts as not done again, and `again` is true. The seconds of both tries are added up.
7. **What belongs to another run is left out.** `tidy()` finishes a run that was cut short: the steps it gives for that, and the `at` it writes into `state.json`, aren't this run's. A run that ends there has no record of its own, and the page then shows no steps.
8. **When the check of the publisher fails,** nothing is done yet. When uv is missing, `published` is done.
9. **It never harms the install** (D11). One try for each write, without waiting for a file that is held and without forcing it onto the disk. A write that fails is left out in silence: the next one has everything that this one had. No line in the log, no entry in `problems`, no other exit code.
10. **What a killed run leaves of it** (`.steps.json-<hex>.new`) is deleted by the next run's `sweep`, as for `state.json`.
11. **The form lasts.** A later version may add keys and steps. A reader leaves out what it doesn't know (02).

## Non-goals

The way without versions' folders (`_upgrade` from its `_uv(host)` on); a history; anything that `state.json` decides.

## Edge cases

The disk is full or the folder can't be written; `steps.json` is a folder, a link or read-only; another program holds it on Windows for the whole run; two runs at once, of which one waits for the lock, and of which one asks PyPI while the other installs the same version; a run killed after each step; the clock set back an hour in the middle; a run that refuses before `begun`; a run that finds a finished one and only tidies up.

## Files

**May touch:** `erudition/versions.py`, `erudition/upgrade.py`, `erudition/installsteps.py` (new), `tests/test_installsteps.py` (new), `tests/test_versions.py`, `tests/test_upgrade.py`, `README.md`, `CLAUDE.md`, `specs/`.
**Must not touch:** `erudition/launcher/`, `erudition/hooks.py`, `erudition/hook_*.py`, `erudition/ui_static/`, the form of `state.json`, `current`.

## Depends on

Nothing. It is built on 0.26.3.
