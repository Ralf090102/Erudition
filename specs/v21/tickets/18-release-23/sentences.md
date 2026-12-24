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

## 20 access-page

**README, Settings' table:** the row "Account and access" becomes:

> | Account and access | which account this page is, and what it Reads and Writes. On your own page also a table of every other account and zone with a box for Read, Write and Log: [change access here](#changing-access-on-the-page) |

**README, a part of its own, "Changing access on the page":**

> Settings' "Account and access" does what `access grant`, `access revoke` and `access approve` do, and leaves the same files. Tick or clear boxes, press "See what changes", read it, press Apply. Nothing is written before Apply, and Apply also approves.
>
> - A change that waits for your approval already, whoever made it, is listed first in every plan and approved with it. Clear its box and it goes instead.
> - The plan names what an account can then read, change and add Log lines about, what the content scan found in it, what closes, and the files that become linked but stay closed. Each of those has a box, and none is ticked for you.
> - A plan is good for 10 minutes, for the tab that asked, and for one Apply. When the list of accounts or what you approved changed in between, nothing is written and you look again.
> - Once applied, the change is synced to your other machines right away. A later change by another program waits for its own yes.
> - It works only in your own account's page, and only when you started that page's server: from your terminal or from a session of your own account. A page that a work session started says "Access can't be changed here". Run `erudition ui` in your terminal: a new server takes over at the same address, and the open tabs stay logged in.
> - Zones and accounts are still made, renamed and removed with the commands or in `System/machines.toml`.

**README, Waiting on you:** after "an access change to approve": "(it leads to Settings, where you see what it opens and approve it)".

**README, Lock:** "until the personal account runs `erudition access approve`" becomes "until the personal account approves it, with `erudition access approve` or on the page".

**README, what is left open (the page's keys):**

> Whoever can use your own tab in a browser can change access with it, as they could with your terminal. A work account's shell gets to no such tab in any plain way: the guard refuses it the commands that open your page and the files that hold logins.

**CLAUDE.md:**

> - `accesspage.py` is the page's way to `access_plan`: `Server.may_change_access` lets only the owner's login on a server that a personal account started through to `accesspage.ROUTES`, in `ui.py`'s `_access` and before the body is read. A new route of it goes into `ROUTES`, and `tests/test_accesspage.py` asks every one as everybody else. The page sends a plan's id, actions for accounts and zones of the table, and numbers of offers; never an account to act as, a path or a text of the manifest.
> - `Server.started_as` is the account the server was started as, taken once. A personal `erudition ui` that meets a work account's server takes its place at the same address; the other way round nothing is replaced.
> - A line of `access_plan.diff_lines` or of an `Outcome` gets its sentence in `accesspage.in_words` or `_DONE`; one without a sentence is shown as it is, never left out.

**DESIGN:**

> - A plan of access is one column: headings in 13/600, what it changes in the text's tone, what it opens and what the scan found in the accent, names in small muted type, Apply last. A list of more than 20 shows its count and the first 20.

**DIRECTION, "What the accent may mark":** after "a failure's text":

> what a change of access would open and what was found in it, before you apply it
