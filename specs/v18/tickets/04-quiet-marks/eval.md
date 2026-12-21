# 04 quiet-marks: eval

## Checks

1. **Claude-runs.** Home with a failed check and a question waiting: each card's `.n` computed colour equals the muted role's; the question's kind word is still the accent. Fails on today's question card.
2. **Claude-runs.** Home's "acme" tag and a memory group's tag: computed `background-color` equals `--code-bg`'s, not `--accent-surface`'s. Fails today.
3. **Claude-runs.** Search "oven" as the personal account: no `.tag` inside a result; each result has a muted kind word; the acme memory's place reads `code-shop`. Fails today on both.
4. **Claude-runs.** A note with a ticked objective: the ticked box's computed `background-color` (the `.text` box) and a form checkbox's `accent-color` equal the text role's. The project view's first waiting item: its index muted. Fail today.
5. **Claude-runs.** `ui_check.py` in full with axe (contrast of the neutral tag in both appearances); screenshots of Home, Search and a note looked at.

## Done when

Checks 1 to 5 pass, 1 to 3 shown failing on the old code.
