# Triage: digest group (digest, dailynote, state, verdicts, memory_sync)

Survivors from `<module>.survivors.tsv`, lines at HEAD 440a32d. Verdicts: **dead** (delete it), **gap-high** / **gap-low**
(user-visible change no test pins; add the test), **equivalent** (performance, unread wording, or pinned by a
subprocess test), **caught** (timeout or false survivor).

**Probe false survivor:** `digest.py:440` (`return 0` under `ERU_AUTOMATION=1`) is recorded as "survived, 1 passed
in 0.22s". It is not. The probe's coverage data gives one covering test,
`tests/test_digest.py::test_cli_off_and_automation_env`. In a clean copy of HEAD (`git archive`, scratch dir) with
line 440 replaced by `pass`, that test fails on Python 3.11 (`-p no:randomly`, as the probe runs it) and on 3.15, at
`assert capsys.readouterr().out == ""`: the output is `digest: automation is off ([automation] enabled = true in the
manifest turns it on)`. A scripted rerun that applied each deletion the probe's way also recorded it as `1 failed`.
The probe's worker result for this row is wrong; the cause was not found (worth a look before trusting other rows
with very short runs).

**Local rerun** (stopped early on the coordinator's call): every survivor was re-applied the probe's way in a scratch
copy and its covering tests (from `.erudition-probe/coverage.json`) were run with `pytest -x`. All 41 digest rows:
only 440 failed, every other row survived again. dailynote: 58-59 and 60 survived again; 55-60 and 56 timed out (as in
the probe); 90 and 91 timed out at my 300 s limit with 712 covering tests, which is inconclusive (the probe allowed
600 s and saw them pass), so they stay as the probe recorded them. Rows from 133 on, state, verdicts and memory_sync
were not rerun. The scratch copy was restored to HEAD.

## erudition/digest.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 53 | gap-low | `os_tag()` returns None, so every session line is tagged `auto:session@None` (the interface's `auto:session@*` allows it). `test_digest.py:125` builds its expected line from `digest.os_tag()` itself, so it can't see the change. | `test_digest.py::test_os_tag_names_the_platform`: monkeypatch `sys.platform` to `darwin`/`win32`/`linux` → `mac`/`win`/`linux`. |
| 77-78 | gap-low | An empty run prints the three zero-count lines instead of `Nothing to digest since …`. No test asserts that sentence. | `test_digest.py::test_an_empty_backfill_says_nothing_to_digest`: backfill with no transcripts or commits → `report.text().startswith("Nothing to digest since ")`. |
| 78 | gap-low | Same as 77-78: the if body becomes `pass` and execution falls through to the counts. | Same test. |
| 87-88 | gap-low | Skipped repos (A25: `git log failed`, `missing`, `not a git repo`) vanish from the text report; only `--json` would show them. | `test_digest.py::test_text_report_lists_skipped_repos`: allowlist a missing folder → `"git repos skipped: <folder> (missing)" in report.text()`. |
| 88 | gap-low | Same as 87-88. | Same test. |
| 89 | gap-low | `--dry-run` without `--json` prints counts but none of the lines it would write, which is the dry run's whole purpose. `test_digest.py:164` reads `report.would_write`, not the text. | `test_digest.py::test_dry_run_text_shows_would_write`: dry backfill → `"would write: " in report.text()`. |
| 90 | gap-low | Errors (refused writes, git failures, crashed sessions) no longer appear in the printed report, so a failing digest reads as a clean one. Priority could be raised: it hides every other failure. | `test_digest.py::test_text_report_shows_errors`: `Report(errors=["x"]).text()` ends with `⚠️ x`. |
| 131-133 | gap-low | A transcript with no prompts (common in a backfill) reaches `project_for(None…)` → `AttributeError` caught by `_guarded` → an `⚠️` error line per such transcript instead of a `no prompts` skip. | `test_digest.py::test_a_transcript_without_prompts_is_skipped`: empty `.jsonl` in the transcripts dir → `report.skipped == {"no prompts": 1}` and `report.errors == []`. |
| 139 | **gap-high** | Without the return, a non-allowlisted session carries on with `project=None`. Usually `logged_itself(session, None)` raises → error line (noise; `test_digest.py:120` checks only `skipped`). But when the state entry is `pending` (the repo was drafted, then removed from `[automation.projects]`), `logged_itself` is short-circuited and the transcript goes through `summarise()`: a repo the owner de-allowlisted is sent to `claude -p`. | `test_digest.py::test_a_deallowlisted_repo_is_never_summarised`: state entry `pending` for the session, project not allowlisted, summariser stub that records calls → `report.skipped == {"not allowlisted": 1}`, no summariser call, `report.errors == []`. |
| 155-157 | **gap-high** | This skip is what keeps the backfill's overlap window (`backfill_candidates` reprocesses `since - quiet_minutes`) from re-running sessions. Without it a pending session is re-summarised every run (an LLM call each), and a different summary makes `add_pending` return `updated`, which replaces the pending line in the Daily, wiping an edit the owner made to it before resolving. | `test_digest.py::test_an_unchanged_pending_session_is_not_resummarised`: digest a session, edit its pending line in the Daily, rerun with a summariser returning other text and the same transcript → Daily keeps the edit, `report.skipped == {"unchanged": 1}`. |
| 171-172 | gap-low | A refused session isn't recorded, so each run re-runs the summariser's refusal and reports it under `refused` again instead of `unchanged`; with `--session X --then-backfill` the same refusal is counted twice in one report. | `test_digest.py::test_a_refused_session_is_recorded`: summariser refuses → `state.load(vault)["sessions"][id]["status"] == "refused"`. |
| 172 | gap-low | Same as 171-172. | Same test. |
| 173 | gap-low | Execution continues with a `SummaryRefused` → `summary.by` raises `AttributeError` → a spurious `⚠️` error next to the refusal. Nothing is written. | `test_digest.py::test_a_refusal_is_not_also_an_error`: refused session → `report.errors == []`. |
| 186-188 | **gap-high** | When `add_pending` refuses (any `_check` refusal, e.g. a source the interface doesn't allow), the error disappears, the state records `pending` with `last_seen = ended`, and the report says `unchanged`. Every later run skips it at 155 (`seen >= ended`, status pending), so once the cause is fixed the session is still never written: lost silently. | `test_digest.py::test_a_refused_draft_is_retried_next_run`: interface whose sources exclude `auto:session@*` → `report.errors` names the id and the state has no `pending` entry; allow the source, rerun → line written. |
| 196 | gap-low | A session whose line was already pending/logged isn't counted, so a run that only met it prints `Nothing to digest` instead of `1 skipped (unchanged)`. | `test_digest.py::test_a_duplicate_draft_counts_as_unchanged`: digest the same session twice after clearing state → second `report.skipped == {"unchanged": 1}`. |
| 208-209 | gap-low | `scope is None` is unreachable (only caller, line 135, requires `ctx.scope is not None`). `not cwd` isn't: a transcript with no cwd judges `Path("")`, i.e. the digest process's own cwd, so in a scoped run started from inside a shared repo it is attributed to that repo's project. | `test_hooks_scope.py::test_a_session_without_cwd_maps_to_no_shared_repo`: scoped backfill, transcript without `cwd`, `monkeypatch.chdir(shared repo)` → `not allowlisted`. (The `scope is None` half could be dropped, but not the line.) |
| 212-213 | gap-low | Reachable when the vault folder sits under `projects_root` and `repo_zone` gives it a `shared/*` zone (the vault folder listed in a shared zone's `repos`, or its origin matching a shared zone's `remotes` prefix): a session run in the vault would be drafted to the shared project. `project_for` (transcript.py:286) excludes the vault only on the personal path. | `test_hooks_scope.py::test_a_vault_session_never_maps_to_a_shared_project`: shared zone claiming the vault folder, session cwd in the vault → `not allowlisted`. |
| 215-216 | gap-low | A cwd outside `projects_root` gives `root / None` → `TypeError` → an error line per such session in every scoped backfill, instead of `not allowlisted`. | `test_hooks_scope.py::test_a_session_outside_projects_root_is_skipped`: scoped run, cwd `/tmp/x` → `skipped == {"not allowlisted": 1}`, no errors. |
| 221-222 | gap-low | The log-grant half is backed up by `scope_session_filter` (`project_named` requires `may(note, "log")`, access.py:1079), so no access leak. What changes: zone None → `table.zones[None]` `KeyError` → error line; a non-`shared/` zone the account may log to (its own zone) now maps repos by folder name and digests sessions the allowlist didn't name. | `test_hooks_scope.py::test_only_shared_zones_map_repos`: repo in the account's own zone, not allowlisted → `not allowlisted`. |
| 222 | gap-low | Same as 221-222. | Same test. |
| 226-227 | gap-low | A shared zone with two project notes and a repo named like one of them maps to None (`not allowlisted`) instead of that note. | `test_hooks_scope.py::test_a_shared_repo_maps_to_its_named_note`: zone notes `Alpha`, `Beta`; repo folder `alpha` → draft for `Alpha`. |
| 227 | gap-low | Same as 226-227. | Same test. |
| 254 | gap-low | `report.git_skipped` stays empty, so A25's `git log failed` (and `missing`, `not a git repo`, `no user.email`) never reaches the report or `--json`. | `test_digest.py::test_git_skips_reach_the_report`: allowlist a folder without `.git` → `report.git_skipped == {folder: "not a git repo"}`. |
| 275-279 | gap-low | `.erudition/git-counted/<day>.json` is never written. Each run recounts from `git log` alone, so a squash merge of commits counted on an earlier run (branch since deleted) is counted again (`_squash_of_counted` reads only stored subjects), and an amended/rebased commit is counted under its new key. `test_digest.py:355` only checks the dry run writes nothing. | `test_digest.py::test_a_backfill_stores_counted_commits`: non-dry backfill with one commit → `git-counted/<day>.json` exists and holds the commit key. |
| 276-279 | gap-low | Same as 275-279. | Same test. |
| 277 | gap-low | Same as 275-279. | Same test. |
| 320 | gap-low | The report says `Nothing to digest since the last run.` instead of the watermark, and `--json` has `since: ""`. | Fold into the 77-78 test: `report.text() == f"Nothing to digest since {report.since}."` with `report.since` non-empty. |
| 339 | gap-low | The run lock is not touched per session, so a backfill longer than `_STALE_LOCK_SECONDS` (600 s; one `claude -p` can take a minute) has its lock taken over and a second digest runs alongside. | `test_digest.py::test_each_session_touches_the_run_lock`: spy `os.utime` in `run_digest` with `ctx.lock_path` set and two candidates → called twice with the lock path. |
| 364 | gap-low | POSIX: one leaked fd until exit (equivalent). Windows: the open fd blocks the `unlink` at 369 (suppressed `OSError`), so `digest.lock` is left behind after every run and the next run must take it over (`_take_over` on a dead pid). No test checks the digest lock is gone after a run, so Windows CI can't catch it either. | `test_digest.py::test_the_run_lock_is_removed_after_a_run`: `digest.run(["--backfill"])` → `not (vault/".erudition/digest.lock").exists()`. |
| 388-389 | gap-low | A vault with automation on and no note interface runs anyway: each session and the git pass fail on `ctx.interface.folders` → error lines, instead of `digest: the vault declares no note interface …` and exit 0. (`test_digest_logged.py:157` is about `append_log_line`'s message, not this one.) | `test_digest.py::test_no_interface_stops_the_digest`: manifest with `[automation] enabled = true`, no `[notes]` → `load_context()[1].startswith("the vault declares no note interface")`. |
| 392-393 | gap-low | No `projects_root` for this host → `Path(None)` at line 413 raises `TypeError` out of `run()` (uncaught: not in the except tuple) → traceback, exit 1, instead of the message and exit 0. | `test_digest.py::test_no_projects_root_stops_the_digest`: host without `projects_root` → `digest.run(["--backfill"]) == 0` and output names the host. |
| 394-395 | gap-low | With no allowlist the run proceeds: personal runs skip every session as `not allowlisted`; a scoped run can still digest shared-zone repos through `shared_repo_project`, against the stated gate. | `test_digest.py::test_an_empty_allowlist_stops_the_digest`: `[automation]` enabled, no projects → `load_context() == (None, "no allowlisted projects ([automation.projects])")`. |
| 395 | gap-low | Same as 394-395. | Same test. |
| 406-407 | **dead** | `run_as` returns a non-None name only for `account.kind == "account"` (access.py:983-985), which `current_account` creates only when the lock is an `AccessTable` (access.py:947-951; the same `lock` object is passed at line 402), or for the personal path after access.py:990 refuses a non-table. So `lock` is always an `AccessTable` here. | Delete lines 406-407 (keep a type narrowing via `assert isinstance` only if mypy needs it). |
| 410-411 | gap-low | An account without a `config_dir` for this host gives `None / "projects"` → `TypeError` out of `run()` → traceback, exit 1, instead of `digest: account X has no config_dir`, exit 0. | `test_hooks_scope.py::test_a_scope_without_config_dir_is_reported`: lock account with no folder for the host → `digest.run(["--backfill","--scope",X]) == 0`, output names it. |
| 426-428 | equivalent | Pinned by a subprocess test coverage can't see: `tests/test_verdicts.py::test_stats_refuses_a_work_account` asserts exit 1 and the exact refusal. | none |
| 440 | caught (false survivor) | See the note at the top: with it deleted, `tests/test_digest.py::test_cli_off_and_automation_env` fails (stdout is the automation-off message, not empty), confirmed on 3.11 and 3.15. | none; recheck the probe's worker for this row. |
| 455 | gap-low | `erudition digest` with no mode exits 2 silently instead of printing the usage line. | `test_digest.py::test_no_mode_prints_usage`: `digest.run([]) == 2` and `"usage: erudition digest" in capsys.readouterr().err`. |
| 472 | **gap-high** | Without the return, a second digest that found the run lock held proceeds into `run_digest` concurrently (with `lock_path=None`, no heartbeat). This is the only mutual exclusion between SessionEnd digests and backfills; two runs both summarise and both merge state. `test_digest.py:263/284` check only the printed `already running`. | `test_digest.py::test_a_held_lock_runs_nothing`: create `digest.lock` held by a live pid → `digest.run(["--backfill"]) == 0`, no Daily written, state file unchanged. |
| 480-481 | gap-low | The stderr line telling a scoped run that sessions were dropped for lack of a log grant disappears; the report still counts them as skipped. It is the only place the reason is shown. | `test_hooks_scope.py::test_dropped_sessions_are_named_on_stderr`: scoped backfill with a session in a project without a log grant → `"no log grant" in capsys.readouterr().err`. |
| 481 | gap-low | Same as 480-481. | Same test. |

Tally: dead 1 / gap-high 4 / gap-low 34 / equivalent 1 / caught (false survivor) 1.

## erudition/dailynote.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 55-60 | caught (timeout) | Deleting the try/except makes `_retrying` loop forever; covering tests hang. | none |
| 56 | caught (timeout) | `while True` with no return never exits. | none |
| 58-59 | gap-low (hang) | Without the deadline/exists check, a persistent `PermissionError` retries forever. On POSIX a note with mode 000 (or a Windows file locked for good) hangs `read`, `read_text` and `write_atomic`'s replace: the MCP server or a hook blocks instead of reporting. `resolve_pending` (pending.py:251) expects an `OSError` to report the file unreadable. Priority could be raised for the hang. | `test_dailynote.py::test_a_persistent_permission_error_raises` (skip on Windows/root): `chmod 000` a note, monkeypatch `_REPLACE_RETRY_SECONDS = 0.05` → `dailynote.read` raises `PermissionError`. |
| 60 | equivalent | Without the sleep the retry spins the CPU for up to 5 s; same result. | none |
| 90 | gap-low | Crash safety: without `flush`, `fsync` syncs a file whose bytes are still in Python's buffer, so after a power loss the replaced note can be empty. Untestable by crashing; testable by what fsync sees. | `test_dailynote.py::test_write_atomic_syncs_the_full_text`: wrap `os.fsync` to record `os.fstat(fd).st_size` → equals the encoded length, and the call happens before `os.replace`. |
| 91 | gap-low | Crash safety: no `fsync` before the rename, so a power loss can leave the note renamed to an unsynced (empty) file. | Same test (asserts fsync was called). |
| 133 | **dead** | `find_heading` falls off the end and returns None anyway (Python's implicit return); callers only compare to None. | Delete line 133. |
| 155 | caught (timeout) | `while lines and not lines[-1].strip()` without the pop never ends. | none |
| 174 | gap-low | A Daily with no `## Log` gets `## Log` with no `-` placeholder before the new `## Log (pending)`, unlike the template shape every other Daily has. | `test_pending.py::test_pending_in_a_daily_without_log_adds_a_placeholder`: `insert_pending(["# D", "", "## Goals", "- g"], L)` → contains `["## Log", "-", "", "## Log (pending)", L]`. |
| 177-178 | gap-low | A pending section inserted before a following heading has no blank line before that heading (`L` then `## Notes` directly). | `test_pending.py::test_pending_before_a_heading_keeps_a_blank`: `insert_pending(["## Log", "- a", "## Notes"], L)` → `["## Log", "- a", "", "## Log (pending)", L, "", "## Notes"]`. |
| 191-193 | gap-low | After an emptied pending section is removed, the blank lines at the join are no longer collapsed: resolving the last draft leaves two blank lines (or trailing blanks at the end of the note). | `test_pending.py::test_dropping_pending_collapses_blanks`: `drop_empty_pending(["## Log", "- a", "", "## Log (pending)", "", "## Notes"])` → `["## Log", "- a", "", "## Notes"]`. |
| 192 | gap-low | Same as 191-193: `start -= 1` (line 193) still runs, so the loop ends, but no blank line is removed. | Same test. |
| 194-195 | gap-low | When the removed section sat between a text line and a heading with no blanks, the heading ends up glued to the text (`- a` then `## Notes`). | `test_pending.py::test_dropping_pending_keeps_a_blank_before_a_heading`: `drop_empty_pending(["## Log", "- a", "## Log (pending)", "## Notes"])` → `["## Log", "- a", "", "## Notes"]`. |

Tally: dead 1 / gap-high 0 / gap-low 8 / equivalent 1 / caught (timeout) 3.

## erudition/state.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 26 | **dead** | The only reader of the watermark is `digest.py:318`, `data.get(ctx.last_run_key)`, which gives None for a missing key exactly as for `null`; `grep -rn last_run erudition/` finds no subscript read. The only other effect is that `digest-state.json` (untracked, Erudition-internal) omits `"last_run": null` until the first backfill. | Delete line 26 (and drop `"last_run": iso | null` from the module docstring's shape or mark it optional). |
| 56 | gap-low | `mark()` on an id the state never saw (resolved on a machine that didn't draft it) or whose `last_seen` is `""` (a session with no end time, digest.py:148) leaves no timestamp, and `save` keeps entries with no parsable `last_seen` forever (state.py:37): the 60-day pruning stops working for them. | `test_digest.py::test_marked_entries_are_pruned_after_60_days`: `state.mark(vault, "abc", "approved")`, then `save` with `now` 61 days later (freeze `dt`) → `"abc"` gone. |

Tally: dead 1 / gap-high 0 / gap-low 1 / equivalent 0.

## erudition/verdicts.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 37-38 | equivalent | Without the early return, `append([])` (a resolve whose ids were all unknown) opens the file for append and writes nothing, creating an empty `verdicts.jsonl` or adding a `\n` to a torn tail. `read` and `stats` give the same output for both ("no verdicts recorded yet", same records). Only file I/O changes. | none (or delete; it is a fast path) |
| 38 | equivalent | Same as 37-38. | none |
| 40 | **dead** | The only caller, `pending.resolve_pending` (pending.py:281), runs inside `logline.vault_lock` (pending.py:246, whose `file_lock` calls `ensure_workdir(.erudition)`, logline.py:444) and after `_write` → `write_atomic` → `ensure_workdir(vault/.erudition)` (dailynote.py:84). `verdicts_path(vault).parent` is that folder, so it always exists here. | Delete line 40 (if `append` should stay safe for other callers, use `dailynote.ensure_workdir`, which also writes the `.gitignore`). |
| 64 | gap-low | A record whose `resolved_at` isn't ISO is accepted by `read`, then `stats` raises `ValueError` at line 83 → `erudition digest --stats` crashes with a traceback instead of counting it under "skipped N unreadable lines". | `test_verdicts.py::test_a_bad_resolved_at_is_unreadable_not_a_crash`: `stats([_rec("Beta","approved"), rec with resolved_at "nope"])` → code 0, last line `skipped 1 unreadable lines`. |

Tally: dead 1 / gap-high 0 / gap-low 1 / equivalent 2.

## erudition/memory_sync.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 48 | equivalent | Every copied file creates its own parent (line 54), which includes `target`. With no source files, `target.rglob` on a missing folder yields nothing (checked on Python 3.11 and 3.15) and the message is the same; the only difference is that an empty `target` folder is not created. Claude Code reads a missing memory folder the same as an empty one. | none (deletable if an empty mirror folder is not wanted) |

Tally: dead 0 / gap-high 0 / gap-low 0 / equivalent 1.

## Group tally

| module | dead | gap-high | gap-low | equivalent | caught |
|---|---|---|---|---|---|
| digest | 1 | 4 | 34 | 1 | 1 (false survivor, 440) |
| dailynote | 1 | 0 | 8 | 1 | 3 (timeouts) |
| state | 1 | 0 | 1 | 0 | 0 |
| verdicts | 1 | 0 | 1 | 2 | 0 |
| memory_sync | 0 | 0 | 0 | 1 | 0 |
