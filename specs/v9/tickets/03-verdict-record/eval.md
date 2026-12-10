# 03 verdict-record: eval

All Claude-runs, through `pending.resolve_pending` and `erudition digest --stats` on a temp vault.

- Approve, edit and discard each leave exactly one record with the fields in `prd.md` (edit: `verdict: edited`, `final` holds the edited line; discard: `final` null).
- An approve with an edit identical to the draft records `approved`.
- Two union-merged copies of one id resolved together leave one record. The same id then put back into `## Log (pending)` (as a union merge would) and resolved again adds none; this test fails with the dedupe removed.
- A scoped approve with unchanged text records `approved`, not `edited`.
- A record write that raises `OSError` leaves the Daily resolved and the report says the verdict wasn't recorded.
- `--stats` on a fixture file of known records prints the expected counts, rates and per-project lines; `--days 1` leaves out an older record; a missing file prints `no verdicts recorded yet`; a malformed line is skipped and reported; a vault with automation off still prints stats; a non-personal account is refused.
- Each test fails on a broken variant once (record on discard dropped, dedupe removed).
- Full suite, ruff, mypy clean.

Done when every check passes.
