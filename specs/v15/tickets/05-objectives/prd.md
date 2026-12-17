# 05 objectives

Read and change one objective of a project or area note. New module `erudition/objectives.py`; no HTTP.

## Behaviour

1. `read(vault, rel, view=None) -> {"sections": [{"name": str|None, "items": [{"line", "text", "done", "depth"}]}], "writable": bool}`. The items under `## Objectives`, grouped by its `###` headings (`Now`, `Later`, others as written); items before the first heading have name None. `line` is the exact line, the key for a change. `text` is without the checkbox and the `✅` stamp.
2. `change(config, rel, request, view=None, today=None) -> {"state": "done"|"changed"|"refused"|"busy", "warnings": [str], ...read()}` with `request` one of:
   - `{"do":"tick","line"}`: `[x]` and ` ✅ yyyy-MM-dd`; `{"do":"untick","line"}`: `[ ]`, the stamp removed
   - `{"do":"reword","line","text"}`: the text between the checkbox and the stamp
   - `{"do":"add","section","text"}`: a `- [ ]` line at the end of that section; the section (and `## Objectives`) is made when missing
   - `{"do":"move","line","section"}`: the item and its deeper-indented lines go to the end of the other section
3. `changed`: no line equals `line` exactly, or more than one does. Nothing is written. The answer carries the current items.
4. The write keeps everything else byte for byte: newlines (CRLF), final newline, other sections, unusual bullets. It takes the vault's writer lock like every other writer, re-reads under it, writes atomically, then updates the search index and commits when `auto_commit` is on, as `server._write_vault_file` does. `touched_by` provenance follows `server._provenance` for a non-personal account; move shared code out of `server.py` only if it stays byte-identical in behaviour, and it then takes the vault as an argument. Never import `erudition.server`: it resolves its own vault at import and exits without one. A failed commit or index update is a line in `warnings`.
5. `view`: reading needs `read`, changing needs `write`; a note it may not read raises `objectives.NoNote`, the same text as for a missing one; a readable one without `write` is `refused`.
6. Text is one line: newlines become spaces; empty text is `refused`. A text can't end up as another heading, list or checkbox.

## Files

**May touch:** `erudition/objectives.py` (new), `tests/test_objectives.py` (new), `erudition/server.py` only to move helpers it shares (then `erudition/notewrite.py`, new, may hold them).
**Must not touch:** the MCP tools' docstrings and answers; `render.py`, `home.py`, `ui.py`.
