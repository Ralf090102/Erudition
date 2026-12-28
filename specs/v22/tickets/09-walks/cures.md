# 09 walks: the open faults by cause

The faults are those of [walker.md](../../evidence/walker.md). They are put side by side here (rule 4), so that a cause is cured once. "Bar" is D16's: lost data, a leak, a false "done" and an everyday annoyance are fixed; the rest goes to the backlog with its path. A cure starts from the tree that holds 08's D1 and D2, since both change the same files.

## What is fixed

| Set | Cause | Faults | Cure | Files |
|---|---|---|---|---|
| **A, what the page says before it is done** | "Approved." and "Added to inbox" stand for six seconds before anything is sent, and nothing holds the page back or tells the person if it then doesn't happen | `R1-1`, `R2-1`, `R2-3`, `R2-4`, `R2-6`, `R2-8` | See "Set A" | `state.js`, `drafts.js`, `capture.js`, `toasts.js`, `server.js` (`leave`), `app.js` |
| **B, a change without an answer** | A change is a question that is asked once. When its answer is lost, neither the page nor the person can tell whether it was done, and asked again it meets its own work | `R2-2`, `R2-5`, `R1-3`, `R4-7`, `R4-9`, `R2-10`, `R4-29` | See "Set B" | `server.js` (`call`), `ui.py` (`_answer`), `dom.js` (`editForm`), `note.js`, `objectives.js`, `memories.js`, `settings.js`, `rail.js`, `context.js` |
| **C, a file that is held is taken for one that isn't there** | What reads the vault for the page leaves out what it can't read, and says so in a place that the caller doesn't look at | `R2-7`, `R2-12`, `R4-26`, `R4-18`, `errors-1` | The reader says "can't be read now" in the answer itself, and the page keeps what it had with that sentence. A draft whose project's note can't be read is refused with a reason and stays in the list | `pending.py`, `memories.py`, `memoryuse.py`, `project.py`, `home.py`, `objectives.py`, `format.js` |
| **D, a question that fails once or never ends** | Only `live.js` asks again, and only for the documents a view follows; every other load waits for ever or gives up for good | `R4-21`, `R4-22`, `R4-23`, `R4-24`, `R4-19`, `R4-5` | `read` gives up after 20 s with "no answer". What a view shows beside its documents is told to `live.beside`, so that `live.js` asks again for whatever failed, after 1.5 s and then ever more seldom, up to once a minute | `server.js`, `live.js`, `project.js`, `thread.js`, `peek.js`, `search.js`, `access.js`, `machines.js`, `story.js` |
| **E, what was shown stays although the right to it is gone** | A view waits while a person types, and a panel beside the view isn't asked for again | `R3-1`, `R3-3`, `R3-4`, `R3-5` (`R3-2` goes with D1) | When an account's access has changed, the page doesn't wait: what stands outside the open form is drawn anew at once, and the open note and list are asked for again. **It only takes away sooner what the server already refuses.** The user hears of it before it is merged | `live.js`, `app.js`, `peek.js`, `loadtree.js`, `waiting.js` |
| **F, a day goes by** | A view is drawn when its document changes, and an age changes without one | `R4-16`, `R4-27`, `R4-15` | Home's document names its day, and a view that shows ages is drawn anew once they read otherwise. `R4-15` goes with D1 | `home.py`, `app.js`, `home.js`, `log.js`, `health.js` |
| **G, a text whose note goes** | The edit belongs to a place in a document, and when the place is gone no view shows it | `R1-2` | As drafts do it (`editsWithout`): the view that would have held it shows the text with "This is gone. Your text is still here to copy." | `objectives.js`, `project.js`, `note.js` |
| **H, what the third round found** | Seven causes, each small and by itself | `R2-15`, `R2-17`, `R2-18`, `R2-19`, `R2-20`, `R3-6`, `R3-7`, `errors-3`, and "Compact" on another account's thread | See "Set H" | `pending.py`, `ui.py`, `threadpage.py`, `objectives.js`, `project.js`, `drafts.js`, `format.js`, `settings.js`, `note.js`, `home.js`, `live.js` |
| **I, the switch between machines** | Three causes in what 06 built, and one in how the page asks for news | `R2-23`, `R2-24`, `R2-25`, `R3-8` | See "Set I" | `machines.js`, `live.js`, `door.py` |
| **J, the first hour of the fourth round** | Two causes, each by itself | `R1-5`, `R4-39` | See "Set J" | `objectives.js`, `rail.js`, `app.js` |

`R4-1` to `R4-3`, `R4-8` and `R3-2` were D1's; those, `R2-11`, `errors-2`, `R1-2` and the sets C, D, E and F are cured (`walks.md`). `R4-4` still fails.

### Set A

The six seconds stay, and so do the words: Undo is worth more than the rare case in which the send fails. What changes is what happens then.

1. **Leaving.** The browser asks before the tab closes or reloads when something would be lost: a text stands in the inbox field; a draft was approved in new words and the server hasn't answered yet; or anything is unsent or unanswered while the server is known to be away or the browser says it is offline. With a server that answers, leaving asks nothing, as today: what waits goes out with the page.
2. **A refusal is told where the person is.** When a draft that was approved or discarded isn't in the view that is open, a message says which one and why, and that it still waits.
3. **An account that loses its access** reads beside "This account no longer has access": "What you approved, discarded or added in the last seconds may not be saved.", when there was such a thing. Not "wasn't": it can have got there.

Not kept in the browser's storage on purpose: a program that takes the address of a stopped server could read it there.

### Set B

1. Every change that a person makes carries an id. While it has no answer, the page keeps the id with the path and the words of the change, and the same change asked again carries the same id. It is a new wish once anything else was asked for since, whether the first is still out or not, and a minute later: to drop a wish without a word is worse than to ask twice for what the server knows how to refuse.
2. The server keeps the answers of each login's last 50 changes, in memory, by that id, and gives the same answer again without doing anything. A change whose first asking is still at work is waited for.
3. `call` asks once more by itself when no answer came, as the inbox does today.
4. When there is still none, the words are "No answer came, so this may be saved already" and no longer "Not saved".
5. While a change is on its way its Save is off, and news that shows its own words isn't called another's change.
6. Answers are taken in the order in which they were asked: an answer that is older than what the view shows is dropped.
7. What is typed while an answer is awaited stays: an answer clears only the words that were sent.

An id is no right: the server looks at the login first, as for every question, and an answer is only given again to the login that asked. After a server's restart its memory is empty, and then point 4 is what is left.

### Set H

The last one before the release. Each cure is the smallest that ends its cause, and none shows or allows an account anything more.

1. **A draft whose Daily note is held** (`R2-15`) isn't gone. The answer goes by the look at the notes that didn't find it, and no longer by a second one, for which the note could be free again.
2. **A note that is held** (`errors-3`) is said to be held, also when only the look at its objectives met that: "Another program is writing to the vault. Try again.", and the page asks again.
3. **A refused objective is told where the person is** (`R2-17`, `R2-18`, `R2-19`), as a draft is by Set A's second point. In a view that doesn't show its note, a message at the foot names it by some of its words and says why. In one that does, and where it stands behind "Show all" or in a closed group, the same words stand under the list. A project's page without any objective left says it too.
4. **"Not a colour" stays** (`R2-20`) when the save of the word before is answered. That this one failed is told before it.
5. **The way back keeps an address and no title** (`R3-7`). A note is named there by its file, as a project is: the word that the address holds, and that the heading of a refused note has already.
6. **The card that a text keeps on Home** (`R3-6`) goes on without its project and its chart once the account may see something else. The text stays, and can still be sent.
7. **"Compact" on Home** stands only on a thread of the viewer's own account, as on the page of a thread. The server never compacted another one's, in 0.24.1 either.

What it costs: the way back to a note always says its file's name, where it had said the note's title. For most notes both are the same. A title for as long as the page holds the note was tried first: the same tab said another word after a reload, which the walk found (rule 4).

### Set I

1. **"Try again" does again what failed** (`R2-23`), whatever the switch says by then. A switch that is off with an entry of Tailscale left over still has "Turn it off again".
2. **"Pair" reads the text at the press** (`R2-24`), as every control does that keeps the focus over a drawing.
3. **The other machines hear of it** (`R2-25`) as soon as a switch that couldn't be saved as off is saved.
4. **A question for news that is refused for another reason than the last one loads each document once more** (`R3-8`), so an account's view says that it isn't up to date. For the same reason it is loaded once, as before. It only takes away sooner what the server already refuses. The user hears of it with the release.

### Set J

What the first whole hour of the fourth round found on the page that ships.

1. **What a form sent and nobody heard of** (`R1-5`) counts as typed until a save is heard or the form is closed, whatever the note shows meanwhile: the line may go again, its whole note, or while nobody looks. The browser then asks before the tab goes, as in 0.24.1.
2. **That this machine's server was gone** (`R4-39`) is no longer said beside another machine's name once it is back.

## What goes to the backlog

| Fault | Why it isn't above the bar |
|---|---|
| `R2-9` | A tab that is closed within the five seconds in which nobody can know yet that the server died |
| `R4-6`, `R4-25` | A transcript deleted by hand while the page is open; a new server knows. Nothing is shown that the account may not see |
| `R4-12` | The page of a thread in which no session has begun follows what waits within ten seconds, not within one |
| `R4-10`, `R4-14`, `R4-17` | One word or number of "How it got here" is old until the thread is opened again |
| `R4-13`, `R4-41` | "1 selected" beside a draft whose neighbour went, in a thread and on Home: the buttons do what they say |
| `R4-28` | Two changes of access within one second |
| `R1-4` | One word to type again, and only when the server of a work account begins anew |
| `R2-14` | An account that lost its access in the same moment. Nothing is deleted, and the memory stands in the list as before |
| `R2-16` | A server that begins anew within the six seconds to undo. The draft waits on Home as before |
| `R2-21` | Needs an objective whose neighbour is in the note twice. What Undo should do then is the user's to decide |
| `R2-22` | A choice within 150 ms before the page loads itself anew: one press again |
| `R4-30` | A new version and a draft that was handled elsewhere, both while it is edited. The text stays, to copy or to drop |
| `R4-31` | One word of "How it got here", until the thread goes on |
| `R4-32` | An access file that can't be read any more, after a restart. What stays there is what the account was shown before |
| `R4-33`, `R4-35` | A thread, a note or a project that is gone, and whose first answer failed as well: "Try again" helps |
| `R4-34` | Two answers lost one after the other. The note is right, and the list too once the view is loaded anew |
| `R4-36` | A change of access while "Applied" stands there: leaving the view and coming back helps |
| `R4-37` | A work account's tab, open on this one part of Settings while the owner turns the switch. It says "Off." of a page that is on, and showing the tab again helps. Telling it at once needs a mark that every account's document of Home has |
| `R4-38` | The list of what a summary leaves out fails to load just as the thread is left. "Try again" stands there and helps |

Those of the backlog that a cure above mends on its way have their paths moved up all the same.

## In which order

C first: it is the server's side and touches least of what the others need. Then A and B by one builder, one after the other, since both live in `server.js` and the drafts. D, E and F by another one, since they are `live.js`. G with whoever holds `objectives.js` last. Each set: its paths fail before and pass after, `--saved` and `--teeth` run whole, a fresh reader.
