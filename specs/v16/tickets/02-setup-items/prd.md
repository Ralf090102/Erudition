# 02 setup-items

The setup parts gain the items `/context` already prints. `erudition/sessions.py` only.

## Behaviour

1. **Shape.** A part may carry `items: [{"name", "tokens", "source", "kind"?, "key"?, "items"?}]` (D6's three keys plus optional ones). `source` is `exact`, `reported` or `estimate`. `key` is the item's spelling in Claude Code's settings (01 fact 6), set on servers and skills; 06 and 07 use it, never `name`. A part without items is valid. `Split.as_json()` includes `items` only where present, so old cached splits still load.
2. **Parsing (Claude adapter).** After the category table, parse `### MCP Tools`, `### Memory Files` and `### Skills` (headings and columns as 01 recorded). MCP tools are grouped by server: the `MCP tools` part's items are servers, each with its tools as items. `Memory files` items are files (name: path, `kind`: the Type column). `Skills` items are skills (`kind`: the Source column). All `source: reported`. `~` numbers parse like plain ones. Deferred tools stay out, as in v15.
3. **Unknown or broken tables.** An unknown later table is ignored. A later table that doesn't parse leaves its part without items and keeps the rest of the split (unlike the category table, whose failure still gives None). A table whose items sum to more than its part's total keeps them; the page shows the part's total.
4. **Provider protocol.** `Provider` gains optional `steps(record) -> list[Step] | None` (used by 03), default None. Nothing outside `ClaudeCode` names a `/context` heading.
5. **Cache.** The split cache keeps items (`kept_split` stops rebuilding parts from name, group and tokens only). A cache file without items is stale, so the first page after the upgrade asks again.

## Edge cases

A session with no MCP server, no memory file or no skill (per 01: absent or empty table); a server name with `__` in it; a memory file path with `|` escaped; Windows paths; a skill listed twice by two sources.

## Files

**May touch:** `erudition/sessions.py`, `tests/test_sessions.py`, `tests/fixtures/` (new, made-up names).
**Must not touch:** anything else.
