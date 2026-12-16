# 04 home-data

One function returns everything the page shows. No HTTP, no HTML.

## Behaviour

1. `erudition/home.py`: `build(config, now, seen) -> dict`, JSON-ready:

   ```
   {"schema": 1, "generated_at", "host", "erudition",
    "needs_you": Panel, "activity": Panel, "health": Panel, "access": Panel, "projects": Panel}
   Panel = {"state": "ok" | "off" | "error", "message": str | null, "fix": str | null, ...data}
   ```
2. Each panel is built on its own. An exception in one gives that panel `error` with the exception's message; the others are unaffected. `off` means the vault doesn't set the part up, and `message` says which setting does.
3. One vault scan per call. Lint counts come from the last lint run and carry its age (the state file's mtime).
4. **activity:** Log lines of the last 14 days through `logline.read_log_lines`, parsed by a new public `logline.parse_line(line) -> ParsedLine | None` (`project, what, outcome, source, account, id`; `pending.py` uses it too, with its behaviour unchanged).
   - Data: `days: [{date, projects: [{name, note, lines: [{key, what, outcome, source, account, new}], commits}]}]`, newest first, and `new_count`.
   - It holds every day from the previous visit's date to today, plus any older day with a new line, so a day with only commits still shows. If that is empty, the latest day that has lines.
   - `auto:git` lines add to `commits` (the number in "N commits", 1 for "1 commit") and are never `new`.
   - Daily notes of the window that can't be read are named in the panel's `message`.
   - A line that doesn't parse is listed with its raw text as `what`.
   - `outcome` is split at the first ` → `, as `pending._edited` does.
5. **new** (D8): `seen` is a store in `.erudition/ui-seen.json`: `{"schema": 1, "baseline": {key: date}, "shown": {key: date}, "visit": date, "previous_visit": date, "last_build": ts}`.
   - Only a build moves `last_build`; a ping doesn't. A build over 30 minutes after `last_build` starts a new visit: `baseline = shown`, `previous_visit = visit`, `visit` = today.
   - A line is new when its key isn't in `baseline`. Every line of the window then joins `shown`, also one behind "Show all": the panel's count of new lines already told the user.
   - The key is the `^id`, else a hash of the date and the line. Entries whose date is over 14 days old are dropped by that date, never because a Daily couldn't be read.
   - With no store, nothing is new.
6. **needs_you:** `items: [{kind, title, detail, note, command, ...}]` in this order:
   - `check`: a failed check on this machine (detail and fix from the local cache) or on another one (the check ID, command `erudition doctor`, "run it on <host>");
   - `access`: `access.approval_line` disagrees; detail is `diff_lines(lock, live)`; command `erudition access approve`;
   - `blocked`: a project note with a non-empty `blocked:`;
   - `machine`: health state `silent` or `never`;
   - `draft`: every pending line of the last 60 days (the window `resolve_pending` uses), oldest first, with `id, date, project, what, outcome, account, line`.

   If one source fails, the other kinds stay and an item of kind `error` names the one that failed.
7. **health:** `machines` (03's `read_all`), `doctor_age_hours`, `lint: {errors, warnings, age_hours}` from `lint.read_state`, `pin`, `installed`.
8. **access:** `in_force` from the approved lock: per account, its zones with their allowed actions; personal reads "everything". `pending_lines` from `diff_lines`. A vault with no access table and no lock: `off`, "one account, nothing to show".
9. **projects** (first to cut, D2): from `render.build_model`: `name, note, status, blocked, next (open objectives from open_tasks, at most 3), open_count, board`. Active ones first.
10. `note` is the absolute path of the note.

## Non-goals

Caching between calls. Writing anything except the seen store. Calling `render_dashboard` or `lint.stop_check`, which write.

## Data, state, persistence

The seen store is per machine, atomic, under a file lock. If it can't be read or written: nothing is new, and the page still loads.

## UI states

Every panel state is data here; 06 draws them.

## Edge cases

- A vault with no manifest: health is `off` (doctor doesn't check such a vault).
- No note interface: activity and projects `off`; needs_you without drafts and blocked projects; health and access still work.
- A manifest that can't be read: every panel that needs it is `error` with the manifest error's text.
- A session line rewritten under the same `^id`: not new again.
- Duplicate `^id` copies from a union merge: one draft, one line.
- A lock problem (missing, unreadable, hash mismatch, newer schema): an `access` item naming the problem, and the access panel `error`.
- A build across midnight: `now` is passed in once.

## Files

**May touch:** `erudition/home.py` (new), `erudition/logline.py` (`parse_line`), `erudition/pending.py` (use it), `tests/test_home.py`, `tests/ui_world.py` (new: a temp vault with every case, shared with 05–07).

**Must not touch:** `render.py`, `lint.py`, `access.py`, `server.py`.

## Depends on

03.
