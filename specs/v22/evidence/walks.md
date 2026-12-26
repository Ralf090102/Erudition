# What the walks found, and its cures (2026-12-27 to )

The faults that the walker found on 0.24.1 stand in [walker.md](walker.md). Here is what became of them. A cured one has its path in `scripts/walks/paths/`, where `run.py --saved` plays it on every pull request.

| Fault | Cause | Cure |
|---|---|---|
| `R2-2`, `R2-5`, `R1-3` | A change was a question like any other, asked once. When its answer was lost, the page took it for not done; asked again it met its own work, and so did the news that came before a slow answer | Each change carries an id. The server does it once for that id and gives the login the same answer again (`Answers` in `ui.py`), and `call` asks once more by itself. With no answer at all the page says "No answer came, so this may be saved already". Until its answer is there a Save does nothing a second time, and an answer clears only the words that were sent |
| `R4-21`, for changes | A change was waited for without end: its button stayed busy, and no other version could load | One that has no answer after 12 seconds is given up and asked for once more by its id. A server that is still at it says so after 8 (`Limits.answer_wait`), and then the page asks on, so what honestly takes long (a held file, another program's lock, T3 Code) is never called unknown. One change without an answer is no sign that the server is gone |
| `R4-7`, `R4-9` | Each view took whichever answer came last, and of two that chose day or night only one heard how it ended | Answers are taken in the order in which they were asked (`inOrder` in `state.js`); an older one is dropped and the view read again. Everyone who asked is told |
| `R2-10` | The rail asked for day or night and looked at no answer | It says "Not saved" and why, under the two buttons |
| `R2-3` | What became of a draft was written beside it only, wherever the person was by then | When the draft isn't drawn in the view that is open, a message at the foot names it by a few of its words and says why, and that it still waits, or that it is gone, with the text to copy when words were typed for it |
| `R1-1`, `R2-4` | Three places asked, each for itself, whether something would go with the page, and none knew of the inbox field, of a draft on its way or of a server that is away | `wouldLose` in `state.js` is the one place: a module says of what it holds whether a person's words stand nowhere else and whether something waits. The browser asks before such a page goes |
| `R2-1` | A tab that is shut out drops everything at once and unasked, as it must, and said nothing of what it still had to send | One sentence more, without a name or a word of the vault |

**What the person still isn't told.** `R2-6`: a draft that was approved as it stands goes out as the tab closes; when the server refuses it then, no page is left to say so, and the draft waits on Home as before. With words of the person's in it the browser asks first. `R2-8`: a net that went away in the last second, which neither the browser nor the page knows of.

**What the walker misses.** A message at the foot stands for six seconds. One that comes and goes within one long step isn't heard, so "Already handled elsewhere: …" about a discarded draft was reported as a false "done" (seed `answers-1`, also on the old page). And it takes the refusal of one objective for that of another whose answer is still on its way (`R2-5`, which stays open for that alone).

**What the walker has to learn for `R2-1`, `R2-4` and `R2-6`.** It holds a word that was said before the tab went, although the browser had asked and the person went all the same, and it doesn't read what a tab says that was shut out. With these three lines in `oracle.py` the three paths hold on the new page and still fail on the old one:

- in `Judge._claims`, what was said ends with `[look.out, look.text if self.place(look) == "out" else ""]` in place of `[look.out]`;
- in `Judge.leaves`, once `is_asked`, the tab's claims but for "sign out" are dropped;
- there too, what was typed goes when `is_asked or not one.is_sent`.
