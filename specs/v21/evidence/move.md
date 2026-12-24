# v21/26: the move from a uv tool install, and the way back

Run on 2026-12-24 on an Apple silicon Mac (10 cores, 16 GB, macOS 27.3) with uv 0.13.13, other work running beside it (load 9 to 16). Windows' own part has not run yet: what is known of it here comes from [install-windows.md](install-windows.md) and from tests that stand in for its rules; the list at the end says what it has to show. Linux runs in 09's CI job.

## Measured

| What | Result |
|---|---|
| Starts of `erudition --version` by two loops while a uv tool install of this repo's wheel moves to a newer version | 585, none failed, each loop from the old version to the new one |
| `--version` through the launcher, and by the version's own program | 62.4 ms and 51.6 ms (10.8 ms more; the limit for a hook is 40) |
| A version's folder | 43 MB. The old tool's folder stays beside it until the person deletes it |
| Points at which the move is killed, for the installed version and for a newer one | 14 each; after each `erudition` answers, and the next run ends the move |
| The same beside a session that holds uv's program (Windows stood in for) | 7 points, each followed by a run beside a session that reads the program, one that only runs, and none |
| Points at which `--back` is killed | 9, each followed by another `--back` and by an upgrade |

**Check 5, a copy of the real folder.** The real uv tool folder (0.20.0 from PyPI) was copied with `cp -R` into a test's temp folder and its programs were pointed at the copy. An MCP server of that 0.20.0 was started from it and stayed open. `erudition upgrade` ran through `uvx` from this repo's wheel (as 0.90.5) and moved it to 0.90.4; then an upgrade to 0.90.5, `--back`, `--back` again, `--back`. After the move and after each of the first two steps back, `--version`, a hook, the git guard and an MCP handshake answered through the `erudition` on the PATH. The server answered to the end. The copy's files were the same afterwards but for what Python compiles. Then the command from the last line (`rm -r <folder>`) was run on the copy, and everything still answered. The real folder's names, times, sizes and modes were the same before and after. 62 s.

## What makes each change safe

| What is deleted, renamed or overwritten | The fact it rests on | Shown by (`tests/test_versions.py`) |
|---|---|---|
| uv's link on the PATH gives way to the launcher (macOS, Linux) | A rename replaces the link and never what it leads to; `current` names a whole, checked version by then. The launcher is tried in its place, and the link is put back when it doesn't answer with that version | `…takes_the_place_of_uvs_link…`, `…move_that_fails…` |
| uv's `erudition.exe` is renamed to `.erudition.exe-<8 hex>.old` (Windows) | It is the one file of its kind and still there under the other name; it gets its own back when the launcher can't follow, also from the next run | `…made_room_for_nothing…`, `…session_that_is_killed…[runs-program away-…]` |
| That `.old` program is deleted | There is an `erudition` in its place | the same |
| `cli.py` in uv's folder gives way to the bridge | By rename, so uv's cache, which shares the file, keeps its own. What uv installed stands unchanged at the top of the new file, and goes back when the bridge doesn't answer | `…new_starts_get_the_version_through_the_bridge[hardlink, copy, symlink]`, `…bridge_that_fails…` |
| `_bridge.py` is deleted | `cli.py` is uv's own again, and nothing else imports it | `…bridge_that_fails…` |
| `current` is deleted | Only by a run whose launcher couldn't be put in its place, and only when uv's install was in use before: `erudition` still is uv's program | `…move_that_fails…`, `…killed_move_whose_launcher_cannot_be_written_later_either…` |
| An old version is deleted | Neither in use, nor one of the two before it, nor pinned (floor included), nor named in `state.json`, and nothing runs from it. When the pin, `state.json` or `current` can't be read, none is | `…anything_names_is_kept…`, `…nobody_can_tell_what_is_pinned…` |

Nothing in uv's folder is deleted, and uv's cache is never written to.

## What a person reads

The move, going back and forward are in the order they are said.

```
↷ upgrade: installing 0.23.0 in a folder of its own, beside uv's 0.22.0
✅ upgrade: 0.23.0 installed; a session that is open keeps uv's 0.22.0 until it ends
↷ upgrade: uv still holds its old install; once every session from before the move has ended, delete it: rm -r <folder>
      (Windows: Remove-Item -Recurse -Force -LiteralPath '<folder>')
↷ upgrade: a session from before the move keeps uv's <program> open. It runs 0.23.0 for every new start; the first upgrade after that session has ended puts the launcher in its place

↷ upgrade: going back from 0.23.0 to 0.22.0
✅ upgrade: 0.22.0 in use again; a session that is open keeps 0.23.0 until it ends
↷ upgrade: 0.23.0 is held back on this machine until the vault pins a newer one, or erudition upgrade runs without --back
```

After uv put its program back, or nothing is there:

```
↷ upgrade: <program> was another program; it runs 0.23.0 again
↷ upgrade: <program> was gone; it runs 0.23.0 again
❌ upgrade: couldn't write the launcher <program> (<why>), and what is there isn't Erudition's: it may run another version than 0.23.0
⚠️ launcher: the erudition on the PATH (<program>) is another program, so a new session may not run 0.23.0; erudition upgrade puts the launcher back
⚠️ launcher: … ; the launcher is <program>, which has to come first
⚠️ launcher: no erudition is on the PATH, so a new session doesn't find 0.23.0; erudition upgrade writes the launcher <program>
```

A held version, in doctor, at a session's start, and there for a work account:

```
⚠️ version: 0.22.0 installed; 0.23.0 is held back on this machine
↷ Erudition 0.23.0 is held back on this machine; 0.22.0 is in use
Erudition 0.23.0 is held back on this machine; 0.22.0 is in use.
```

With `--check`:

```
↷ upgrade: would install 0.23.0 in a folder of its own, beside uv's 0.22.0
↷ upgrade: would go back from 0.23.0 to 0.22.0
↷ upgrade: would put Erudition's launcher at <program>, which isn't there now
```

A failure, with uv's install still in use, or the version before not taken:

```
❌ upgrade: 0.23.0 wasn't installed: it couldn't be installed (couldn't write the launcher <program> (<why>)); uv's 0.22.0 is still in use
❌ upgrade: 0.23.0 wasn't installed: it couldn't be installed (couldn't write the launcher <program> (<why>), nor the bridge <cli.py> (<why>)); uv's 0.22.0 is still in use
❌ upgrade: 0.23.0 wasn't installed: it couldn't be installed (<program> didn't run 0.23.0 (<what it said>)); uv's 0.22.0 is still in use
❌ upgrade: 0.22.0 isn't in use again: its MCP server doesn't answer (<why>); 0.23.0 is still in use
```

What stops a run before it changes anything, `--check` too:

```
❌ upgrade: there is no version before 0.23.0 to go back to
❌ upgrade: 0.22.0 was in use before 0.23.0, and its folder is gone (<folder>)
❌ upgrade: 0.22.0 was in use before 0.23.0, and it can't run any more (<folder> isn't whole)
❌ upgrade: this erudition (<python>) has no version before it to go back to
❌ upgrade: nothing can be written in <folder>[, where the launcher has to be]
❌ upgrade: the erudition on the PATH is uv's in <folder>, and uv puts its programs into <other> now; run it again with UV_TOOL_BIN_DIR=<folder>
❌ upgrade: there is no uv tool install of erudition-mcp here to move; install it with: uv tool install erudition-mcp
❌ upgrade: the uv tool install here is a source (<where>), which stays as it is
❌ upgrade: 0.21.0 is from before versions had folders of their own; name a newer one: erudition upgrade --to <version>
❌ upgrade: no version under <folder> can run; install one: uv tool install --force erudition-mcp
```

Beside a success or after a run that was cut short:

```
⚠️ upgrade: the PATH finds <other> first, and the launcher is <program>
⚠️ upgrade: the PATH finds no erudition, and the launcher is <program>
⚠️ upgrade: kept 0.20.0, 0.21.0: what the vault pins can't be told
↷ upgrade: finished an earlier run, which had installed 0.23.0      (or: gone back to 0.22.0)
↷ upgrade: tidied up after an earlier run, which was cut short before it had installed 0.23.0      (or: gone back to 0.22.0)
```

## What only Windows can show

Each has a test that runs there alone or does more there. `-m wheels` takes in `TestReleases`.

1. A program that runs is renamed away and the launcher put in, and the next upgrade after the session deletes the old one: `test_uvs_program_that_runs_makes_room_for_the_launcher`.
2. A program that is read as a zip file (error 32) stays, and the bridge's `cli.py` is renamed into place while `erudition.exe` is held; the launcher follows after the session: `test_uvs_program_that_a_session_reads_gets_the_bridge_and_the_launcher_after_it`.
3. A new start, a hook, the git guard and an MCP handshake in between, beside a real server of uv's version, for the move, back and forward: `TestReleases::test_a_uv_tool_install_moves_and_goes_back_and_forward_beside_its_server`.
4. The upgrade that uv's own program started doesn't hold that program itself: `TestReleases::test_a_move_that_uvs_program_started_puts_the_launcher_there_at_once`.
5. The starts during the move. Between the two renames there is no `erudition.exe` for about 1 ms; a start in that moment finds none. The test counts those, tries them again and allows two: `TestReleases::test_no_start_fails_during_the_move`.
6. A kill in that same moment leaves no `erudition.exe`. The next run puts it back, started by `uvx` or by a version's own program.
7. What the bridge adds to a start: 73 to 75 ms in 07's form of it (limit 80), not measured again with this one.

## Broken on purpose

Each of these was put into the code alone, and the test beside it failed. Four were caught by none at first; their tests are marked as new.

| The code with this fault | `test_…` that fails |
|---|---|
| a launcher that can't be written is no failure | `a_move_that_fails_…[the launcher]` |
| a failed move leaves `current` | `a_move_that_fails_…[the launcher, a launcher that doesn't run]` |
| the launcher isn't tried in its place | `a_move_that_fails_…[a launcher that doesn't run]` |
| the launcher is written through uv's link | `the_launcher_takes_the_place_of_uvs_link_…` |
| a launcher of other versions counts as this one | `a_launcher_and_a_bridge_know_whose_versions_they_run` |
| uv's version is named as the one to go back to | `right_after_the_move_there_is_no_version_to_go_back_to` |
| the move goes down to an older pin | `a_uv_tool_install_moves_…[the pin is below it]` (new) |
| `--back` reads `previous` before the tidying | `back_after_an_upgrade_that_was_killed_…` |
| going back holds nothing | `back_takes_the_version_before_…` |
| a plain upgrade keeps the hold | `an_upgrade_that_works_ends_the_hold_…` |
| an upgrade with nothing to install keeps the hold | `an_upgrade_that_has_nothing_to_install_ends_the_hold` |
| a step back that fails forgets the version before | `a_step_back_that_is_killed_…, a_version_before_that_fails_its_check_…` |
| the check before going back is left out | `a_version_before_that_fails_its_check_…` |
| `--back` takes a version that isn't whole | `without_a_version_before_back_says_so_…[its program is gone]` |
| the pinned version is deleted | `a_version_that_anything_names_is_kept_…[the pin, the pin's floor]` |
| the held version is deleted | `a_version_that_anything_names_is_kept_…[held]` |
| an unknown pin counts as none | `while_nobody_can_tell_what_is_pinned_…` |
| a vault that isn't there pins nothing | `while_nobody_can_tell_what_is_pinned_…[no vault]` |
| a pin of the held version ends the hold | `a_version_that_was_gone_back_from_is_held_…` |
| a newer pin doesn't end the hold | `a_version_that_is_held_back_is_said_…[0.23.1]` |
| the bridge is written into uv's file | `new_starts_get_the_version_through_the_bridge[hardlink, symlink]` |
| `cli.py` is bridged before the module it leads to is there | `a_move_beside_a_session_that_is_killed_…[bridge beside]` (new: the guard) |
| a bridge that fails stays | `a_bridge_that_fails_…[is damaged]` |
| the guard of uv's install says nothing and lets through | `the_guard_of_uvs_install_answers_through_the_bridge_…` |
| a damaged bridge lets a work command through | `a_bridge_that_is_damaged_lets_no_work_command_through` |
| the program that made room is deleted with none in its place | `a_move_beside_a_session_that_is_killed_…[program away]` |
| the program that made room stays away when the launcher can't follow | `uvs_program_that_made_room_for_nothing_has_its_name_back` (new) |
| a later upgrade that fails at the launcher leaves `current` | `an_upgrade_during_which_uv_puts_its_program_back_…` (new) |
| a killed move is ended without a launcher | `a_killed_move_whose_launcher_cannot_be_written_later_either_…` |
| Windows' launcher falls back to the held version | `the_version_that_was_gone_back_from_stays_unused[windows]` |
| the shell launcher falls back to the held version | `the_version_that_was_gone_back_from_stays_unused[posix]` |
| `--check` doesn't see a lock that is none | `a_move_that_check_refuses_…` |
| `--check` doesn't see that the launcher can't be written | `a_move_that_check_refuses_…[no room for the launcher]` |
| `--check` doesn't say that the launcher is gone | `the_launcher_comes_back_after_uv_has_put_its_program_there_again` |
| uv's program in another folder is no reason to stop | `a_program_that_uv_put_elsewhere_…` |
| another program that the PATH finds first isn't said | `a_move_says_when_the_path_finds_another_program_first` |
| uvx is taken for any other install | `the_move_through_uvx_…` |
| a launcher that can't come back is no reason to stop | `where_uvs_program_cannot_be_replaced_again_…` |
| a launcher that is held for a moment is another program | `a_launcher_that_is_held_for_a_moment_…` |
| the upgrade keeps uv's program open itself (Windows) | `an_upgrade_on_windows_does_not_have_uvs_program_open_…` |
| doctor says nothing of uv's program on the PATH | `doctor_warns_once_…, doctor_names_a_program_…` |

## Choices the ticket leaves open

- A held version still runs when it is the only whole one: the launcher would else find none.
- `--back` right after the first move is refused. uv's install has no folder among the versions, so `previous` names none.
- An install from a source keeps the old way, as 09's rule 7 has it. On a machine that has moved already the launcher is put back for it too.
- A vault that pins a version below the installed one, without `--to`: the move takes the installed version along and doesn't go down to the pin.
- A held version that is older than the vault's pin is written down as held, for the launcher, and isn't said: the pin is a newer one already.
