# 05 doctor-brief

**Goal:** a session's start-of-session context says, in one line, what doctor last found broken on this machine for this account. It reads 02's cached result and never runs doctor.

## Behaviour

- **The file.** A read helper in `doctor.py` (`doctor.read_cached(vault, host, account)`, beside 02's writer) returns the parsed document or a reason it can't. Each session reads only its own account's file:
  - the **scoped** SessionStart (`scope_brief`) reads `<vault>/.erudition/doctor/<host key>/<scope>.json`
  - the **personal** SessionStart adds its line where its status lines are built (`_session_lines` in `hooks.py`), from `personal.json`
- **Validation.** A scoped hook prints only fixed strings (v6), so the IDs and statuses from the file must be known values before they are shown:
  - every `id` must be in `doctor.CHECK_IDS`
  - every `status` must be one of `ok`, `warn`, `fail`, `info`
  - `schema` must be 1, and the required keys must be present

  Anything else makes the whole file `unreadable`.
- **Age.**
  - It is `now_utc - generated_at`, in whole days, rounded down.
  - 0 days is `today`, 1 day is `1d ago`, otherwise `<n>d ago`.
  - Over 7 days adds `, stale`.
- **The line.** `<scope part>` is ` --scope <account>` for a scoped session and empty for personal; the personal line drops "from the personal account".
  - **All `ok`/`info`, not stale:** no line.
  - **Any `warn`/`fail`:** `doctor (<age>): ❌ <id>, ❌ <id>, ⚠️ <id> → run erudition doctor<scope part> from the personal account`.
    - fails first, then warns, each in record order
    - an ID repeated across records (several `subject`s) is shown once
    - at most 3 IDs, then `+N more`
  - **All ok but stale:** `doctor (<n>d ago, stale): no problems then → rerun erudition doctor<scope part> from the personal account`.
  - **Missing file:** `doctor: no result on this host yet → run erudition doctor<scope part> from the personal account`.
  - **Unreadable:** `doctor: last result unreadable → rerun erudition doctor<scope part> from the personal account`.
- **Never shown:** a record's `detail` or `fix`, the vault path, or any other account's file. The scope's own `deny` details name denied repos.
- **Size and placement.**
  - The line is at most 200 bytes. Longer means fewer IDs, then `+N more`.
  - In `scope_brief` it goes right after the header line.
  - The fixed section caps are adjusted so that header + doctor line + every capped section still fits in `BRIEF_LIMIT`. Gotchas keeps the v6 guarantee that it always survives, and so does the doctor line. Rerun and extend the existing worst-case brief test.
- Fails open: any error reading or formatting gives no line and one fixed stderr string, never a failed hook.

## Files

**May touch:** `erudition/hooks.py` (`scope_brief`, `_session_lines`, the cap constants), `erudition/doctor.py` (only the `read_cached` helper), `tests/test_hooks_scope.py`, `tests/test_hooks.py`, a new `tests/test_doctor_brief.py`.
**Must not touch:** doctor's checks or record format (02), `erudition/access_cli.py`, `erudition/bootstrap.py`, the content of the brief's other sections.

**Depends on:** 02 (the cache file, schema and `CHECK_IDS`).
