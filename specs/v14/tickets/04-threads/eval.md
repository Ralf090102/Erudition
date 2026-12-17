# 04 threads: eval

The fixtures stand in for T3 Code's real answers; the live checks below are what show the shape is right.

- **Claude-runs, a table over the hook's real command:** {own, personal, second company, unknown instance} × {work project, shared project, personal project, unknown project} × {messages, activity}. Each cell names the exact items left. Only own-account cells hold tool output. Let everything through: every closed cell fails.
- **Claude-runs:** search with one match per project kind: snippets only on the open ones, every title kept.
- **Claude-runs:** fail closed: no settings file, a broken one, a renamed field, a list where a dict was, an unapproved lock, an exception raised inside. Each gives the fixed note and none of the marker text.
- **Claude-runs:** session-start with a stub `t3`: writes the map once, isn't run again for a known thread, and a missing, slow or failing `t3` leaves the session starting normally within its time limit.
- **Claude-runs:** wait, queue and pending-request answers for an own, an open, a closed and an unknown thread, with a stub `t3`. A thread run by two instances gives conversation only. A worktree session maps its project to the main checkout. An error answer passes unchanged. An oversized answer's saved file comes out filtered, and empty when it can't be parsed.
- **Claude-runs:** `bootstrap --scope` twice on a temp home: the hook is there once, its matcher names all six tools; the personal account's settings don't get it.
- **Claude-runs, live:** a real `t3_thread_read` answer about this thread (activity view, kept in the temp folder only) is piped through the hook twice: as this account it comes out unchanged; as a second test account whose lock may read the project, every tool item is gone and the conversation stays.
- **Claude-runs:** a toy MCP server named `t3-code` serves the fixtures to a real `claude -p` session under 01's isolation flags: the model's transcript holds the open marker and no closed one. Without the hook it holds both.
- **User-checks (in 09, before the release):** two personal threads made for it, one in a shared project and one in a personal one, each with a made-up word in a reply and another in a tool's output.

Done when pasted on the board and the suite, ruff and mypy are clean.
