# 06 settings: eval

- **Claude-runs:** each change on a file with other keys leaves them byte-equal; change then undo on a repo with no file leaves no file and no `.claude/`; undo restores the file's meaning; a second identical change writes nothing.
- **Claude-runs:** a write by another process before the compare is seen and retried (forced in the test); killed at each step, the file is either before or after, never half. A write landing between the last compare and the rename is lost; the PRD says so and no check claims otherwise.
- **Claude-runs:** protected item, vault repo, another account's repo, invalid JSON: each refused, nothing written; each guard broken once turns a test red.
- **Claude-runs, real:** in a throwaway repo, `set_server(…, "off")` then T5's `/context` on a new thread there: the server's tools are gone; `undo` then a new thread: they are back. Same for a skill.

Done when all pass and the full suite is green.
