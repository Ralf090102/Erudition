# 02 setup-items: eval

- **Claude-runs:** a fixture `/context` text shaped exactly like 01's real output (made-up names) gives a split written by hand, with servers, tools, memory files and skills as items.
- **Claude-runs, real:** T5 on a real session of this account: every row of each later table appears once as an item with the same tokens; the category parts are unchanged from 0.16.0's parse of the same text.
- **Claude-runs:** each later table broken on its own leaves the rest; the category table broken still gives None.
- **Claude-runs:** a v15 cache file without items counts as stale and is asked again; a toy provider with no items works through `split_for`.
- **Claude-runs:** breaking the server grouping, the `~` parse or the deferred filter turns a test red.

Done when all pass and the full suite is green.
