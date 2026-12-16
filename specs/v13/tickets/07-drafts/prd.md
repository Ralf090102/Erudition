# 07 drafts

Approve, edit or discard a draft from the page.

## Behaviour

1. Each draft has Approve, Edit and Discard.
2. **Edit** turns the text into two fields, what and outcome, with Save and approve, and Cancel. The project isn't editable here. An empty "what" can't be saved.
3. A checkbox per draft. With one or more ticked, a bar shows "3 selected: Approve, Discard". There is no select-all.
4. An action takes the draft off the list at once and shows "Approved. Undo" for 6 s. Only then is it sent. Undo puts it back unchanged. Leaving the page sends what is waiting (`fetch` with `keepalive`), before the bye.
5. `POST /api/drafts {"approve": [id], "discard": [id], "edits": {id: "what → outcome"}, "expected": {id: line}}` returns `{"approved": [], "discarded": [], "changed": [], "gone": [], "failed": [{id, reason}]}`.
6. `pending.resolve_pending` gains `expected: dict[str, str] | None = None`. Under the vault lock, an id whose current line differs from the expected one is left alone and reported in `report.changed`. Without the argument nothing changes for the MCP tool and the CLI. `ResolveReport` also gains `failed: dict[id, reason]`, filled where `unreadable` is.
7. After a write, with `auto_commit` on, each changed Daily is committed as the MCP tool does (`commit_write`, action `review`). The search index heals itself on the next search.
8. The page reloads its data after each answer.

## Non-goals

Select-all, changing a draft's project, undoing after the 6 s, editing approved Log lines, keyboard shortcuts.

## Data, state, persistence

Through `resolve_pending` only, so verdicts and digest state are recorded as for any review.

## UI states

- **Sending:** the undo notice reads "Saving…".
- **Changed meanwhile:** the draft returns with its new text and "This draft changed. Read it again."
- **Gone:** "Already handled elsewhere."
- **Failed** (lock timeout, unreadable or unwritable note): the draft returns with the reason.
- **Server gone:** the draft returns, the bar of 06 shows, nothing is said to be saved.

## Edge cases

- Several actions inside 6 s: each has its own undo and its own time.
- The same draft resolved by an agent in between: "gone".
- A refresh while an action waits: the draft doesn't reappear.
- A draft of a non-personal account keeps its account tag after an edit.
- An edit holding a newline or ` ^id` text: cleaned as `resolve_pending` cleans it today.
- The server answers 400 and changes nothing for: `"all"` as an id; an id with no `expected` line; an edit whose "what" is empty (`resolve_pending` would approve the old text); an edit starting with `[[` (it would change the project).
- A Daily that can't be read makes `resolve_pending` call its ids unknown. The route checks `list_pending`'s errors first and reports those ids as `failed`, not "gone".
- The tab closes while the write waits for the vault lock: the server finishes the write before it exits (05).

## Files

**May touch:** `erudition/pending.py`, `erudition/ui.py` (the route), `erudition/ui_static/`, `scripts/ui_check.py`, `tests/test_pending.py`, `tests/test_ui_drafts.py` (new).

**Must not touch:** `server.py`, `digest.py`, `verdicts.py`.

## Depends on

06.
