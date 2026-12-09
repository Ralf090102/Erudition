# 12 digest-logged-skip: eval

- **Claude-runs:** new tests fail before the change (paste): a session ending in `append_log_line` for its project → no draft, skip `logged in session`; a log followed by a user prompt, an Edit or a `git commit` → draft; a log for another project → draft; an errored log call → draft; a prompt that only mentions `append_log_line` → draft; a `logged` session resumed with new work → draft.
- **Claude-runs:** full suite, ruff, mypy.
- **User-checks:** the next code-repo session closed with `/eru-session-end` leaves no pending draft.

**Done when:** merged and in 0.7.2.
