# 02 steps-document

The page's server gives the steps of the last install to whoever may see them.

## Behaviour

1. **A document `install`** at `/api/install`, a GET like Home's, with a tag, for a personal and a work login, on this machine's page and on one seen from another machine (`AT_BOTH`). The route isn't below `/api/upgrade`, since everything there is refused at the door.
2. **What it holds:**
   - `state`: `installing`, `failed`, `not back`, `done`, or `none`
   - `to`, `from`, `back`
   - `at`: when the run began. The document holds times, never ages
   - `steps`: null, or a list in the plan's order of `{key, done, seconds}`
   - `again`: as in the record
   - `why`: for `failed` and `not back`, the reason in the words that Home's line has
   - `left`: for `done`, what is left to do, one entry for each account
   - `details`: for `failed` and `not back`, the text that "Copy details" copies
3. **`state` comes from Home's line** (`updates.row`), made from the same `Here`, so the two never say different things of one moment:

   | Home's line | `state` |
   |---|---|
   | `installing` | `installing` |
   | `failed` | `failed` |
   | `not back` | `not back` |
   | any other, when `state.json`'s `to` is the version in use and the record belongs to it | `done` |
   | any other | `none` |

   A run that was killed after the switch is `done`: the version is in use, and the next run does the rest.
4. **Whether the record belongs to this run.** All of these hold, else it counts as none:
   - its `states` name the `at` that `state.json` has
   - its `to` is the document's
   - while the click's run goes on, `state.json` isn't what it was before the click (`Run.before`): else the record is that of an earlier try
5. **Without a record** a click's run that goes on has the plan of its kind with nothing done, since the server is of the version that runs it. That ends with the switch: the new version's server answers then, and a run of 0.26.x writes no steps, so `steps` is null (amended 2026-12-31, by the release's reviewer). In every other case it is null too. The step that failed is the first one that isn't done.
6. **What it doesn't know, it leaves out:** a step whose key it doesn't have, a key of the record it doesn't have. Every value is checked for its form before it is given on, as `State.of` does it.
7. **`tidied` counts as done** once the run is over and the version is in use, whatever the record says.
8. **`left`** comes from `upgrade.left_to_do`, asked by the version that is in use now. That function gives pairs of the account and its line, and the command's own output stays the same letter for letter. The owner gets each account's line. A work account gets its own alone.
9. **`details`** is plain text: the versions, the system, when it began, each step with its seconds, the step that failed, and the reason as Home's line has it for a work account, whoever looks (amended 2026-12-31: the owner's line can quote what the command said, with a folder or an account in it). Where that was left out, a line names the file that has it. It has no line of the log: people paste such a text in public places, and the log names folders and accounts. A work account's has no path and no other account's name.
10. **A failure is told for as long as Home's line tells it:** until the next run begins or the vault pins another version, and after going back for as long as today (`GOING_BACK_SAID_FOR`).

11. **What is left to do can be named.** The page's old server can run doctor again in the seconds of an install, and so write over the result of the new version's check (seen on Windows with 0.26.2, 2026-12-31). `left` then says only "ask doctor", and a session is told "version" as a failed check. The cure:
    - the page's server begins no run of doctor while an install goes on
    - a run of doctor that began before the install, or in a session of an older version, doesn't replace a result that a newer version wrote since that run began
    - the line about doctor that a session gets leaves out "version" when the result is of another version than the one in use, as Home does (`_with_the_version_in_use`)

## Non-goals

A push from the server; the steps of runs before the last; a way to stop a run.

## Edge cases

A record from a version that knows more steps; one from a run of 0.26.x before it (there is none, and an older one lies there); a record that is cut off, is no JSON, or has a value of another form; a click's run that waits behind a terminal's run for another version; a second try of the version that just failed, before it has written anything; a run from a terminal, which has no `upgrade-run.json`; a server that began anew in the middle of the run; an account that loses its access during the run.

## Files

**May touch:** `erudition/updates.py`, `erudition/upgrade.py` (`left_to_do`), `erudition/installsteps.py`, `erudition/ui.py`, `erudition/doctor.py` (keeping a result, and the line for a session), `erudition/hook_start.py` (that line alone), `erudition/changes.py` (only if a topic has to be named there), `tests/test_updates.py`, `tests/test_installsteps.py`, `tests/test_changes.py`, `tests/test_canary_v6.py`, `tests/test_ui_server.py`, `tests/test_ui_static.py`, `tests/test_doctor.py`, the test file of the start's lines, `tests/update_world.py`, `tests/fixtures/page/`, `CLAUDE.md`, `specs/`.
**Must not touch:** `erudition/home.py`, `erudition/door.py`, `erudition/ui_static/`, `erudition/hooks.py`, every other `erudition/hook_*.py`.

## Depends on

01.
