# 05 peek: eval

## Checks

1. **Claude-runs.** Page check from each of Story, the project page's Links, the links graph's list and a search result: a click opens the panel with the note's title and body, the address doesn't change; Escape closes it and the focus is back on the link. Fails before the peek exists.
2. **Claude-runs.** Cmd-click opens the note view in a new page; ✕ and the scrim close; Tab stays inside the panel; the rail, bar and view behind are `inert`; "Open note" goes to the note view; a project note's objectives show without checkboxes or Add.
3. **Claude-runs.** At 400 px the panel fills the screen; axe passes with the panel open, night and day.
4. **Claude-runs.** As acme, a peek of a note it may not read shows the note view's refusal and nothing of the note.

## Done when

Checks 1 to 4 pass, 1 shown failing first.
