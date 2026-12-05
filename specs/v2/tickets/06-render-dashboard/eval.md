# 06 Render Dashboard.md: eval

- [ ] Row values on fixture notes (Next, Open, Done30 window edges, Milestones, Blocked, Last, Log7d).
- [ ] Ordering: blocked, stale, by activity, parked last; parked never stale.
- [ ] Board parse: newest version only; done variants (`done (…)`) counted as done.
- [ ] `repo:` name / URL / missing folder.
- [ ] Hot spots from a temp git repo; cache reused the same day, refreshed the next.
- [ ] Stop: no changed `.md` → no write, < 200 ms; a changed note → re-render.
- [ ] Git missing or a repo erroring → `–` cells, no crash.

**Done when** every box passes on the CI matrix.
