# 06 memories: eval

- **Claude-runs:** a vault, a personal config folder and two accounts' folders with the same slugs: each viewer's list equals one written by hand.
- **Claude-runs:** change, delete, undo: bytes and index lines before and after are equal, CRLF too. Delete, then a new memory of the same name, then undo: `changed`, the new one stays.
- **Claude-runs:** kill the process after each step of `delete` and `undo` (a monkeypatched crash): no state has neither the file nor the trash copy; a second run ends right.
- **Claude-runs:** 31 days later by a set clock the entry is gone; 29 days later it isn't.
- **Claude-runs:** an account can't list, change, delete, undo or see in the trash another's memory; the answers equal those for an unknown id. Ids with `..`, absolute paths, drive letters, NUL: the same answer.
- **Claude-runs:** forged trash records naming `System/machines.toml`, `../x`, an absolute path and another account's folder: each is unknown, nothing is written.
- **Claude-runs:** after a vault memory is deleted, the mirror's next run removes its copy and doesn't bring it back; after undo it returns.
- **Claude-runs:** each access check broken in turn turns a test red.
