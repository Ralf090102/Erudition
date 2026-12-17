# 03 reader

A note as data the page can draw, and one search over notes, memories and Log lines. New module `erudition/reader.py`; no HTTP.

## Behaviour

1. `note(vault, rel, view=None) -> dict`. `view` is the account's `AccountView`, None for personal.
   ```
   {"path", "title", "folder", "modified": ISO, "properties": [[key, text]], "blocks": [node], "linked_from": [{"path","title"}], "cut": bool}
   ```
   A missing note, one outside the vault, one that isn't `.md` and one the view may not read all raise `NoNote` with the same text. `linked_from` holds only notes the view may read, at most 50, sorted by title.
2. **Nodes.** A node is a string or `[tag, attrs, kids]`. Tags: `h1`–`h6 p ul ol li blockquote pre code table thead tbody tr th td strong em del mark hr br a note image check gap`. Everything else becomes its text. Attributes: `a` `{"href"}` for `http`, `https`, `mailto` only (other schemes become text); `note` `{"path"}` for a link inside the vault, plus `"at"` for a heading; `image` `{"path","alt"}`; `check` `{"done": bool}` as a list item's first kid; `th`/`td` `{"align"}`; `pre` `{"lang"}`; `gap` `{"what"}` for what only Obsidian draws (a canvas embed, a `dataview`, `dataviewjs` or `mermaid` block, a plugin's code block), with its source text as kids. Raw HTML in a note is shown as text. Comments `%%…%%` are left out.
3. **Obsidian's syntax:** `[[Note]]`, `[[Note|text]]`, `[[Note#Heading]]`, `![[image.png]]`, `![[Note]]` (a link to it), `==mark==`, callouts (`> [!note] Title`, a blockquote whose first kid is a bold title), `#tags` as text, `✅ date` as text. Links resolve with `lint`'s resolver, for a `view` built from only the files it may read, backlinks too: a hidden note of the same name neither hides a readable one nor shows itself. A link to a note that is missing, or that the view may not read, is plain text: the same output for both. A relative markdown link (`[x](Other.md)`) and image work like the wiki forms.
4. `image(vault, rel, view=None) -> tuple[str, bytes]`: media type and bytes of `png jpg jpeg gif webp svg avif` files up to 20 MB in the vault, under the same rule as notes; else `NoNote`. An image in a folder the view has no grant on isn't served, even when a readable note embeds it.
5. `search(vault, view, interface, query, *, project=None, archive=False, extra=(), limit=40) -> dict`:
   `{"results": [{"kind": "note"|"memory"|"log", "path", "title", "where", "line": [[text, hit]], "date"?}], "more": bool}`.
   - It uses a second FTS table in the same database, `tokenize='unicode61'` with title and content columns, kept in step by `sync_index`, `update_file` and `rebuild_index`: today's table stores word stems, so `organiz*` finds nothing in it. `notes_fts` and the MCP answers stay as they are.
   - Words match from their start, case-insensitively, all of them in one note; the typed text is data, never FTS syntax. An empty query gives no results.
   - Title matches first, then by rank; a note appears once with its best line, up to 200 characters around the hit.
   - `kind: memory` for notes in the vault's memory folder, and for `extra`: tuples `(id, title, where, text)` searched the same way (memories outside the vault, wired by 07); `path` holds the id.
   - `kind: log`: Log lines of the last 365 days, newest first, for `view` only those of its projects. `path` is null when the view may not read the Daily; `where` is the project's name. Daily notes don't also appear as notes when a line of theirs matched as a Log line.
   - `project` narrows to that project's folder and its Log lines. `archive=False` leaves out the archive folder.
   - For a `view`, filtering happens before counting and cutting: nothing about hidden matches shows, `more` included.
6. Speed: on 2,000 notes a search answers within 300 ms once indexed, `note` within 200 ms including backlinks. Backlinks may use the search index or a cached scan.
7. `markdown-it-py` joins `pyproject.toml`'s dependencies with a floor and a major cap, and `uv.lock` if the repo tracks one.

## Edge cases

A note of 1 MB (cut at 400 KB of source, `cut: true`); broken frontmatter (shown as text); CRLF; nested lists with checkboxes; a table with wiki links that hold `\|`; a link with `../` out of the vault; a symlink out of the vault; two notes of one name; a file name with `#`, `%` or spaces; no note interface (search still works, no Log lines); FTS5 missing (fall back to a scan).

## Files

**May touch:** `erudition/reader.py` (new), `erudition/search_index.py`, `pyproject.toml`, `uv.lock`, `tests/test_reader.py` (new), `tests/test_search*.py`.
**Must not touch:** anything else in `erudition/`. The MCP tools' answers don't change.
