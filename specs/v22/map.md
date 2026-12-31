# The map

<!-- Rendered from scripts/walks/maps/ by `python scripts/walks/mapping.py`. Change the data there, not this file. -->

What a walk goes through (ticket 03, R1): every place of the page, every control by its `data-k`, what a person does with the tab, and what happens beside it. `*` stands for what differs in a key. A test holds it to the page's scripts (`tests/test_walk_map.py`).

## Places

| Place | Address | What it is | Read again |
|---|---|---|---|
| home | `#/` | Home: working threads, what waits on you, today | while it is open |
| waiting | `#/waiting` | everything that waits on you | while it is open |
| health | `#/health` | each machine's report, and the notes' errors | while it is open |
| memories | `#/memories` | what agents remember, to change, delete and tidy | while it is open |
| note | `#/note/{note}` | a note, with its objectives to tick | while it is open |
| search | `#/search/oven` | what a search found | when its tab is shown again |
| log | `#/log` | every Log line of 14 days | while it is open |
| project | `#/project/{project}` | a project: why, state, objectives, decisions, roadmap, inputs, activity, links | while it is open |
| objectives | `#/objectives` | the open objectives of every project | while it is open |
| settings appearance | `#/settings/appearance` | Settings: day or night, accent, theme, motion | when its tab is shown again |
| settings home | `#/settings/home` | Settings: what Home shows | when its tab is shown again |
| settings context | `#/settings/context` | Settings: the context window | when its tab is shown again |
| settings access | `#/settings/access` | Settings: who may do what | when its tab is shown again |
| settings machines | `#/settings/machines` | Settings: every machine, whether this one's page is open to the others, and who is paired | the owner's while it is open, a work account's when its tab is shown again |
| settings about | `#/settings/about` | Settings: version and sign out | when its tab is shown again |
| out |  | the page without its view: signed out, login ended, no access, or its server doesn't answer | while it is open |
| unknown | `#/nowhere` | an address that names nothing | when its tab is shown again |
| thread | `#/thread/{thread}` | a thread: how full it is, what fills it, its story, its project | while it is open |

Over them lie the peeked note, a menu, the questions before something is deleted or dropped, a message with its Undo, and an open edit: each comes and goes by a control below.

## Controls: drafts

| Control | What it does | Kind | Where | What it needs |
|---|---|---|---|---|
| `tick *` | selects a draft | show | home, waiting, thread |  |
| `approve *` | approves a draft after its time to undo | hold | home, waiting, thread |  |
| `discard *` | discards a draft after its time to undo | hold | home, waiting, thread |  |
| `bulk approve *` | approves the selected drafts | hold | home, waiting, thread | a draft was selected; press `tick d*` |
| `bulk discard *` | discards the selected drafts | hold | home, waiting, thread | a draft was selected; press `tick d*` |
| `undo *` | takes back an approval or a discard, or brings a deleted memory back | undo | home, waiting, thread, memories | press `approve *` or `discard *` or `sure *` |
| `edit *` | opens a draft to change its words | edit | home, waiting, thread |  |
| `what draft *` | holds what happened | field | home, waiting, thread | press `edit d*` |
| `outcome draft *` | holds the outcome | field | home, waiting, thread | press `edit d*` |
| `save draft *` | approves a draft with the words that were typed | hold | home, waiting, thread | press `edit d*`; type `what draft *` |
| `cancel draft *` | closes a draft's form | drop | home, waiting, thread | press `edit d*` |
| `drop *` | drops what was typed, once asked | drop | home, project, memories | Escape in a form with changed words; press `edit d*` or `add *` or `text memory *`; type `what draft *` or `text *`; key `Escape` |
| `keep *` | goes on writing, once asked | show | home, project, memories | Escape in a form with changed words; press `edit d*` or `add *` or `text memory *`; type `what draft *` or `text *`; key `Escape` |
| `more *` | shows the whole of a text that is cut, and cuts it again | show | home, waiting, thread, project | a text is longer than its place; a project is blocked |
| `more draft *` | shows the whole of a draft's text | show | home, waiting | a draft with a long text; a draft is added |
| `all drafts` | shows every draft beside a thread | show | thread |  |
| `all waiting` | leads to everything that waits | lead | home |  |
| `waiting *` | leads to what waits on one project | lead | project |  |
| `every project` | leads from one project's waiting things to all | lead | waiting | press `waiting *` |
| `asked *` | leads to the thread that asks | lead | home, waiting | T3 Code says that a thread asks; a thread asks |
| `access waits` | leads to the access that waits for a yes | lead | home, waiting | only the owner has it; at the machine itself |
| `note *` | leads to a note | lead | home, waiting, log, note |  |
| `card *` | leads to a thread | lead | home, project |  |
| `open *` | leads to the fullest thread, or opens a group of what fills a context | lead | home |  |
| `today project * *` | leads to the project of a Log line | lead | home |  |
| `whole log` | leads to the whole Log | lead | home |  |
| `refresh` | loads Home again | ask | home |  |

## Controls: groups

| Control | What it does | Kind | Where | What it needs |
|---|---|---|---|---|
| `group *` | opens a group of T3 Code's threads, or folds it | write | home, project | two of the person's threads are in one group; a thread begins; a thread joins, leaves or renames a group |
| `others *` | lists the group's open threads that aren't on Home, or folds them again | show | home, project | a thread of an open group is quiet for long; open `group *`; a thread begins; a thread joins, leaves or renames a group |

## Controls: machines

| Control | What it does | Kind | Where | What it needs |
|---|---|---|---|---|
| `rail machine *` | opens another machine's page, or says why it doesn't open | ask | home, project, settings machines | in a tab that no thread opened; at the machine itself |
| `back to visitor` | leads back from another machine's page to this one's | lead | home, project, note, settings about | the other machine's page is open; Erudition starts on the paired machine; press `rail machine desk-pc`; in a tab that no thread opened; in a walk with the paired machine |
| `rail pair again` | leads to where the machine can be paired again | lead | settings machines, home | the other machine removed this one; another machine shows a code; type `typed code *`; another machine removes the pairing; press `rail machine old-pc`; only the owner has it; in a tab that no thread opened; at the machine itself |
| `machine pages` | opens this machine's page to the others, or closes it | write | settings machines | only the owner has it; at the machine itself |
| `machine pages again` | tries again what the switch couldn't do | write | settings machines | Tailscale refused; Tailscale refuses a change; press `machine pages`; only the owner has it; at the machine itself |
| `code show` | shows a code that pairs another machine | ask | settings machines | the switch is on; press `machine pages`; only the owner has it; at the machine itself |
| `remove *` | asks whether a machine is to be removed | edit | settings machines | only the owner has it; at the machine itself |
| `remove yes *` | removes a machine, which can't open this page any more | write | settings machines | open `remove *`; only the owner has it; at the machine itself |
| `remove no *` | leaves the machine paired | drop | settings machines | open `remove *`; only the owner has it; at the machine itself |
| `typed code *` | holds the code that another machine shows | field | settings machines | only the owner has it; at the machine itself |
| `pair code *` | pairs this machine with the one that shows the code | write | settings machines | another machine shows a code; type `typed code *`; only the owner has it; at the machine itself |
| `look for pages` | syncs, and looks whether another machine's page is open by now | ask | settings machines | only the owner has it; at the machine itself |

## Controls: memories

| Control | What it does | Kind | Where | What it needs |
|---|---|---|---|---|
| `mark seen` | marks what is new as seen | write | memories |  |
| `new memory *` | leads to a new memory | lead | memories |  |
| `new decision *` | leads to the note of a new decision | lead | memories |  |
| `fold memory *` | opens a memory | show | memories |  |
| `edit *` | opens a memory's text to change it | edit | memories | press `fold memory *` or `row memory *` |
| `delete *` | asks whether to delete a memory | show | memories | press `fold memory *` or `row memory *` |
| `sure *` | deletes a memory | write | memories | press `fold memory *` or `row memory *`; press `delete *` |
| `cancel *` | keeps the memory | show | memories | press `fold memory *` or `row memory *`; press `delete *` |
| `text memory *` | holds a memory's text | field | memories | press `fold memory *` or `row memory *`; press `edit *` |
| `save memory *` | saves a memory | write | memories | press `fold memory *` or `row memory *`; press `edit *`; type `text memory *` |
| `cancel memory *` | leaves a memory as it was | drop | memories | press `fold memory *` or `row memory *`; press `edit *` |
| `fold to tidy` | opens what could be tidied | show | memories |  |
| `fold same *` | opens one of two like memories | show | memories | press `fold to tidy` or `row tidy` |
| `same edit *` | opens a like memory's text to change it | edit | memories | press `fold to tidy` or `row tidy` |
| `same delete *` | asks whether to delete a like memory | show | memories | press `fold to tidy` or `row tidy` |
| `same sure *` | deletes a like memory | write | memories | press `fold to tidy` or `row tidy`; press `same delete *` |
| `same cancel *` | keeps a like memory | show | memories | press `fold to tidy` or `row tidy`; press `same delete *` |
| `same keep *` | says that both are to stay | write | memories | press `fold to tidy` or `row tidy` |
| `bring back` | lists again what was said to stay | write | memories | something was said to stay; press `fold to tidy` or `row tidy`; press `same keep *` |
| `tidy again` | looks again for what could be tidied | ask | memories | an answer that failed; a question for /api/memory-tidy failed |
| `filter` | shows only the memories with a text | field | memories |  |
| `fold trash` | opens what was deleted | show | memories | a memory was deleted; press `fold memory *` or `row memory *`; press `delete *`; press `sure *` |
| `row new *` | shows something new beside the list | show | memories | in a wide window |
| `row memory *` | shows a memory beside the list | show | memories | in a wide window |
| `row tidy` | shows what could be tidied beside the list | show | memories | in a wide window |
| `row trash` | shows what was deleted beside the list | show | memories | a memory was deleted; press `row memory *`; press `delete *`; press `sure *`; in a wide window |
| `next` | shows the next one of the list | show | memories | in a wide window |
| `open chosen` | leads to the note of the decision that is shown | lead | memories | press `row new *`; in a wide window |

## Controls: notes

| Control | What it does | Kind | Where | What it needs |
|---|---|---|---|---|
| `note * *` | leads to a note, at a heading | lead | note |  |
| `fold properties *` | opens a note's properties | show | note |  |
| `contents *` | jumps to a heading of a long note | show | note |  |
| `hit * * * *` | opens what was found | show | search |  |
| `only project` | narrows a search to a project | field | search |  |
| `archive` | searches the archive too | show | search |  |

## Controls: project

| Control | What it does | Kind | Where | What it needs |
|---|---|---|---|---|
| `objective *` | ticks an objective, or unticks it | write | project, objectives, thread, note |  |
| `menu *` | opens what can be done to an objective | show | objectives, thread, note |  |
| `do reword *` | opens an objective's words to change them | edit | objectives, thread, note | open `menu *` |
| `do move *` | moves an objective to Later, or back to Now | write | objectives, thread, note | open `menu *` |
| `text reword *` | holds an objective's new words | field | objectives, thread, note | press `menu *`; press `do reword *` |
| `save reword *` | saves an objective's new words | write | objectives, thread, note | press `menu *`; press `do reword *`; type `text reword *` |
| `cancel reword *` | leaves an objective as it was | drop | objectives, thread, note | press `menu 01-Projects/Bakery/Bakery.md - [ ] Clean the oven` or `menu 01-Projects/Bakery/Bakery.md - [ ] A bigger sign` or `menu 01-Projects/Bakery/Bakery.md - [ ] Holiday menu page`; press `do reword *` |
| `new *` | adds the words typed for an objective that is gone as a new one | write | objectives, thread, note | another program changed the objective being changed; press `menu 01-Projects/Bakery/Bakery.md - [ ] Clean the oven` or `menu 01-Projects/Bakery/Bakery.md - [ ] A bigger sign` or `menu 01-Projects/Bakery/Bakery.md - [ ] Holiday menu page`; press `do reword *`; type `text reword *`; a note's objectives are all removed; press `save reword *` |
| `add *` | opens a new objective | edit | project, objectives, thread, note |  |
| `text add *` | holds a new objective | field | project, objectives, thread, note | press `add *` |
| `save add *` | adds the objective | write | project, objectives, thread, note | press `add *`; type `text add *` |
| `cancel add *` | leaves without adding | drop | project, objectives, thread, note | press `add *` |
| `fold later *` | opens what is for later | show | objectives, thread |  |
| `all objectives *` | shows every objective | show | objectives, thread | more than eight open objectives; many objectives are added |
| `objectives project *` | leads to the project | lead | objectives |  |
| `more objective *` | opens an objective's text where it stands, or folds it | show | project | an objective is longer than its line; an objective with a day is added |
| `more State *` | opens a project's State, or folds it | show | project | State is longer than its place; a project's state changes; in a narrow window |
| `more Why *` | opens a project's Why, or folds it to its line | show | project | Why is longer than its line; in a narrow window |
| `all group *` | shows every objective of a group | show | project | a group has more than six open objectives; many objectives are added |
| `days *` | tells of the last 28 days, a bar for each | show | project |  |
| `decision *` | opens a decision with its why and what it beat | show | project |  |
| `entry *` | opens an entry of the activity with its outcome | show | project |  |
| `all done *` | shows everything that is done | show | project | more than three objectives are done; a note's objectives are all ticked |
| `decisions *` | opens and closes the earlier decisions | ask | project |  |
| `fold roadmap *` | opens and closes a version of the roadmap | show | project |  |
| `links as * *` | shows the links as a list, or as a graph | show | project |  |
| `node *` | chooses a note in the graph, which a second press opens | show | project | press `links as graph *` |
| `link *` | opens a linked note beside the project | show | project | open `links as list *` |
| `open note *` | leads to the project's note | lead | project |  |
| `rest * *` | leads to the rest of a section in the note | lead | project |  |
| `input * *` | opens a declared input | show | project |  |
| `undeclared *` | opens a note that sessions read and nobody declared | show | project | many sessions read an undeclared note; sessions read a note that nobody named |
| `earlier *` | loads earlier activity | ask | project | more than twenty things happened; many Log lines are added |
| `roadmap again *` | asks for the roadmap again | ask | project | an answer that failed; a question for /api/roadmap failed |
| `inputs again *` | asks for the inputs again | ask | project | an answer that failed; a question for /api/inputs failed |

## Controls: settings

| Control | What it does | Kind | Where | What it needs |
|---|---|---|---|---|
| `tab *` | leads to a tab of Settings | lead | settings appearance, settings access |  |
| `appearance *` | sets day, night or as the system | write | settings appearance |  |
| `motion *` | sets how much moves | write | settings appearance |  |
| `breakdown_open *` | sets which groups start open | write | settings context |  |
| `new_versions *` | sets whether new versions are looked for | write | settings about |  |
| `accent *` | sets the accent to a swatch | write | settings appearance |  |
| `accent hex` | holds the accent as a colour | field | settings appearance |  |
| `accent own` | gives the theme its own accent back | write | settings appearance | an accent was set; press `accent *` |
| `theme` | chooses a theme | write | settings appearance |  |
| `idle_hours` | sets how long an idle thread stays on Home | field | settings home |  |
| `today_lines` | sets how many lines Today shows | field | settings home |  |
| `open_in_threads` | sets whether the page opens beside new threads | write | settings home |  |
| `near_limit` | sets when a thread is near its limit | field | settings context |  |
| `about health` | leads to Health | lead | settings about |  |
| `sign out` | ends this tab's login | leave | settings about |  |
| `tick * * *` | ticks what an account may do with a zone | show | settings access | only the owner has it; at the machine itself |
| `access look` | shows what the ticks, or what waits, would change | ask | settings access | only the owner has it; at the machine itself |
| `access back` | takes the ticks back | drop | settings access | press `tick acme *`; only the owner has it; at the machine itself |
| `access apply` | approves the access that is shown | write | settings access | press `access look`; only the owner has it; at the machine itself |
| `access not now` | leaves access as it is | show | settings access | press `access look`; only the owner has it; at the machine itself |

## Controls: shell

| Control | What it does | Kind | Where | What it needs |
|---|---|---|---|---|
| `#skip` | jumps past the rail | show | home, project |  |
| `#to-home` | leads home | lead | log, project |  |
| `rail home` | leads home | lead | log, project, thread |  |
| `rail memories` | leads to the memories | lead | home, project |  |
| `rail log` | leads to the Log | lead | home, project |  |
| `rail health` | leads to Health | lead | home, project |  |
| `rail settings` | leads to Settings | lead | home, project |  |
| `rail project *` | leads to a project | lead | home, note |  |
| `rail light` | makes it day | write | home, thread |  |
| `rail dark` | makes it night | write | home, thread |  |
| `rail menu` | opens and closes the rail in a narrow window | show | home | in a narrow window |
| `band *` | leads back along the way above the view | lead | thread, project, log |  |
| `#q` | searches while it is typed in | field | home, thread, project |  |
| `#capture-text` | holds a line for the inbox, which Enter adds | field | home, thread, project, memories |  |
| `toast *` | takes back what the message says | undo | home, project, memories, thread | type `#capture-text` |
| `close peek` | closes the note beside the view | show | thread, project, search | press `story *` or `hit note * * *` |
| `open peek` | opens the peeked note as a view | lead | thread, project, search | press `story *` or `hit note * * *` |
| `unknown home` | leads home from an address that names nothing | lead | unknown |  |
| `again` | loads a view or a part again that couldn't be loaded | ask | home, note, memories, settings appearance, search | an answer that failed; a question for read failed |
| `copy *` | copies a command | show | home, waiting, health | only the owner has it |
| `sync` | syncs the vault now | ask | home, thread |  |
| `access sync` | syncs the access that was just approved | ask | settings access | a sync that failed; a change of access waits; go `#/`; go `#/settings/access`; press `access look`; press `access apply`; only the owner has it; at the machine itself |
| `sync *` | sends changed access files | ask | home | a sync that found changed access files; a change of access waits; press `sync`; only the owner has it; at the machine itself |

## Controls: thread

| Control | What it does | Kind | Where | What it needs |
|---|---|---|---|---|
| `mark *` | shows what a point of the ridge stands for | show | home, thread |  |
| `compact text *` | holds what a compaction should keep | field | home, thread |  |
| `compact *` | asks T3 Code to compact the thread | write | home, thread |  |
| `open fills/*` | opens and closes a group, or a part of it, of what fills the context | show | thread |  |
| `more fills/*` | shows the whole of a long group | show | thread | a thread used more than eight tools; open `open fills/tools`; threads use many tools |
| `switch server *` | turns a server off or on in the account's settings | write | thread | an account's settings change; open `open fills/servers` |
| `setting * * *` | sets a skill to on, name only or off | write | thread | press `open fills/memory`; press `open fills/memory/Skills` |
| `turn off unused *` | turns off every server the thread never used | write | thread | an unused server is on; open `open fills/servers`; an account's settings change |
| `back on * *` | turns back on what was turned off here | write | thread | something was turned off; press `open fills/servers`; press `switch server my-notes` or `turn off unused *` |
| `how` | swaps what fills the context for how it got here | show | thread |  |
| `how *` | opens and closes a turn, or a subagent's window, or leads to a note | show | thread | open `how` |
| `commands` | shows and hides the thread's commands | show | thread |  |
| `routine` | shows and hides the routine commands | show | thread | open `commands` |
| `routine again` | asks for the routine commands again | ask | thread | an answer that failed; open `routine`; press `commands`; a question for /api/routine failed |
| `more story` | shows more of the story | show | thread | more than thirty things happened; a thread works for long |
| `all story` | shows the whole story | show | thread | more than thirty things happened; a thread works for long |
| `fold read *` | opens what was read in a row | show | thread |  |
| `fold unnamed *` | asks what a compaction's summary doesn't name | ask | thread | a thread compacts |
| `unnamed again *` | asks for it again | ask | thread | an answer that failed; a thread compacts; a question for /api/unnamed failed; press `fold unnamed *` |
| `story * * *` | opens a note of the story beside it | show | thread |  |
| `change * *` | shows the whole of a change | show | thread | a session changed a note in two places; a thread changes a note |
| `project *` | leads to the thread's project | lead | thread |  |

Kinds: *lead* leads to another view; *show* opens, closes or sorts something on the view; *ask* asks the server for something; *write* changes a file; *hold* is done after its time to undo; *undo* takes back what was just done; *edit* opens a form or a question; *drop* closes a form without saving; *field* takes text; *leave* ends the login.

Each is pressed with the mouse and with the keyboard; a field is typed in, sent and left unsent.

## What a person does with the tab

| Step | What it is |
|---|---|
| open | opens another tab, as the link of a session does |
| close | closes the tab |
| reload | loads the page again |
| back | goes back in the tab's history |
| forward | goes forward again |
| go | goes to an address, as a link in a chat does |
| hide | looks at another tab |
| show | looks at this one again |
| window | makes the window narrow, or wide again |
| key Escape | presses Escape |
| key Tab | goes to the next control with the keyboard |
| select | selects a text and leaves it selected |
| unselect | selects nothing any more |
| wait | does nothing for a while |

Up to three tabs are open, of the owner and of a work account. In every second walk Erudition runs on the paired machine as well, and a tab goes to its page and back; there it may do all of the above but what is marked *at the machine itself*, and most of what happens beside the page happens on that machine.

## What happens beside the page

| What | In other words | Matters most to | Aimed at |
|---|---|---|---|
| an objective is added | another program adds an objective to a project's note | project, objectives, thread, note, home | note |
| many objectives are added | it adds nine of them at once | project, objectives, thread, note, home | note |
| an objective with a day is added | it adds one with a day and a long text | project, objectives, thread, note, home | note |
| an objective is ticked | an objective is ticked in the note | project, objectives, thread, note, home | objective |
| a note's objectives are all ticked | every objective of a note is ticked | project, objectives, thread, note | note |
| an objective is reworded | an objective gets other words | project, objectives, thread, note, home | objective |
| an objective is removed | an objective is taken out | project, objectives, thread, note, home | objective |
| a note's objectives are all removed | a note's open objectives are taken out | project, objectives, thread, note | note |
| a project's state changes | a project's state gets other words | project, home, thread | note |
| a project is blocked | a project says that it waits for something | project, home, waiting, thread | note |
| a decision is written | a decision joins a project's note | project, memories | note |
| a note's text changes | a note's text goes on | note, project, search, thread | note |
| a note is renamed | a note gets another name | note, project, search, thread | note |
| a note is deleted | a note is deleted | note, project, search, objectives, home | note |
| a note is written | a new note is written | search, project |  |
| a Log line is added | a session or the owner logs a line | home, waiting, log, thread, project |  |
| many Log lines are added | a project gets twenty-two Log lines | project, log |  |
| a draft is added | a session leaves a draft | home, waiting, log, thread |  |
| a draft is settled | a session approves a draft | home, waiting, log, thread | draft |
| a draft changes | a draft gets other words | home, waiting, log, thread | draft |
| a Daily is deleted | a day's note is deleted | home, waiting, log, thread |  |
| a thread goes on | a session is asked something and works on | thread, home, project | thread |
| a thread compacts | a session compacts | thread, home, project | thread |
| a thread changes a note | a session changes a note in two places | thread, note, project | thread |
| a thread works for long | a session reads and changes notes for thirty-six steps | thread | thread |
| a thread reads what is hidden | a session reads and changes notes whose names its account may not know | thread, home, project | thread |
| threads use many tools | every session uses ten tools it had not used | thread |  |
| a thread asks | a session asks the person something | thread, home, project, waiting | thread |
| a thread is answered | the question is answered | thread, home, project, waiting |  |
| a thread ends | T3 Code no longer lists the thread as it did | thread, home, project | thread |
| a thread begins a new session | a new session of the same account starts in the thread, as after /clear | thread, home, project | thread |
| a thread begins | a session starts in a thread that Home didn't know | home, thread, project |  |
| a thread joins, leaves or renames a group | a thread joins a group of T3 Code's, leaves it, gives it another name or is settled, or all threads are put into one | home, project | thread |
| a subagent begins | a session starts a subagent in the background | thread, project | thread |
| a subagent goes on | a subagent reads more, and its session stands still | thread, project | thread |
| a subagent ends | a subagent's end is told to its session | thread, project | thread |
| a transcript is deleted | a session's transcript is deleted | thread, home, project | thread |
| sessions read a note that nobody named | three sessions read a note that the project's inputs don't name | project |  |
| a setting of the page changes | another tab or server saves a setting | settings appearance, settings home, settings context, settings access, settings machines, settings about, home, thread |  |
| an account's settings change | an account's own settings turn a server or a skill off or on | thread | setting |
| a memory is written | a session writes a memory | memories |  |
| a memory changes | a memory gets another text | memories, search | memory |
| a memory is deleted | a memory is deleted | memories, search | memory |
| a machine reports | a machine writes its report | health, settings machines, home |  |
| Tailscale is slow | this machine's Tailscale takes a second for each answer | settings machines | machines |
| Tailscale is silent | Tailscale answers nothing | settings machines | machines |
| Tailscale doesn't say how a change ended | Tailscale gives no answer to a change that it makes, or that it doesn't | settings machines | machines |
| Tailscale refuses a change | Tailscale lets only an administrator change what it serves | settings machines | machines |
| Tailscale stops | Tailscale doesn't run on this machine any more | settings machines | machines |
| Tailscale is well | Tailscale works again | settings machines | machines |
| another machine sleeps or wakes | the paired machine gives no answer any more, or can be reached again | settings machines | machines |
| another machine shows a code | another machine shows a code, which a person can type here | settings machines | machines |
| another machine removes the pairing | this machine is removed at the one that a code paired it with | settings machines | machines |
| this machine's code is typed at another one | a person types the code that the page shows at another machine, or a wrong one, which can be nearly right | settings machines | machines |
| a code from before is typed at another machine | a person types a code there that the page showed before: it was used, ran out, was typed wrong too often, or a newer one took its place | settings machines | machines |
| a program tries codes at this machine's door | a program sends five wrong codes without asking for a proof first, and in every second case the right one after them | settings machines | machines |
| another machine opens or closes its page | another machine's file says that its page is open, or isn't any more, which the next sync brings | settings machines | machines |
| Erudition starts on the paired machine | the paired machine's page can be opened from here on, which every second walk begins with |  |  |
| the paired machine's page is closed or opened | the owner turns the switch at the paired machine | settings machines | machines |
| the paired machine removes this one | the owner removes this machine at the paired one | settings machines | machines |
| a theme's file comes or goes | a theme is added to the vault, or taken out | settings appearance |  |
| another machine pushes | another machine pushes a note, which the next sync brings | home, project |  |
| the remote is gone | the vault's remote can't be reached, or can again | home, settings access |  |
| T3 Code is slow | T3 Code takes its time | thread, home, project |  |
| T3 Code is silent | T3 Code gives no answer | thread, home, project |  |
| T3 Code is gone | T3 Code isn't installed any more | thread, home, project |  |
| T3 Code answers nonsense | T3 Code answers something that is no answer | thread, home, project |  |
| T3 Code refuses a message | T3 Code takes no message | thread, home, project |  |
| T3 Code is well | T3 Code works again | thread, home, project |  |
| the account's access is taken away | the work account leaves the approved access | home, thread, note, project, memories, search | access |
| a part of its access is taken away | the note that was lent is lent no more | home, objectives, note, project, search, log | access |
| its access is given back | the access is as it was | home, thread, project | access |
| the approved access is broken | the approved access can't be read any more | home, settings access, thread | access |
| a change of access waits | a change of access waits for a yes, or no longer | settings access, home, waiting | access |
| a file is held | another program holds a file for five seconds | home, project, note, objectives, settings home, settings appearance, thread | note, draft, memory, setting, machines |
| a note is written and held | another program writes a note and holds on to its file for five seconds | home, log, project, note, objectives, thread | note |
| the vault is being written | another session holds the Daily's lock for five seconds | home, waiting, project, thread |  |
| an answer comes after newer ones | what was read reaches the page three seconds late |  |  |
| a question reaches the server after newer ones | what is to be read is asked two and a half seconds late |  |  |
| what was done is answered late | the server did it at once and its answer takes three seconds |  |  |
| what is done reaches the server late | a request to write takes four seconds to get there |  |  |
| what is done never reaches the server | a request to write fails on its way |  |  |
| what is done never reaches the server, twice | two requests to write in a row fail on their way |  |  |
| the server fails at what is done | a request to write is answered with 500, and nothing is done |  |  |
| what is done meets a busy server | a request to write is answered with 503, and nothing is done |  |  |
| what is done is forbidden | a request to write is answered with 403, and nothing is done |  |  |
| the server fails at what is done, twice | two requests to write in a row are answered with 500 |  |  |
| the answer to what was done is lost | the server did it and its answer never arrives |  |  |
| the answers to what was done are lost, twice | the server did it, and the answers to two requests in a row never arrive |  |  |
| what was done is never answered | the server did it and the page waits |  |  |
| a view can't be loaded | a request to read fails on its way |  |  |
| a view can't be loaded, twice | two requests to read in a row fail on their way |  |  |
| the server fails at a view | a request to read is answered with 500 |  |  |
| a view meets a busy server | a request to read is answered with 503 |  |  |
| a view is never answered | a request to read gets no answer |  |  |
| a question whether anything changed fails | one of the questions of each second fails |  |  |
| the server fails at a question whether anything changed | one of the questions of each second is answered with 500 |  |  |
| a question whether anything changed is answered late | what changed is told two and a half seconds late |  |  |
| the net is away | nothing reaches the server for five seconds |  |  |
| the server is killed | the server ends at once |  |  |
| the server starts | a new server starts at the same address |  |  |
| the server starts again | the server ends and another starts |  |  |
| the server comes back in a new version | the server ends and one of another version starts |  |  |
| two minutes go by | what counts for some time only gets old | thread, home, project |  |
| night | it gets midnight, and a new day begins |  |  |
| it is late in the evening | ten seconds are left of the day, and what comes next happens before midnight, in it or after it |  |  |
| bind | a session of another account starts in a thread | thread, home |  |

## Left out

| Control | Why |
|---|---|
| `* *` | what `field` and `named` make of their names: each stands on the map under the name its caller gives |
| `access done` | a heading that only holds the focus |
| `access of` | a heading that only holds the focus |
| `access plan` | a heading that only holds the focus |
| `access sync *` | `sync *` on the view of the access that was just approved: the same control over the same request, and the files wait for a word only for seconds there |
| `access waiting` | a heading that only holds the focus |
| `all new` | stands only where more than twelve are new, and a walk's world has fewer. It is unfolded as `all *` elsewhere |
| `all offers *` | `all *` over more than twenty offers: the same control over a longer list |
| `all zones *` | `all *` over more than ten zones: the same control over a longer list |
| `code` | a heading that only holds the focus |
| `enter` | a heading that only holds the focus |
| `fix *` | `stateText` draws it for a part that gives a command, and no part of the page's document gives one: home.py says None in each |
| `fold *` | `dom.js` draws it for every view; each fold that a view shows has its own line |
| `fold unopened *` | stands only where this machine keeps sessions for 30 days or more and none opened the memory: the walk's world is a day old. Its row is the one of `fold same *` |
| `install *` | stands only where Erudition was installed as a program that can replace itself: the walk runs it from the repo, and an install would ask PyPI. tests/test_updates.py and scripts/ui_checks/home.py go through it |
| `install no *` | as `install *` |
| `install yes *` | as `install *` |
| `licence *` | leads to a text file, which is the browser's own view; leaving the page is walked by a reload and by closing the tab |
| `more amendment * *` | `more *` on an amendment of the roadmap: the same control over a longer text |
| `obsidian` | leads out of the browser, to Obsidian |
| `offer *` | stands only when a zone that opens links to a closed folder outside every zone; tests/test_access_runs.py goes through it |
| `open in t3` | leads out of the page, to T3 Code |
| `open in t3 *` | leads out of the page, to T3 Code |
| `paired` | a heading that only holds the focus |
| `peek title` | the heading of the peek, as `title` |
| `reader` | what is chosen, which holds the focus only so that the keyboard scrolls it; pressing it does nothing |
| `share` | a figure that only holds the focus; pressing it does nothing |
| `steps copy *` | copies what an install left to do, in that window: as `steps show` |
| `steps details` | copies why an install failed, in that window: as `steps show` |
| `steps leave` | hides or closes that window: as `steps show` |
| `steps show` | opens the install's window (installwindow.js), which stands only while an install goes on or has failed: as `install *`. scripts/ui_checks/views.py goes through the whole window |
| `steps title` | that window's heading, which only holds the focus |
| `title` | a heading that only holds the focus; pressing it does nothing |
| `unopened cancel *` | as `fold unopened *` |
| `unopened delete *` | as `fold unopened *` |
| `unopened keep *` | as `fold unopened *` |
| `unopened sure *` | as `fold unopened *` |
| `update *` | a line that only holds the focus |

## What only one tab knows

Rule 4 leaves these out when it compares an open tab with a new one, besides the focus, the scroll place, what is folded and open edits.

| What | Why |
|---|---|
| “* can't be reached. It may be asleep or off.” | only this tab asked for that machine's page |
| “Erudition isn't running on *” | only this tab asked for that machine's page |
| “Tailscale isn't running on this machine.” | only this tab asked for that machine's page |
| “*'s page isn't open to other machines. *” | only this tab asked for that machine's page |
| “This account has no access on *” | only this tab asked for that machine's page |
| “*'s page couldn't be opened.*” | only this tab asked for that machine's page |
| “This machine isn't paired with * any more.” | only this tab asked for that machine's page |
| “That didn't work.” | only this tab asked for that machine's page |
| “No answer*” | only this tab asked for that machine's page |
| `rail pair again` | only this tab asked for that machine's page |
| “Tailscale *” | why it didn't turn is told to the tab that turned it |
| “This machine's page is closed to other machines*” | why it didn't turn is told to the tab that turned it |
| “Another program holds the file with the switch, *” | why it didn't turn is told to the tab that turned it |
| “It is being used by another process” | why it didn't turn is told to the tab that turned it |
| “The page wasn't turned o*” | why it didn't turn is told to the tab that turned it |
| “That didn't work.” | why it didn't turn is told to the tab that turned it |
| “It was turned off again meanwhile.” | why it didn't turn is told to the tab that turned it |
| `machine pages again` | why it didn't turn is told to the tab that turned it |
| the section Pair another machine | a code is shown to the tab that asked for it, and nowhere else |
| `code show` | who looked on as a code ended is asked whether they want a new one |
| “* is paired now.” | what became of a code is told to who looked on |
| “The code has run out.” | what became of a code is told to who looked on |
| “The code was typed wrong too often, *” | what became of a code is told to who looked on |
| “A code is good for one machine and for ten minutes.” | what became of a code is told to who looked on |
| `paired` | that the last one was removed is told to the tab that removed it |
| “* is removed.” | what came of it is told to the tab that removed it |
| “* wasn't removed*” | what came of it is told to the tab that removed it |
| “No answer came, so it isn't known whether * was removed.” | what came of it is told to the tab that removed it |
| the section Enter a code | what came of a code is told to the tab where it was typed |
| “Nothing new.” | only this tab looked for pages |
| “Not synced*” | only this tab looked for pages |
| “That didn't work.” | only this tab looked for pages |
| “No answer came. Try again.” | only this tab looked for pages |
| “Access changed since you looked. Look again.” | only this tab had looked |
| the section Applied | what came of it is told to the tab that applied it |
| “No answer came, so it isn't known whether this was done. *” | only this tab had applied it |
| “No answer came. Try again.” | only this tab had asked |
| “That didn't work.” | only this tab had asked |
| “Nothing was approved. *” | only this tab had applied it |
| `compact *` | what this tab asked for and what it was told stands beside its own button for five minutes (compact.js); a new tab wasn't told |
