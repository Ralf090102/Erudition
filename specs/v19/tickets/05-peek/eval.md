# 05 peek: eval

## Checks

1. **Claude-runs.** Page check from each of Story, the project page's Links (the graph and the list) and a search result: a click opens the panel with the note's title and body, the address doesn't change; Escape closes it and the focus is back on the link. Fails before the peek exists.
2. **Claude-runs.** Not caught: "Open the note", "The rest of … in the note", a project in Links, a search result in the Log without a note; each goes where it goes today.
3. **Claude-runs.** Cmd-click opens the note view in a new page; ✕ and the scrim close; Tab stays inside the panel; the rail, bar and view behind are `inert`; `/` does nothing, wide and narrow; Back closes the peek; "Open note" goes to the note view; a project note's objectives show without checkboxes or Add.
4. **Claude-runs.** A search result whose words are far down a long note: the peek shows them marked and in view, and "Open note" lands on the same line. One whose words are gone says so.
5. **Claude-runs.** Story names the same note in two events and a new event arrives while the peek is open: Escape puts the focus on the link that was clicked, not on its twin.
6. **Claude-runs.** At 400 px the panel fills the screen; axe passes with the panel open, night and day.
7. **Claude-runs.** As acme, a peek of a note it may not read shows the note view's refusal and nothing of the note. The login ends with a peek open: the panel is closed and empty.

## Done when

Checks 1 to 7 pass, 1 shown failing first.
