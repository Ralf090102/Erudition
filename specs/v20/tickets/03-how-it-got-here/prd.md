# 03 how-it-got-here

A second view of a thread's context: turn by turn, each item with what brought it in (D4, D5, D6).

## What the user sees

1. The section "What fills it" gets a text button in its head, "How it got here", in the style of Story's "Show commands". It swaps the section's list for the turns; the head then reads "How it got here" and the button "What fills it". The choice is kept in the tab as Story's is. The panel above and everything else stay.
2. The newest turn first, a turn per line: its time, what started it ("You: finish cleanup, write…", "Background task: …", "Another thread: …", "The thread started", "After the compaction"), how many items, and the tokens it brought in. The newest turn is open. A turn opens on its items in the order they came in.
3. An item: its name as "What fills it" names it, `×N`, its tokens, and under it one muted line with its cause:
   - "Claude Code", "hook: SessionStart", "you", "a background task", "another thread", "the model", "the model, following `<skill>`";
   - then, only when something named the file before: "≈ likely from `<name>`", or "hinted by Erudition" when `named_by` has `hint`;
   - then "declared: always" or "declared: when planning, version" when the thread's project declares that file or note.
   A shell command that read files says them: "cat · board.md", "grep · 3 files" which opens on their names.
4. Items of one turn with the same name, cause (what named it before included) and target are one row with `×N`. Under 0.5% of the base the rows fold into "The rest (N)", as in "What fills it".
5. The key line says: "≈ is Erudition's guess: a file named earlier is likely what led there. A subagent's own reading isn't here."
6. A vault note's name is a link that opens the peek. A repo file is text.

## Behaviour

1. `loadtree.py` (stub from the seam) builds, from `sessions.loads`, at most the newest 40 turns with at most 60 rows each (the largest, in their order; `more` how many were cut). Rows are counted and cut after they are merged into `×N`, and a turn's `tokens` include what was cut: `{"turns": [{"at", "kind", "text"?, "tokens", "source": "estimate", "count", "more", "items": [{"name", "kind", "tokens", "times", "target"?, "target_kind"?, "files"?, "by", "event"?, "skill"?, "named_by"?: {"name", "kind", "target"?, "target_kind"?, "event"?, "hint"?}, "input"?}]}], "earlier": <turns cut>, "compactions": N}`. Items and `named_by` go through `sessions._placed` first, so a vault file opened with any tool is a note with its vault path.
2. **What a viewer may see**: a subclass of `threadpage.Shown` in `loadtree.py`, used here only; `Shown`, `/api/thread` and `/api/split` answer as before. A vault path as today (`a vault note` when it may not read it). For an account other than personal, a path outside the vault is shown only when it lies under one of the session's roots (`sessionrepo.roots`), under the account's own config folder, or in a repo of a zone the account may read; else it is `a file`. Its own session's repo is among them even when the account may not read that repo's zone: the session ran there as this account. A prompt's text, a relayed message's, a task's, a Grep pattern and a shell program are the personal account's to read, as today: an account sees "You", "a background task", "Bash" with its files. `named_by` follows the same rules; one that would name something hidden is left out whole. A skill's name is shown when its `Skill` item would be today.
   - Two items that differ only in what is hidden become one row.
3. `input`: the thread's project (`sessionrepo.of`), read as the viewer, its `inputs.declared`; an item or one of its files matches a repo target by its `sessionrepo.repo_path` under the session's roots, `vN` standing for any `v<number>`; a note by `reader`'s resolution. The value is the input's `label`. No project, or an unreadable one: no `input`, no problem said.
4. The page asks `/api/load-tree` when the view is swapped in, and again when the thread's `tokens`, `compactions` or state (working, idle) changed since, at most every 5 s. It never asks while "What fills it" shows.
5. Nothing is stored, and the transcript is read by the reader the thread page already keeps.

## States

- Being asked: "Reading how it got here…". The answer fails: a plain sentence with "Try again", and the button back still works.
- A program without steps: no button.
- Just compacted: one turn, "After the compaction", with the summary and what came back (01's `waiting`).
- A prompt sent and not answered yet: its turn is there with the prompt alone; the newest turn with more than its prompt is the one that stands open.
- A prompt with no words (an image only): "You: an image".
- 400 to 1280 px, night and day, by keyboard; the disclosure is the page's `twisty`.

## Non-goals

What a compaction dropped; a subagent's window; a drawn graph; filters; opening repo files; the exact text of an item.

## Files

**May touch:** `erudition/loadtree.py`, `erudition/ui_static/loadtree.js` (new), `erudition/ui_static/thread.js`, `erudition/ui_static/context.js` (the head's button), `erudition/ui_static/thread.css`, the list of static files if there is one, `tests/test_loadtree.py` (new), `tests/test_ui_routes.py` (its own cases), `tests/test_canary_v6.py` (its own section at the end), `tests/page_world.py` and `tests/fixtures/page/*.json` (its own data), `scripts/ui_checks/thread.py`.
**Must not touch:** `erudition/sessions.py` and `erudition/inputs.py` (a bug found there goes to the coordinator), `erudition/project.py`, `project.js`, `project.css`, `style.css`, any hook module, `erudition/bootstrap.py`, `erudition/doctor.py`, `README.md`.

## Depends on

01, 02, the seam.
