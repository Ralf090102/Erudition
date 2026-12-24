# v21/26: the move from a uv tool install, and the way back

Run on 2026-12-24 on an Apple silicon Mac (10 cores, 16 GB, macOS 27.3) with uv 0.13.13, other work running beside it (load 9 to 16). The first form of this ran on Windows and failed there in one point: the launcher's step renamed uv's program away, and when the launcher was then refused the name, no `erudition` was left while the run said ✅. The order that replaced it was measured there before it was built (the rows with "Windows" below). The form described here has run on the Mac only, where tests stand in for Windows' rules; the list below says what Windows has to show. Linux runs in 09's CI job.

## Measured

| What | Result |
|---|---|
| Starts of `erudition --version` by two loops while a uv tool install of this repo's wheel moves to a newer version | 585, none failed, each loop from the old version to the new one |
| `--version` through the launcher, and by the version's own program | 62.4 ms and 51.6 ms (10.8 ms more; the limit for a hook is 40) |
| A version's folder | 43 MB. The old tool's folder stays beside it until the person deletes it |
| Points at which the move is killed, for the installed version and for a newer one | 14 each; after each `erudition` answers, and the next run ends the move |
| The same beside a session that holds uv's program (Windows stood in for) | 7 points, each followed by a run beside a session that reads the program, one that only runs, and none |
| The launcher's step alone, ended by a kill and by Ctrl-C after each single file that it changes (Windows stood in for): no session, one that runs, one that reads the program, and a launcher that is refused each time | an `erudition` is there after each change and answers, the git guard too |
| Windows: starts while the launcher takes the place by replace, second name, replace, with other programs opening the file | 1,237, none found no program; Ctrl-C and kills between any two steps left one |
| Windows: starts without a pause beside such swaps without a pause | 14 of 1,966 ended with exit 1, each under way at the moment of a swap |
| Windows: the swap beside an open MCP session | refused both ways, so the bridge takes over |
| Points at which `--back` is killed | 9, each followed by another `--back` and by an upgrade |

**Check 5, a copy of the real folder.** The real uv tool folder (0.20.0 from PyPI) was copied with `cp -R` into a test's temp folder and its programs were pointed at the copy. An MCP server of that 0.20.0 was started from it and stayed open. `erudition upgrade` ran through `uvx` from this repo's wheel (as 0.90.5) and moved it to 0.90.4; then an upgrade to 0.90.5, `--back`, `--back` again, `--back`. After the move and after each of the first two steps back, `--version`, a hook, the git guard and an MCP handshake answered through the `erudition` on the PATH. The server answered to the end. The copy's files were the same afterwards but for what Python compiles. Then the command from the last line (`rm -r <folder>`) was run on the copy, and everything still answered. The real folder's names, times, sizes and modes were the same before and after. 62 s.

## What makes each change safe

| What is deleted, renamed or overwritten | The fact it rests on | Shown by (`tests/test_versions.py`) |
|---|---|---|
| uv's link on the PATH gives way to the launcher (macOS, Linux) | A rename replaces the link and never what it leads to; `current` names a whole, checked version by then. The launcher is tried in its place, and the link is put back when it doesn't answer with that version | `…takes_the_place_of_uvs_link…`, `…move_that_fails…` |
| uv's `erudition.exe` gives way to the launcher (Windows) | One `os.replace`: the name leads to the old program or to the launcher and never to nothing. The old one is put back the same way when the launcher doesn't answer | `…after_each_file_that_is_changed…`, `…move_that_fails…` |
| Its second name, `.erudition.exe-<8 hex>.old`, is deleted | It is a second name of the same file, and there is an `erudition` at the first one. Where there is none, it is renamed to that instead | `…session_that_is_killed…[runs-second name-…]`, `…went_away_beside_its_second_name…` |
| An older launcher, or one that can't be started, is written again | In the same way; its two lines say that it is one for these versions, so nothing else is replaced | `…older_launcher_that_runs…`, `…cannot_be_started…` |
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
↷ upgrade: uv still holds its old install; once every session that is open now has ended, delete it: rm -r <folder>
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
↷ upgrade: <program> couldn't be started; it runs 0.23.0 again
❌ upgrade: couldn't write the launcher <program> (<why>); <program> runs 0.22.0 now and not 0.23.0; erudition upgrade tries again
❌ upgrade: couldn't read <program>; try again once no other program holds it
❌ upgrade: <what failed>; there is no <program> now; this puts one there: uvx --from erudition-mcp==0.23.0 erudition upgrade
❌ upgrade: <what failed>; <program> doesn't run Erudition now; this puts one there: uvx --from erudition-mcp==0.23.0 erudition upgrade
⚠️ upgrade: the erudition on the PATH (<program>) runs 0.22.0 and not 0.23.0; with uv on the PATH, erudition upgrade puts the launcher there
⚠️ launcher: the erudition on the PATH (<program>) is another program, so a new session may not run 0.23.0; erudition upgrade puts the launcher back
⚠️ launcher: … ; the launcher is <program>, which has to come first
⚠️ launcher: … ; with uv on the PATH, erudition upgrade puts the launcher back
⚠️ launcher: no erudition is on the PATH, so a new session doesn't find 0.23.0; erudition upgrade writes the launcher <program>
⚠️ launcher: no erudition is on the PATH, so a new session doesn't find 0.23.0; with uv on the PATH, erudition upgrade writes the launcher
⚠️ launcher: the erudition on the PATH (<program>) can't be read, so nobody can tell what a new session runs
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
❌ upgrade: 0.21.0 is from before versions had folders of their own; name a newer one: uvx --from erudition-mcp==<x> erudition upgrade --to <version>
❌ upgrade: no version under <folder> can run; install one: uv tool install --force erudition-mcp
```

Beside a success or after a run that was cut short:

```
⚠️ upgrade: the PATH finds <other> first, and the launcher is <program>
⚠️ upgrade: the PATH finds no erudition, and the launcher is <program>
⚠️ upgrade: kept 0.20.0, 0.21.0: what the vault pins can't be told
❌ upgrade: another run has put 0.23.0 in use meanwhile; run it again
↷ upgrade: finished an earlier run, which had installed 0.23.0      (or: gone back to 0.22.0)
↷ upgrade: tidied up after an earlier run, which was cut short before it had installed 0.23.0      (or: gone back to 0.22.0)
```

## What only Windows can show

Each has a test that runs there alone or does more there. `-m wheels` takes in `TestReleases`.

1. The launcher takes the place of a program that runs once that has a second name, and the next upgrade after the session deletes that one: `test_uvs_program_that_runs_makes_room_for_the_launcher`, and `test_an_older_launcher_that_runs_is_replaced`.
2. A program that is read as a zip file (error 32) stays, and the bridge's `cli.py` is renamed into place while `erudition.exe` is held; the launcher follows after the session: `test_uvs_program_that_a_session_reads_gets_the_bridge_and_the_launcher_after_it`.
3. A new start, a hook, the git guard and an MCP handshake in between, beside a real server of uv's version, for the move, back and forward: `TestReleases::test_a_uv_tool_install_moves_and_goes_back_and_forward_beside_its_server`.
4. The upgrade that uv's own program started doesn't hold that program itself: `TestReleases::test_a_move_that_uvs_program_started_puts_the_launcher_there_at_once`.
5. The starts during the move: each finds a program. One that is under way at the swap may end with exit 1; the test allows that once for each of its two loops, and only when the program changed during that start: `TestReleases::test_no_start_fails_during_the_move`.
6. A kill or Ctrl-C after each file that the launcher's step changes, beside a real session that runs from uv's program or has it open: `test_after_each_file_that_is_changed_there_is_an_erudition_that_works`, `test_a_move_beside_a_session_that_is_killed_leaves_a_working_program`.
7. What the bridge adds to a start: 73 to 75 ms in 07's form of it (limit 80), not measured again with this one.

## The thread filter

`thread-filter` hides what a work account may not see of T3's threads: Claude Code shows the hook's answer in place of the tool's. It shows the tool's own answer, whole, when the hook ends with another code than 0, prints no JSON or runs into its time limit ([facts of v14](../../v14/evidence/facts.md)). With no version to run the launcher ended with 127, and of a version that broke off midway it handed on the half and the code.

Now the launcher and the bridge answer for it: exit 0 with the note that `threads.py` gives for a failed check, unless the version ended as one that answered. They hold the version's answer back until then. Shown for both forms by `test_with_no_version_at_all…`, `test_a_version_that_does_not_answer…`, `test_an_answer_that_breaks_off_is_hidden_whole`, `test_a_line_that_nobody_can_read…`, `test_a_bridge_that_is_damaged…` and in bash, dash and zsh.

What no launcher can hide: a hook that runs into Claude Code's time limit or is killed with the shell around it, an `erudition` that isn't on the PATH at all, and an answer that is too long for Claude Code, which it saves whole to a file before it asks the hook: a version cleans that file, the note alone does not.

## Broken on purpose

Each of these was put into the code alone, and the test beside it failed (64 in the last round). Six were caught by none at first; their tests are marked as new.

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
| uv's program is renamed away for the launcher | `after_each_file_that_is_changed_…` |
| no second name is tried | `every_step_of_the_move_beside_a_session_…[runs]` |
| the second name stays after a swap that failed | `a_launcher_that_finds_no_way_in_…` |
| the second name is deleted with none in the first one's place | `a_program_that_went_away_beside_its_second_name_…` |
| a bridged machine is fine whatever the swap left | `a_program_that_goes_away_during_the_swap_…[with the bridge in]` |
| uv's program is put back with one try | `uvs_program_that_cannot_come_back_for_a_moment_…` |
| a bridge that can't be written stays half there | `a_bridge_that_fails_…[cannot be written]` |
| an older launcher that runs isn't replaced | `an_older_launcher_that_runs_is_replaced` |
| a launcher that can't be started is right | `a_launcher_that_cannot_be_started_…` |
| a launcher that is right is written again | `a_launcher_that_is_right_needs_no_room_…` (new) |
| a launcher that can't be read is another program | `a_launcher_that_cannot_be_read_…` |
| the launcher that the PATH finds doesn't count | `the_launcher_that_the_path_finds_is_the_one` |
| a bridged machine hasn't moved | `through_uvx_a_bridged_machine_…` |
| an upgrade on a state that names the version in use looks like a step back | `an_upgrade_is_no_step_back_…` |
| a step back that fails lets go of the hold | `a_step_back_that_fails_keeps_the_hold` |
| a run that failed always says that the old version is in use | `an_upgrade_during_which_uv_puts_its_program_back_…` |
| without a uv nothing is said of another program | `without_uv_a_program_that_is_another_one_is_said` |
| doctor promises a launcher without a uv | `doctor_promises_nothing_…` |
| a filter that failed: what it said is handed on (both launchers) | `an_answer_that_breaks_off_is_hidden_whole` |
| no version is found, and nothing is hidden or blocked (both launchers) | `with_no_version_at_all_…` (new: without the shell's trap) |
| a damaged bridge hides nothing | `a_bridge_that_is_damaged_…` |
| an interrupted version ends the shell launcher | `a_version_that_does_not_answer_…[it is interrupted]` |
| what the shell launcher couldn't say comes before the note | `a_line_that_nobody_can_read_…` |
| a later upgrade that fails at the launcher leaves no `current` beside uv's folder | `an_upgrade_during_which_uv_puts_its_program_back_…` (new) |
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
- The launcher that the PATH finds first is the one that counts, also when uv puts its programs elsewhere by now: a second one would be found by nobody.
- An `erudition` that something else took away during the swap makes the run fail, though the new version is installed: a new session would find none.
- An install from a source keeps the old way, as 09's rule 7 has it. On a machine that has moved already the launcher is put back for it too.
- A vault that pins a version below the installed one, without `--to`: the move takes the installed version along and doesn't go down to the pin.
- A held version that is older than the vault's pin is written down as held, for the launcher, and isn't said: the pin is a newer one already.
