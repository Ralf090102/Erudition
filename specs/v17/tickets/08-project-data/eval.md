# 08 project-data: eval

- **Claude-runs:** tests first, on fixture vaults: each part present; each part absent; a decision line that doesn't parse; 60 decisions give 3 and 60; an objective matched to a thread only when the title contains its whole text (case and spacing aside), and never for an 11-character objective; a tick with a same-day Log line naming it appears once; activity merged in time order across three sources; 55 linked notes give 40 nodes and 15 more.
- **Claude-runs:** canary: a work project that links to a planted personal note and is linked from another: neither appears in nodes, edges, points, the link count, activity or decisions; asking for a personal project's path as the work account answers exactly as an unknown path does (byte-equal body). Each filter shown red once when removed.
- **Claude-runs:** on the real vault as the work account, `/api/project` for each project the account may read answers in under 300 ms warm, and the evidence gives counts only (no names).
- **Claude-runs:** the personal account path (view `None`) is tested on fixtures for the same document shape.

Done when the tests and the sweep pass and the real-vault timing holds.
