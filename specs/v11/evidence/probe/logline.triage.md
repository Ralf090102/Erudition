# Triage: logline group (logline, manifest, pending)

Survivors from `<module>.survivors.tsv` (clean rerun), lines at 0404996 (erudition/ identical to 440a32d). Verdicts:
**dead** (delete it), **gap-high** / **gap-low** (user-visible change no test pins; add the test), **equivalent**
(performance, unread wording, or pinned by a test the probe could not see), **caught** (timeout).

Facts the verdicts lean on:
- The probe ran on macOS. Windows CI runs the same suite, so a statement whose removal breaks only Windows is pinned
  there when a test reaches that path on Windows. On Windows `os.open` gives no FILE_SHARE_DELETE, so a file with an
  open fd cannot be unlinked (PermissionError), and `os.kill(pid, 0)` calls TerminateProcess.
- A leaked fd on POSIX is not caught by any test: the probe's survivors for `os.close` show it. macOS's default soft
  limit is 256 fds, so a long-lived MCP server that leaks one fd per write fails with EMFILE after a few hundred writes.
- `server._fail_closed` turns only `_Refused` into a result; any other exception from a tool reaches the MCP client
  as an error.
- `upsert_log_line` has one caller, `digest.py:268`, whose git drafts always carry an id (`git-YYYYMMDD-<project>`).
- `resolve_pending`'s `report.paths` drives `server._after_write` (search-index update and, with `auto_commit`, the
  commit of the resolved Daily).

## erudition/logline.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 108-109 | gap-low | A Daily without a `## Log` section: `section` returns None and `lines[None[0]+1:...]` raises TypeError, so `recent_log` (and the SessionStart recap, hooks.py:676) crashes on any vault holding such a Daily within `days`. | `test_server_scope.py::test_recent_log_personal_mode_sees_everything`: add a Daily with only `## Notes` for 3 days ago; assert the exact output lines. |
| 112-113 | gap-low | Non-bullet lines in `## Log` (the blank line before `## Log (pending)`, prose) become entries when no project filter applies (personal `recent_log()`): output gains a `"<date> "` line. With a filter, `project` is None and the line is dropped anyway. | Same test: exact line list, every line `"<date> - ..."`. |
| 200-201 | gap-low | Without the guard an id-less upsert writes a line (status "written") instead of refusing. No caller reaches it (digest drafts always have an id), so low. | `test_review_fixes.py::test_upsert_validates`: `Draft("A","x","","manual","",DAY)` → message `"Refused: upsert needs an id. Nothing written."` |
| 281 | dead | Last statement of `_check`; falling off the end returns None, the same value. | Delete line 281 if mypy accepts the implicit return (`str \| None`); otherwise leave. |
| 296-297 | gap-low | `{{title}}` falls through to the date branch with the default format `YYYY-MM-DD`. The existing test's interface names Dailies `YYYY-MM-DD.md`, so title and date coincide; with any other `daily` pattern (e.g. `{dd}.{mm}.{yyyy}`) the heading gets the ISO date instead of the file name. | `test_logline.py::test_title_placeholder_is_the_file_name`: `logline._from_template(vault, interface, date(2026,12,5), "Fri 5")` starts with `"# Fri 5\n"`. |
| 312-313 | gap-low | Empty target (project `#x` or `\|x`): without it the name is `.md` and `rglob(".md")` finds nothing unless the vault holds a file literally named `.md`, so the warning stays. Differs only with such a file. | Left: needs a vault with a file named `.md`. |
| 315-316 | gap-low | A path link that exists is accepted at once. Without it, `rglob` on the basename still finds the file (Python 3.11's literal-name selector checks existence, so case-insensitive filesystems match too), except a note under `.obsidian/` or `.erudition/`, which `rglob` excludes: a link into those folders would warn. Otherwise only the cost of a vault-wide `rglob`. | Left: only a project link into `.obsidian/`/`.erudition/` shows it. |
| 328-341 | equivalent | Windows branch. On Windows, `os.kill(os.getpid(), 0)` terminates the process, so `test_single_lock.py::test_pid_alive` kills the test run in Windows CI; macOS never takes the branch. | None (pinned on Windows CI). |
| 388 | equivalent | Sleep before returning to the caller's retry loop when another takeover holds the guard: only spin rate. | None. |
| 390 | gap-low | Windows: the guard's fd stays open, `guard.unlink` raises PermissionError out of `_take_over` (pinned in Windows CI by `test_single_lock.py::test_stale_takeover_removes_a_stale_lock`). POSIX: one fd leaked per takeover, unpinned. | `test_stale_takeover_removes_a_stale_lock`: the next free fd number is the same before and after the takeover. |
| 420 | gap-high | Without the deadline, the PermissionError path (Windows: a waiter has the lock open to read its holder, routine with concurrent writers) raises NameError from `file_lock`'s `finally`: the caller gets an exception after its write, and the lock file stays behind, so every other writer in that process times out for 30 s. | `test_single_lock.py`: new test, `Path.unlink` raises PermissionError once then works; `_remove_lock` returns and the lock is gone. |
| 422-431 | caught | timeout | None. |
| 424 | gap-high | Without the `return`, a successful unlink loops and unlinks again; if another writer created the lock in between, the release deletes the new holder's lock and a third writer can enter beside it (lost update under concurrent writers). The second unlink otherwise hits FileNotFoundError and returns. | Same new test: after the first unlink, a stand-in writer creates the lock; it must still exist after `_remove_lock`. |
| 447-461 | caught | timeout | None. |
| 452 | caught | timeout | None. |
| 453 | equivalent | After a takeover the loop falls through to the deadline check and a 10 ms sleep before retrying: one sleep, plus a TimeoutError instead of the lock only when the takeover lands in the last 10 ms before the 10 s deadline. | None. |
| 456 | equivalent | Spin rate while waiting for a held lock. | None. |
| 467 | gap-low | Windows: the holder's fd stays open, `_remove_lock` cannot delete the lock, so the next acquire in the same process waits for the stale age and times out (pinned in Windows CI by any test writing twice, e.g. `test_logline.py::test_line_lands_at_the_end_of_the_log_before_the_next_section`). POSIX: one fd leaked per write (EMFILE in a long MCP session), unpinned. | `test_single_lock.py::test_the_lock_names_its_holder`: the next free fd number is the same before and after holding the lock. |
| 471 | caught | timeout | None. |
| 472-473 | equivalent | The heartbeat is a daemon thread already told to stop (`released.set()`); not joining it only lets it exit a moment later. A late `utime` on a removed lock hits OSError and returns; on a new holder's lock it only refreshes a live lock. | None. |

Tally: dead 1, gap-high 2 (420, 424), gap-low 8, equivalent 5, caught 4.

## erudition/manifest.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 65 | gap-low | The exact-name match wins over a case-folded one. Without it, on macOS/Windows `projects = {"Foo" = "A", "foo" = "B"}` maps folder `foo` to `A` (first case-folded match in table order). | `test_manifest.py::test_project_for_case_follows_the_filesystem`: `AutomationSpec(projects={"Foo": "A", "foo": "B"}).project_for("foo") == "B"` (all platforms). |
| 150-151 | gap-low | `automation = "on"` (not a table) raises AttributeError from `raw.get` instead of the ManifestError every caller reports; `load_manifest` callers (doctor, bootstrap, the server) crash instead of saying what is wrong. | `test_manifest.py`: a manifest with `automation = "on"` raises `ManifestError("automation must be a table")`. Needs a new test function (the existing parametrized test prefixes `[automation]`). |
| 193-194 | gap-low | A failing `scutil` with stdout text would become the machine name. The real scutil writes `LocalHostName: not set` to stderr with exit 1 and empty stdout (checked here: `scutil --get HostName`), so only an unexpected scutil shows it. | `test_manifest.py::test_macos_falls_back_to_the_hostname_when_scutil_gives_nothing`: param `{"returncode": 1, "stdout": "junk\n"}`. |

Tally: dead 0, gap-high 0, gap-low 3, equivalent 0, caught 0.

## erudition/pending.py

| lines | verdict | why / evidence | test sketch or deletion |
|---|---|---|---|
| 160-161 | gap-low | Scoped `list_pending` with no unreadable Daily would end with `⚠️ 0 Daily notes couldn't be read...`, and with no lines it shows that instead of `No pending Log lines.` | `test_server_scope.py::test_list_pending_hides_personal_lines`: `"couldn't be read" not in result`. |
| 173 | gap-low | `format_list` repeats the `<date> (<path>):` header before every line of the same day. | `test_pending.py::test_list_newest_first_across_dailies`: the header for 2026-12-05 appears once. |
| 185-186 | gap-low | A pending line the pattern can't read (hand-edited, no `(source)`) that carries an approved id ahead of the parseable copy: `_edited` raises AttributeError, `resolve_pending` crashes inside the lock and nothing is resolved, instead of approving the raw line. | New `test_pending.py` test: pending section with `- [[Alpha]] hand-edited ^a1` before the parsed `^a1` line, approve with an edit; the raw line lands in the Log. |
| 188 | gap-low | Without the whitespace fold, an edit with a line break or leading space (`"[[Beta]] moved\n project"`) no longer matches the `[[Project]]` lead: project stays, and what becomes `[Beta] moved project`. | Same new test: that edit gives `- [[Beta]] moved project (...) ^b2`. |
| 195-196 | gap-high | An edit with no text (`""`, `"→ "`, `"[[X]] "`) approves `- [[Alpha]]  (source) ^id`: the draft's text is replaced by nothing in the Daily (data loss) instead of approving the draft as written. | Same new test: edit `"→ "` approves the draft unchanged. |
| 198-199 | gap-low | A non-personal account editing a line that already carries an account tag writes a double tag `(auto:x, tuncarp, tuncarp)`, a line the pending/Log pattern no longer reads. | Same new test, `account="tuncarp"`, an already tagged draft edited: one tag. |
| 207-208 | gap-low | `_untagged` on the unparseable draft raises AttributeError after the Daily was written and the state marked: the verdict is never recorded and the caller gets an exception for a write that happened. | Same new test as 185 (approve the unparseable line). |
| 258-260 | gap-low | An id whose pending lines are gone by the time the lock is held (another resolver got there between `list_pending` and the lock, or the id named twice: `pending approve a1 a1`) raises IndexError instead of being reported unknown. Concurrent writers, but nothing is lost: the crash is before that Daily's write. | Same new test: `approve=["a1", "a1"]` → `report.unknown == ["a1"]`. |
| 274 | gap-low | `report.paths` drives the server's search-index update and the `auto_commit` commit of the resolved Daily: without it the review is neither indexed nor committed. | Same new test: `report.paths == [DAILY]`. |
| 303 | gap-low | Bad arguments still exit 2 but print nothing. `test_cli_approve_all_list_days_and_usage` checks only the code. | That test: `run("list", "two") == (2, pending._USAGE + "\n")`. |
| 312-314 | gap-low | A vault without a note interface: `list_pending(..., None, ...)` raises AttributeError instead of the `pending is off` message and exit 1. | `test_pending.py::test_cli`: before `_manifest(vault)`, `pending list` exits 1 printing `pending is off: ...`. |
| 318 | gap-low | `pending list` falls through to the approve branch: `list` prints `Nothing to do.` after the list, `list 1` adds `⚠️ No pending line with id: 1`. Exit stays 0. | `test_cli`: `pending list` output equals `format_list(...)` plus newline. |

Tally: dead 0, gap-high 1 (195-196), gap-low 11, equivalent 0, caught 0.

## gap-high

- logline.py 420: `_remove_lock` deadline (Windows, concurrent writers: NameError and a lock left behind).
- logline.py 424: `_remove_lock` return after a successful unlink (a second unlink can delete the next holder's lock).
- pending.py 195-196: an empty edit approves an empty line, losing the draft's text.
