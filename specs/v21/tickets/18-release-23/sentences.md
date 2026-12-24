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
