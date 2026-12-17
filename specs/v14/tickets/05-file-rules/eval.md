# 05 file-rules: eval

- **Claude-runs:** the exact rule list for the test lock on a POSIX and a Windows host, one personal and two other accounts; none names the account's own folder.
- **Claude-runs:** from version 2's record: the new rules appear once, a second run changes no byte, hand-written rules survive, dropping an account from the lock drops its rules.
- **Claude-runs, real Claude Code (`claude -p` with the generated settings, a temp tree):** `Read`, `Grep` and `Glob` on a planted transcript of another account are refused; a worktree of a personal repo too, while one of a work repo opens; an image in the attachments folder and a skill in the other account's folder open. Without the new rules the transcript is read.
- **Claude-runs:** a Windows CI run of the first two.

Done when pasted on the board and the suite, ruff and mypy are clean.
