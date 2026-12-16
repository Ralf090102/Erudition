# 02 memory-mirror

Today the Stop hook makes the session's Claude memory folder an exact copy of the vault's `Memory/`. In a repo where Claude Code saved its own memories it deletes them and overwrites `MEMORY.md`. Reproduced on 0.12.0, 2026-12-16: `ERUDITION_VAULT_PATH` set, a Stop in another repo.

## Behaviour

**Where it copies.** The Stop hook checks these in order and takes the first that holds:

| Case | Source | Target |
|---|---|---|
| `local_memory_dir` is configured | the configured vault (`configured_vault_path()`) | that folder, from every session, as today |
| the session's project folder (`$CLAUDE_PROJECT_DIR`, else the hook input's `cwd`) is the configured vault or inside it | the configured vault | `memory` beside the transcript |
| the project folder itself holds the manifest or `.obsidian/` | that folder | `memory` beside the transcript |
| `memory_mirror = "everywhere"` in the config file, or `ERUDITION_MEMORY_MIRROR=everywhere` | the configured vault | `memory` beside the transcript |

Otherwise nothing is copied and nothing is said. The source is never the project folder just because no env var is set: today a repo with its own `Memory/` folder replaces the vault's copy that way. `memory_mirror` defaults to `"vault"`; any other value raises `EruditionConfigError` naming the two. This ends the "sync refused: <repo>/Memory missing" line shown on every turn in repos that aren't vaults. When a case holds and the source's memory folder is missing, the refusal stays as today. When the target resolves to the source folder, nothing is done.

The refusal for a non-personal Claude config folder (`_mirror_refusal`) stays and runs first. The `sync_memory` tool keeps its destination and gets the copying rules below.

**How it copies.** `mirror` holds one `file_lock` per target and keeps a record in the target, `.erudition-mirror.json`: `{"schema": 1, "files": {"<relative path>": "<sha256 of the bytes written>"}, "index_block": "<sha256>", "kept": [...]}`.

With no record yet (an upgrade, or a first run), a target file counts as Erudition's when its content is in the vault's git history: `git hash-object --path=<memory path> <file>`, then `git cat-file -e`, through `git_utils`. Such a file is recorded as it is, then the table applies. So copies made by older versions keep syncing, also when the vault changed or dropped the memory since. A vault without git skips this step.

| Target file | Action |
|---|---|
| doesn't exist | write it, record it |
| same bytes as the source | record it |
| its hash is the recorded one | overwrite, record |
| anything else | leave it, add it to `kept` |
| recorded, source gone, hash still the recorded one | delete it, drop the record |
| recorded, source gone, hash differs | leave it, drop the record |
| not recorded, no source | leave it |

**The index, `MEMORY.md`,** is never copied whole. The vault's lines sit between `<!-- erudition:start -->` and `<!-- erudition:end -->`; everything outside is kept byte for byte.

- Replacing the block: when its hash isn't `index_block`, someone edited it (Claude adds its own pointers there). Lines in it that are in neither the vault's index nor the vault's git history of the index move to just below the end marker. Then the block is replaced.
- First time only (no `index_block` in the record): pointer lines (`- [..](..)`) outside the block that equal a line of the vault's index, now or in its git history, are dropped, because older versions copied them. Blank lines, headings and every other line stay.
- With no vault index, the block is removed.
- The file is read again just before the rename; if it changed, the merge starts over once.

**What it says.** `sync_memory` reports files written, deleted and kept. The Stop hook names kept files only when the set differs from the recorded `kept`, so the same file is never reported on every turn.

## Non-goals

- Copying anything from Claude's folder into the vault.
- Restoring memories already deleted.

## Data, state, persistence

The record is written atomically and last. A crash before it leaves files that match the source, which the next run adopts. An unreadable record or an unknown schema is treated as empty: nothing is deleted, and files that differ are kept.

## UI states

n/a: a hook and an MCP tool.

## Edge cases

- Claude edits a copied file: it is kept from then on and reported once.
- Only a start or only an end marker in `MEMORY.md`: leave the file alone, report it as kept.
- CRLF in the target's `MEMORY.md`: kept outside the block; the block uses the file's newline.
- A symlink in the target folder: never followed for a write or a delete; treated as "anything else".
- A record entry with an absolute path or `..`: ignored.
- Two Stops at once: the lock serialises them. One that can't get it within 10 s copies nothing and says so.
- A file kept on an upgrade because git doesn't know it is named with the way out: delete it and it is copied again.
- Links: the target folder itself may be a symlink; only links inside it are left alone.

## Files

**May touch:** `erudition/memory_sync.py`, `erudition/hooks.py` (`_sync_vault_memory` and its caller), `erudition/config.py`, `erudition/server.py` (`sync_memory` only), `erudition/git_utils.py` (one helper), `erudition.example.toml` (its `local_memory_dir` comment is wrong today), `tests/test_memory_mirror.py` (new), existing tests that assert the old deletion (`test_hooks.py`, `test_portable_hooks.py`, `test_server.py`, `test_hooks_scope.py`, `test_server_scope.py`, `test_canary.py`, `test_canary_v6.py`, `test_model_concurrency.py`).

**Must not touch:** `_mirror_refusal`'s rules, `README.md` (08).

## Depends on

Nothing.
