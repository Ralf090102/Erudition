# 06 settings: eval

- **Claude-runs:** each change on a file with other keys leaves them byte-equal; change then undo leaves the file's meaning as before and no empty key; a change, then `bootstrap._merge` with a real fragment, keeps the change; undo restores the file's meaning; a second identical change writes nothing.
- **Claude-runs:** a write by another process before the compare is seen and retried (forced in the test); killed at each step, the file is either before or after, never half. A write landing between the last compare and the rename is lost; the PRD says so and no check claims otherwise.
- **Claude-runs:** protected item, a `bootstrap` deny rule, invalid JSON, a symlink: each refused, nothing written; each guard broken once turns a test red.
- **Claude-runs, real:** with a throwaway `CLAUDE_CONFIG_DIR` copied from the work account's, `set_server(…, "off")` then T5's `/context` on a new session under it: the server's tools are gone; `undo` then a new thread: they are back. Same for a skill.

Done when all pass and the full suite is green.
