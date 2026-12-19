# 01 facts: eval

- **Claude-runs:** `specs/v17/evidence/facts.md` has nine numbered sections; each states the answer in its first line and pastes the command and output it rests on.
- **Claude-runs:** sections 1 and 2 were run against real T3 threads (thread ids in the evidence), not fixtures.
- **Claude-runs:** every vault path in the evidence file lies under a folder the work account's `scope_info()` lists (an allow-list check, so it cannot pass by not knowing what to look for), and section 3 gives counts and times only.
- **Claude-runs:** each of T4, T5, T8 (the 40-node cap and the link-build time) and T1's canvases is marked "holds" or "change to …" with the reason; a change is logged under Amendments before 05 or 08 starts.

Done when all nine have an answer a builder can act on without asking.
