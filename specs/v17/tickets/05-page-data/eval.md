# 05 page-data: eval

- **Claude-runs:** tests, written first: a session not bound to a T3 thread is never listed; a thread idle 1 h 59 min is listed and 2 h 01 min is not, and `idle_hours: 0` lists only working and waiting ones; order is by share full with an unknown share last; a thread with an open request and a fresh transcript is `waiting`; T3 Code not answering gives `waiting_known: false` and not `waiting`; the five group totals equal the v16 total on every fixture, and a parent equals its children on the fixture with deferred tools.
- **Claude-runs:** on this machine's real threads (three or more, one over 80 % if any exists), for each: the five groups sum to the split's total, and `frees` is within 15 % of what a real compaction freed on two throwaway threads, one never compacted before and one compacted once already (both measured, in the evidence).
- **Claude-runs:** D17: with no mark, items of the last 7 days count; after `POST /api/seen` the count is 0 and a memory saved after it makes it 1; a decision dated today counts; marks of two accounts are independent; a crash between temp file and rename leaves the old mark; a work account in the canary world counts no personal memory or decision (planted ones exist).
- **Claude-runs:** `/api/active` answers in under 300 ms warm with 12 planted threads and makes no call to the program or to T3 Code (asserted by spies); the 0.17 `/api/threads` shape is unchanged (the existing snapshot test passes untouched for that key).
- **Claude-runs:** the canary sweep with the new keys: planted personal note names, a planted personal thread title and a planted linked-machine thread never reach a work account through `/api/active`, `/api/thread` or `/api/home`; each new `PAGE_FILTERS` entry shown red once with its filter removed.
- **Claude-runs:** `/api/settings` refuses `idle_hours: 25`, `near_limit: 0` and an unknown key, each with the rule's text; old stored settings without the new keys load with the defaults.
- **Claude-runs:** Waiting with 48 planted drafts returns five and the total 48.
- **Claude-runs:** each example in `page-data.md` is produced by a test from a fixture, so the file can't drift from the code.

Done when the tests, the real-thread sums and the sweep pass.
