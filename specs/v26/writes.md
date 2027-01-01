# Everything that writes

Read in the code of 0.30.0 on 2027-01-01 by two readers, not run. The columns say whether a test of today interrupts this very operation: **M** the vault is moved meanwhile, **K** the program is killed halfway, **H** another program holds the file. "shared" means that only the common writer (`dailynote.write_atomic`) is tested so, "–" that no test was found. A full disk has one test, of an approval. Ticket 03 replaces this list by one that a test holds.

## Ticket 04: notes

| Operation | Code | M | K | H |
|---|---|---|---|---|
| The common writer | `dailynote.py:168` | yes | yes | yes |
| `.erudition/` and its `.gitignore` | `dailynote.py:107` | yes | – | – |
| `write_note`, `append_to_note`, `str_replace_in_note` | `server.py:298` | `write_note` | shared | – |
| `append_log_line` | `logline.py:300` | before the call | shared | the replace |
| `save_memory` | `server.py:792` | before the call | – | `MEMORY.md` |
| A capture from the page | `capture.py:61` | shared | yes | its list of ids |
| An objective ticked, moved, added, deleted | `objectives.py:246` | shared | shared | – |
| A memory changed | `memories.py:194` | shared | – | yes |
| A memory deleted or brought back | `memories.py:213`, `:233` | shared | yes | yes |
| The trash emptied after 30 days | `memories.py:260` | – | – | reading only |
| A pin | `pins.py:420` | shared | shared | – |
| The list of accepted findings | `lint.py:1768` | – | – | – |
| The search index | `search_index.py:183` | – | – | yes |
| CURRENT, Dashboard, Installed, hotspots | `render.py:408` | yes | – | – |
| What Home counts as seen; a project kept or brought back | `home.py:841`, `memoryuse.py:1052` | – | the latter | yes |
| The writers' lock | `logline.py:547` | – | yes | yes |

## Ticket 05: drafts

| Operation | Code | M | K | H |
|---|---|---|---|---|
| A draft written or renewed | `pending.py:111` | shared | shared | yes |
| Drafts approved, edited, discarded | `pending.py:348` | before the call | – | yes |
| A digest of sessions | `digest.py:189`, `:396` | – | – | yes |
| A digest's commit lines and what was counted | `digest.py:309`, `gitsource.py:167` | – | – | yes |
| The digest's state and verdicts | `state.py:60`, `verdicts.py:32` | – | played | yes |
| The digest's lock | `digest.py:455` | – | yes | – |

## Ticket 06: hooks and sync

| Operation | Code | M | K | H |
|---|---|---|---|---|
| Lint's state | `lint.py:1554` | yes | – | reading only |
| The mirror of the memories | `memory_sync.py:75` | yes | yes | yes |
| What a session was given | `hook_inputs.py:357` | yes | yes | yes |
| What merges brought, and what is to be told | `arrivals.py:67`, `:159`, `:190` | yes | – | yes |
| The program behind a start | `catchup.py:76` | yes | yes | – |
| The result of a sync, and a step that hung | `syncing.py:435`, `:194` | yes | shared | – |
| A commit, a push | `git_utils.py:156`, `:365`, `:389` | the first git | yes | its lock |
| A merge, and undoing one that was cut off | `git_utils.py:616`, `:716` | – | yes; the undoing – | its lock |
| Refusals, health, the programs' logs | `refusals.py:30`, `health.py:63`, `launch.py:32` | the first | played | – |
| A thread's answer, filtered (ticket 02) | `threads.py:106` | – | – | – |

## Ticket 08: setup

| Operation | Code | M | K | H |
|---|---|---|---|---|
| `settings.json`, `CLAUDE.md`, the config, with their backups | `bootstrap.py:76`, `:96` | – | an error | yes |
| An account's setup | `bootstrap.py:1280` | – | hooks only | yes |
| Links to skills | `bootstrap.py:458` | – | – | – |
| The MCP server's entry | `bootstrap.py:370` | – | – | a failure |
| A new machine in the manifest; any change of it | `bootstrap.py:181`, `access_plan.py:347` | shared | yes | yes |
| An approval with its deny rules | `access_plan.py:1026`, `denyrules.py:1109` | – | yes | yes |
| `scope add` | `access_cli.py:376`, `:394` | – | whole files | – |
| `access export`, `access purge` | `access_cli.py:480` | – | – | – |
| A skill or server switched, and that undone | `contextsettings.py:373`, `:275` | – | an error; the undo – | – |
| Its records tidied | `contextsettings.py:420` | – | – | yes |

## Ticket 09: the page and installs

| Operation | Code | M | K | H |
|---|---|---|---|---|
| The server's own files, its logins | `ui.py:3199`, `:1045` | yes | yes | yes |
| The switch for other machines | `door.py:241` | at rest | yes | yes |
| A pairing | `door.py:954`, `:1009` | – | – | ending one |
| The page's settings, its bindings to threads | `ui.py:2315`, `threadpage.py:149` | – | shared | yes |
| Doctor's last result | `doctor.py:1076` | shared | shared | yes |
| A version installed, in use, taken away | `versions.py:449`, `:319`, `:613` | – | yes | yes |
| The launcher | `versions.py:723` | – | yes | yes |
| An install from before 0.22 | `upgrade.py:403`, `:838` | – | yes | yes |
| The install's steps, its log, the press on Install | `installsteps.py:190`, `upgrade.py:466`, `updates.py:527` | – | yes; the log – | yes; the log – |
| The look for new versions | `updates.py:182` | shared | shared | yes |
