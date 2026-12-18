# 04 page-data: eval

- **Claude-runs:** the page fixtures for both accounts hold items, messages, top, repeats, never used; reviewed by hand against `page_world`.
- **Claude-runs:** canary sweep: 0 planted markers on the work page, all on the personal page; removing the name filter, or treating a backslashed path as outside the vault, turns it red.
- **Claude-runs:** the fake `claude` answers `/context` and the sweep's split is not null (asserted).
- **Claude-runs, real:** this thread's page data through the work account's own page: no vault path outside its areas in the JSON (grep against the account's view).

Done when all pass and the full suite is green.
