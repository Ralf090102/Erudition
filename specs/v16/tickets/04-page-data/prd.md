# 04 page-data

`Threads._context` gives the page everything 02 and 03 found, with names an account may not see hidden.

## Behaviour

1. **`context` JSON** gains: `split.parts[].items` (02); `messages: {"items": [...], "steps": [...]}` (03; at most 120 steps, chosen as `_thinned` does with the 20 largest by growth always kept; each step carries its 5 largest items only); `top: [...]` the 10 largest items across groups and levels, each with its group; `repeats`; `never_used`; `key` is not data (the page writes it). Every item keeps `source`.
2. **Folding (D4)** is the page's job; the data is complete, cut only at 500 items per list with `more: N`.
3. **Access (D7).** The filter applies to every item wherever it appears: split parts (also in `/api/split`, which today returns `split.as_json()` raw), `messages.items`, each step's items, `top`, `repeats`, `never_used`. Every item name that resolves to a path in the vault goes through the view: one it may not read is named "a vault note", `kind` kept, tokens kept. This applies to `file`, `note` and `tool` items (a tool's target) and to memory file paths. A path outside the vault shows as it is (it belongs to the thread's own account, the only one a scoped page sees). A target that isn't a path (a Grep pattern, a Bash command) is dropped for a scoped view, which shows the tool's name only. The personal page (view None) shows everything.
4. **Canary.** `test_canary.FAKE_CLAUDE` answers T5's command with a `/context` text whose later tables name planted personal markers (a memory file path and a skill named after a personal note), and the canary transcripts gain refused reads of personal notes. The sweep checks `/api/thread` and `/api/split` for both accounts: 0 forbidden markers in a scoped page, every one in the personal page. A new `PAGE_FILTERS` entry, "item names", turns the sweep red when the name filter is removed.
5. **No new route.** `/api/split` and `/api/thread` keep their URLs; `tests/fixtures/page/*.json` are regenerated and reviewed by hand.

## Edge cases

A split cached before items existed; messages with no split yet (items still shown, setup unnamed); a vault path written with backslashes or another Unicode spelling; a symlinked vault.

## Files

**May touch:** `erudition/threadpage.py`, `tests/test_threadpage*.py`, `tests/test_canary.py` (the fake `claude` only), `tests/test_canary_v6.py`, `tests/page_world.py`, `tests/fixtures/page/`.
**Must not touch:** `erudition/sessions.py` (read only), `erudition/ui_static/`.
