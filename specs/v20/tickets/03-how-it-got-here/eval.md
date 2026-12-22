# 03 how-it-got-here: eval

## Checks

1. **Claude-runs.** `tests/test_loadtree.py` over a fixture transcript (01's, or one like it): the whole document written out by hand, with a hook, a prompt, a skill, a hinted read, a guessed one, a read nothing named, a declared one (`always:`, and `when` with `vN`), a two-file grep, and a compaction. Broken variants that fail it: a guess shown as exact, the compaction's turn missing, `vN` matched literally.
2. **Claude-runs.** The caps: 41 turns → 40 and `earlier: 1`; 61 items → 60 and `more: 1`, the smallest left out.
3. **Claude-runs.** As `acme`: a note it may not read is "a vault note" and never in `named_by`; a file outside its session's folders and its zones is "a file"; no prompt text, no Grep pattern; a skill as today; another account's thread is answered as one that doesn't exist. The canary sweep covers `/api/load-tree` with markers in a note's name, a file's path, a prompt and a hook's text, and fails when the subclass's rule is taken out. `/api/thread` and `/api/split` answer byte for byte as before for the same world.
4. **Claude-runs.** "hinted by Erudition" only for what a line `inputs.hinted` knows names: another hook's text reads "≈ likely from hook: UserPromptSubmit". Page checks (`scripts/ui_checks/thread.py`): swapping there and back keeps the panel and the scroll; the choice survives a reload of the tab; `/api/load-tree` isn't asked while "What fills it" shows, and is asked once per change; the newest turn is open; a turn opens by keyboard and says `aria-expanded`; a note's link opens the peek; the states; no sideways scroll at 400 px; the red and contrast checks still pass. Screenshots at 400 and 1280, night and day, looked at.
5. **Claude-runs, on a real long thread of this account:** the route answers in under 300 ms once the thread page has read the transcript; over all turns, before the caps, the tokens equal `message_items`' items + notes + `unplaced` (the same scaled steps), what waits for the next answer aside.

## Done when

1 to 5 pass, 1 to 3 shown failing first.
