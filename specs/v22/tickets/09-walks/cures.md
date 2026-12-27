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

## What goes to the backlog

| Fault | Why it isn't above the bar |
|---|---|
| `R2-9` | A tab that is closed within the five seconds in which nobody can know yet that the server died |
| `R4-6`, `R4-25` | A transcript deleted by hand while the page is open; a new server knows. Nothing is shown that the account may not see |
| `R4-12` | The page of a thread in which no session has begun follows what waits within ten seconds, not within one |
| `R4-10`, `R4-14`, `R4-17` | One word or number of "How it got here" is old until the thread is opened again |
| `R4-13` | "1 selected" beside a draft whose neighbour went: the buttons do what they say |
| `R4-28` | Two changes of access within one second |

Those of the backlog that a cure above mends on its way have their paths moved up all the same.

## In which order

C first: it is the server's side and touches least of what the others need. Then A and B by one builder, one after the other, since both live in `server.js` and the drafts. D, E and F by another one, since they are `live.js`. G with whoever holds `objectives.js` last. Each set: its paths fail before and pass after, `--saved` and `--teeth` run whole, a fresh reader.
