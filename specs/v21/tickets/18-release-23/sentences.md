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

> - How it got here starts at the last compaction, whose summary is its first turn. What a subagent read stays in its own window: under its result stand the most tokens that window held and the files it opened, by a tool or a command. Files that Claude Code loaded for it by itself (a `CLAUDE.md`, a rule) come last, are marked "Claude Code" and don't count as read. A subagent still at work, in the background too, stands in the turn that started it and says "still running"; its numbers follow within some ten seconds (on Windows up to about 25). It says "no end known" when nothing told of its end and it has written nothing for half an hour, as after a session that was killed. Subagents from before the last compaction aren't listed; one line says how many they are.

**README, Inputs:**

"A search in a file counts as reading it; what a subagent or a failed shell command read isn't counted." becomes:

> A search in a file counts as reading it; what a failed shell command read isn't counted. Sessions in which only a subagent read a target are counted apart ("by a subagent alone in 2 more"), and "never read" means that no subagent did either.

**DESIGN, How it got here:**

> - A subagent's own window is one muted line under its row, with a twisty when it held files. Its numbers are never cut. What isn't listed is one muted line too, where the others stand. "Still running" and "no end known" stand in the muted line under the row.

**CLAUDE.md:**

> - `subagents.py` reads a session's subagents, only when asked; no once-a-second question looks into their folder, so it is never named on `changes.Sources`. A call `is_open` until the subagent's end is known: its result, or, for one in the background or one that a message resumed, the report whose `task-id` is its `agentId`. While a call is open, `threadpage._at_work` puts how far the subagents got into the thread's document, which the clock makes old every ten seconds (every five minutes once all stood still for `subagents.STILL_FOR`), and `thread.js` asks for the tree again when that changed.

## 21 rule-checks

**README, the note interface's example:** `paths = ["Inbox/", "Templates/"]    # never linted` becomes `# exempt from the rules for note types`.

**README, `erudition lint`:**

> **L17** (error) finds a client's name in a note, in its text or its file name, exempt folders too. The names are the lines of `erudition-client-terms.txt` in an account's config folder on this machine (UTF-8, up to 1 MB, a file of its own and not a link), so the list itself never enters the vault. They match as whole words, letter case aside; a common word as a term flags ordinary prose. An account's run uses its own list, and yours those of every account here. The finding names the line and not the term.
>
> **L18** (warn) finds a rule in the vault's skills and CLAUDE.md templates (a line with must, never, always, "do not" or "don't") that names no check. Say `enforced: <what>` or `prose only` in the same paragraph or list item. `erudition lint --accept-rules` accepts the rules that are there now, once, from your own account; a line that changes later counts as new.

**README, the Stop hook:**

> It also says once when the list of client terms or of accepted rules can't be used.

## 19 access-plan

**README, accounts:**

> A work account's settings name the full path that a personal repo's link leads to, not only the names of repo folders.

> `access approve` lists all that a removed zone or account held, and right before the question each repo that opens because no zone claims it any more.

**README, when a client leaves:** first step: delete that client's clones. A repo that no zone claims is open to every account.

**README, the example of `zone add`:** its output also has the lines `+ notes …` and `+ repos …`.
