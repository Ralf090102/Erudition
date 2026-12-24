# Sentences for the docs, by ticket

What each builder of this release proposes. The release's ticket puts them in, in one hand.

## 13 compaction

**README, the Story:**

> Under a compaction it says how many notes and files the summary doesn't name; opened, it lists the 40 largest with their size in tokens (≈) and whether they were read again since. A file counts as named by its name (of two files of one name, the one at the top of the vault or of the session's folder is meant when no folder is said); a note also without `.md` in a link or backticks, or where that name has a digit or hyphen or is all capitals.

**README, on a work account's page:**

> What the account may not know of is neither listed nor counted, and changes nothing in the list.

**DESIGN:**

> - A list with sizes inside the Story keeps the number and ≈ in the last two columns, at the right edge. A muted line below says the unit and what ≈ means; each number has its unit for a screen reader.

**CLAUDE.md:**

> - `sessions.story` tells every event; what costs more per event (`with_unnamed`) is added only for those a page shows, with a `sessions.Files` that knows where each path leads; `threadpage._Asked` keeps what was found of outside files between two looks.

## 14 subagents

**README, How it got here:**

In Limits, the line "How it got here starts at the last compaction … isn't listed" becomes:

> - How it got here starts at the last compaction, whose summary is its first turn. What a subagent read stays in its own window: under its result stand the most tokens that window held and the files it opened, by a tool or a command. Files that Claude Code loaded for it by itself (a `CLAUDE.md`, a rule) come last, are marked "Claude Code" and don't count as read. A subagent still at work stands in the turn that started it, and its numbers follow within some ten seconds. Subagents from before the last compaction aren't listed; one line says how many they are.

**README, Inputs:**

"A search in a file counts as reading it; what a subagent or a failed shell command read isn't counted." becomes:

> A search in a file counts as reading it; what a failed shell command read isn't counted. Sessions in which only a subagent read a target are counted apart ("by a subagent alone in 2 more"), and "never read" means that no subagent did either.

**DESIGN, How it got here:**

> - A subagent's own window is one muted line under its row, with a twisty when it held files. Its numbers are never cut. What isn't listed is one muted line too, where the others stand.

**CLAUDE.md:**

> - `subagents.py` reads a session's subagents, only when asked; no once-a-second question looks into their folder, so it is never named on `changes.Sources`. While a call of the session has no result, `threadpage._at_work` puts how far they got into the thread's document, which the clock makes old every ten seconds, and `thread.js` asks for the tree again when that changed.
