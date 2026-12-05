# 06 Render Dashboard.md: eval

- [x] Row values on fixture notes (Next, Open, Done30 window edges, Milestones, Blocked, Last, Log7d).
- [x] Ordering: blocked, stale, by activity, parked last; parked never stale.
- [x] Board parse: newest version only; done variants (`done (…)`) counted as done.
- [x] `repo:` name / URL / missing folder.
- [x] Hot spots from a temp git repo; cache reused the same day, refreshed the next.
- [x] Stop: no changed `.md` → no write, < 200 ms; a changed note → re-render.
- [x] Git missing or a repo erroring → `–` cells, no crash.

**Done when** every box passes on the CI matrix.
