# 06 memories

List, correct and delete what agents remember, with an undo. New module `erudition/memories.py`; no HTTP.

## Behaviour

0. The interface: `Memories(config, config_dirs: {account: Path}, view=None)` with the methods below. An id the viewer can't have raises `memories.NoMemory`, one fixed text. Results carry `warnings: [str]` (a failed commit or index update). Never import `erudition.server`: it resolves its own vault at import and exits without one.
1. `places()`: the vault's memory folder, and each `<config_dir>/projects/<slug>/memory/` that holds markdown.
2. `listing() -> [{"id","account","where","title","description","type","text","modified","writable","version"}]`, title order. `where` is "vault" or the project's readable name. `id` is stable and holds no absolute path. `version` is a digest of the bytes. Left out: the index `MEMORY.md`; in a project's folder, the copies Erudition mirrors there (`.erudition-mirror.json` with a matching digest), since they are the vault's; folders, non-markdown, links.
   The readable name of a project comes from its transcripts' `cwd` when there is one, else the slug.
3. `change(id, version, text)` and `delete(id, version)` → `{"state": "done"|"changed"|"refused"|"busy", "undo"?: id}`. A wrong `version` gives `changed` and writes nothing. `change` takes the whole file's text and refuses an empty one or broken frontmatter (a file that had frontmatter must keep a readable `name`/`description`).
4. `delete` moves the file to `<vault>/.erudition/memory-trash/` with a small record (id, place, time, the index lines removed) and takes the lines that link to it out of that folder's `MEMORY.md`. In the vault it goes under the writer lock, updates the search index, and commits when `auto_commit` is on. In a project's folder the marked block Erudition writes in `MEMORY.md` is left alone.
5. A trash record is untrusted: a shell can write one. Its place must be one of today's `places()`, its file name a plain `.md` name below it, and the viewer must be allowed to change that place now; else it is an unknown id. `undo_id` is matched against the folder's listing, never joined into a path.
   `undo(undo_id)`: puts the file and its index lines back, unless a file is there again (`changed`). `purge()` drops entries over 30 days; `listing` calls it. `trash() -> [{"undo","title","where","deleted"}]`.
6. A crash between any two steps loses nothing: the copy in the trash exists before the original goes; running the action again finishes it.
7. **Accounts.** Personal: everything. For a `view`: vault memories it may `read`, always `writable: false`, where change, delete and undo are `refused` (D7; the memory tools are personal-only today); outside the vault only its own account's folders, writable. An id it may not see is answered like one that doesn't exist. Trash entries follow the same rule.
8. An agent may write the same file at the same time: the digest is checked again right before the replace.

## Files

**May touch:** `erudition/memories.py` (new), `tests/test_memories.py` (new).
**Must not touch:** anything else. If a helper in `server.py` is needed, import or copy its few lines and say so: 05 may be moving it.
