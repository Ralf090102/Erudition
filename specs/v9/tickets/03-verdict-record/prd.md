# 03 verdict-record (backlog T2)

## Behaviour

1. When `pending.resolve_pending` approves, edits or discards a draft and the Daily is written, it appends one JSON line per resolved id to `.erudition/verdicts.jsonl`: `{"id", "project", "draft", "final", "verdict", "date", "resolved_at"}`, where `draft` is the pending line as it was, `final` is the line written to `## Log` (null for a discard), `verdict` is `approved`, `edited` (approved with an edit whose final line differs from the draft once both lines have any account tag removed, so a scoped approve with unchanged text is `approved`) or `discarded`, `date` is the Daily's date and `resolved_at` an ISO timestamp.
2. One record per id: when several union-merged copies of an id resolve together, one record is written. An id that already has a record in the file is not recorded again, so a pending line with that id that reappears (a union merge from another machine) and is resolved again adds none.
3. A failure to write the record never fails the resolve: the Daily change stands, and the report gains one line saying the verdict wasn't recorded.
4. `erudition digest --stats [--days N]` (default 30) is dispatched first in `digest.run`, before the `--session`/`--backfill` usage check and before automation or interface gates; it needs only the vault path. Under a non-personal account (the same test as `cli.personal_only_refusal`) it refuses with the personal-only message, since records name personal projects. It reads the file and prints counts and rates over records whose `resolved_at` is within N days: total, approved, edited, discarded, discard rate, edit rate, and the same per project. An empty or missing file prints `no verdicts recorded yet`. A malformed line is skipped and counted in a final `skipped N unreadable lines` line.

## Non-goals

Syncing records between machines (`.erudition/` is per machine); recording hand-written Log lines; any change to how drafts are made.

## Data and state

`.erudition/verdicts.jsonl`, append-only, derived, untracked. Appended under the vault lock `resolve_pending` already holds.

## Edge cases

- Scoped accounts (the MCP `resolve_pending` from a work account): records are written the same way; the record holds only the line text already visible to that account. Reading them back (`--stats`) is personal-only.
- An id resolved as unknown: no record.
- A Daily write that fails: no record for its ids.

## May touch

`erudition/pending.py`, a new `erudition/verdicts.py`, `erudition/digest.py` (only the `--stats` argument and its dispatch), `tests/test_pending.py`, a new `tests/test_verdicts.py`.

## Must not touch

`erudition/gitsource.py` (02), `README.md` (04), MCP tool docstrings.

## Depends on

Nothing.
