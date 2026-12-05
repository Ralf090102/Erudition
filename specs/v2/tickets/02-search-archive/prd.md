# 02 Search skips the archive

## Behaviour
`search_notes(query, folder="", include_archive=False)`: results under the interface's `archive` folder are dropped unless `include_archive=True` or `folder` itself points inside the archive. Applies to both the FTS path and the linear-scan fallback. The index still holds archive files; filtering happens at query time. No interface, or no `archive` set → no filtering.

## Non-goals
Excluding the archive from `list_notes` or `read_note`; dropping it from the index.

## Files
May touch: `erudition/server.py`, `erudition/search_index.py`, their tests.
Must not touch: the index schema.
