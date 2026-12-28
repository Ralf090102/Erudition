# What the walks found, and its cures (2026-12-27 to )

The faults that the walker found on 0.24.1 stand in [walker.md](walker.md). Here is what became of them. A cured one has its path in `scripts/walks/paths/`, where `run.py --saved` plays it on every pull request.

| Fault | Cause | Cure |
|---|---|---|
| `R2-11`, `errors-2` | Whoever changes a file of the vault's `.erudition/` read it with `dailynote.read_json`, for which a file that it can't open is an empty one, and wrote that back. Seen for the settings of every account; the same lay in the counts, the groups left open, the thread map of all machines, what each account has seen, the ids of captures, the digest's state and the commits it counted | `dailynote.json_to_change` waits for a file that is held, and gives up with its error instead of an empty object. The server answers any such question with "Another program is writing to the vault. Try again." and names no file. `tests/test_written_back.py` holds nine such files, each lost before |
| `R2-7`, `errors-1` | A draft whose project's note can't be read counts as nobody's, and one whose Daily can't be read is no draft at all but a line that says so, which the thread's page drew as a draft and broke on | The server waits for the projects' notes before it calls an account's draft handled, and answers "a note can't be read or written now" while it can't tell. The page draws that line as what it is, and calls no typed text gone beside it |
| `R2-12` | The list of memories leaves out what it can't read, and told nobody; one read at a bad moment stayed so until something else changed | The list says "Not every memory is listed: one can't be read now.", a typed text stays with "It may still be there, but it can't be read now. Your text is kept.", and the list is built again at the next look |
| `R4-26` | The Objectives beside a project were asked for once | 08's part D1: they are followed as every other document |
| `R4-21` | A question that the server never answers was waited for without an end, so the view stood at "Reading…" for good | What is only looked at is given up after 20 s, and asked for again. What a person did has a limit of its own: `R4-29` |
| `R4-22`, `R4-23`, `R4-24` | A note, Home beside a thread and a project whose one load failed said so until something else changed | A load that failed by the server's fault, or got no answer, is tried again after 1.5 s and then ever more seldom, up to once a minute. A failure that names its own tag isn't: its tag changes once it is over |
| `R4-19` | What a view shows beside its document (all decisions, a roadmap, the inputs, earlier activity, how a context came to be, a search) was asked for once | Each such answer is told to `live.beside`, which asks again in the same way while the view shows it. A refusal stands |
| `R4-5` | The inputs and the roadmap of a project that stays open were those of the moment it was opened | They are asked for again once a minute, and nothing is drawn when the answer is the same |
| `R4-11` | Some numbers of "How it got here" rest on what fills the thread, which can be known seconds later, and nothing asked for them again then. Whether it showed hung on the machine's speed: in CI it did, on a Mac hardly ever | That answer is news for "How it got here" too, which is asked for again |
| `R4-16` | The moment at which Home's document was made isn't part of its tag, so after a quiet night the page had nothing to load and stayed at the day before | The document names its day |
| `R4-27` | A view is drawn when a document changes, and an age changes without one | A view that shows ages says them (`ages`), and is drawn anew within ten seconds once they read otherwise |
| `R4-1`, `R4-2`, `R4-3`, `R4-8`, `R4-15`, `R4-18`, `R3-2` | A note, the objectives, the memories and two parts of Settings asked for nothing while they were open | 08's part D1: they are followed as every other document |
| `R1-2` | A text that was typed into an objective had no place any more once its note was gone | 08's part D1: the view shows it with "This is gone. Your text is still here to copy." |
| `R3-1`, `R3-4`, `R3-5` | What an account had lost stood on the page until the person stopped typing, or closed the note beside the view, or opened "How it got here" anew. The server had refused it from the first question on, and the page had no way to tell this news from any other | The answer to each question for news says, to an account only, when its rights are others than before: a keyed hash that names nothing and stays the same when only other accounts' rights change. The page then reloads. Where a text is typed it waits with that, and until then draws every news at once and asks again for what stands beside its documents |
| `R3-3` | After a restart of the server, while the approved access can't be read, no question of an account is answered, and three views went on showing what they had without a word | "Waiting on you", the Log and Health say "Not up to date" with the reason, as every other view does |
| `R2-2`, `R2-5`, `R1-3` | A change was a question like any other, asked once. When its answer was lost, the page took it for not done; asked again it met its own work, and so did the news that came before a slow answer | Each change carries an id. The server does it once for that id and gives the login the same answer again (`Answers` in `ui.py`), and `call` asks once more by itself. The same words are a new wish once anything else was asked for, also while the first is still out, and a minute later: off, on, off within a second kept the first id for the third click, so the page stayed on. With no answer at all the page says "No answer came, so this may be saved already". Until its answer is there a Save does nothing a second time, and an answer clears only the words that were sent |
| `R4-29` | A change was waited for without end: its button stayed busy, and no other version could load | One that has no answer after 12 seconds is given up and asked for once more by its id. A server that is still at it says so after 8 (`Limits.answer_wait`), and then the page asks on, so what honestly takes long (a held file, another program's lock, T3 Code) is never called unknown. One change without an answer is no sign that the server is gone |
| `R4-7`, `R4-9` | Each view took whichever answer came last, and of two that chose day or night only one heard how it ended | Answers are taken in the order in which they were asked (`inOrder` in `state.js`); an older one is dropped and the view read again. Everyone who asked is told |
| `R2-10` | The rail asked for day or night and looked at no answer | It says "Not saved" and why, above the two buttons, where the edge of the window cuts nothing off, until a day or night is saved, wherever that was chosen |
| `R2-3` | What became of a draft was written beside it only, wherever the person was by then | When the draft isn't drawn in the view that is open, a message at the foot names it by a few of its words and says why, and that it still waits, or that it is gone, with the text to copy when words were typed for it |
| `R1-1`, `R2-4` | Three places asked, each for itself, whether something would go with the page, and none knew of the inbox field, of a draft on its way or of a server that is away | `wouldLose` in `state.js` is the one place: a module says of what it holds whether a person's words stand nowhere else and whether something waits. The browser asks before such a page goes |
| `R2-1` | A tab that is shut out drops everything at once and unasked, as it must, and said nothing of what it still had to send | One sentence more, without a name or a word of the vault: that it may not be saved, since an answer can have been on its way |
| `R2-15` | The server did look whether a Daily couldn't be read before it called a draft gone, but by a second look at the notes: when the other program had let go by then, nothing was unread and the draft was gone | The look that didn't find the draft says itself what it couldn't read (`hold_for_unread` in `pending.py`), for the owner and for an account |
| `errors-3` | A note comes with its objectives, which are read by themselves. The first had an answer for a note that is held and the second had none, so the error came through as a 500 | Both end in the same answer (`_note` in `ui.py`), which the page takes for "ask again" |
| `R2-17`, `R2-18` | Why a tick, a move or a rewording failed was kept for the view that shows the objective, and going back there drops it | When the note's list isn't in the view that is open, a message at the foot names the objective and says why (`change` in `objectives.js`, `tick` in `project.js`) |
| `R2-19` | The list took what stands behind "Show all" for shown, so the refusal was written beside an objective that nobody sees | What is out of sight, a closed group too, has its refusal under the list, with the objective's words (`block` in `objectives.js`) |
| `R2-20` | The answer to a save writes into its row whatever stands there by then | It writes over its own "Saving" only. A failure stands before what was said since (`settle` in `settings.js`) |
| `R3-7` | The way back was kept with its name in the browser's history, which outlives the page and knows nothing of an access | Only the address is kept, and a note is named by its file, as a project is (`placeOf` in `note.js`) |
| `R3-6` | The card that a typed text keeps on Home was the row as it came last, whatever was lost since | Once the account may see something else it goes on without its project and its chart (`onPanel` in `home.js`). The page draws once as soon as it hears that the rights are others, also when no document changed (`compare` in `live.js`) |
| `R2-23` | "Try again" beside the switch turned it on wherever no entry of Tailscale was left over, also when it was turning it off that had failed | It does what failed once more (`tried` in `machines.js`) |
| `R2-24` | A pressed button keeps its form over a drawing, and the form gets a new field. "Pair" went on reading the old one, which was empty | It looks the text up when it is pressed (`pair` in `machines.js`) |
| `R2-25` | The other machines were told of the switch while its file still said "on", since another program held it. The server saved the switch later and told nobody | It tells them then (`settle` in `door.py`) |
| `R3-8` | A refused question loads each document once, and then not again until one is answered. When the reason was another one by then, nobody looked | Another reason loads each once more (`refused` in `live.js`) |

**What its reader found (critic 1, 2026-12-27), of the same cause, all of it older than v22.** A file that is only read can cost as much, where something else is written by what it said:

| Place | What one failed read led to | Now |
|---|---|---|
| The digest's state, as a digest begins | A draft that was discarded came back | Nothing is digested, and the run says why |
| The record of a merge that was cut off | Half a note was committed and pushed as synced | The sync fails and says so, and the next one undoes the merge |
| The record of a memory mirror | A memory that was deleted in the vault stayed in the mirror for good | The mirror is left alone until the next run |
| The port that a page keeps | Another port was kept, so open tabs lost their server | That port is used once and not kept |
| The size at which an account's contexts compact | An older one replaced it | It stays |

And the cure itself had one fault: every `PermissionError` was called "Another program is writing to the vault", a folder without rights too, for which trying again never helps. Only `dailynote.Held` is told so now. Drafts that were decided while the digest's state was held are answered as decided, with a warning that they may be drafted again; before, the first one was gone and the page said that nothing was done.

**What the second reader found (critic 2, 2026-12-27).** A digest that couldn't open a file said so, and still told the next one to begin after it:

| Place | What one failed open led to | Now |
|---|---|---|
| The commits counted for a day (by the cure itself) or a Daily (older than v22), during a digest | The session or the commits of that time never came to a Daily | See below |
| A new Daily, as a sync searches it for secrets (older than v22) | It was committed without a search | Nothing is committed, and the sync says which note it can't read |

Three smaller ones went with them. A digest whose state is held at its end says so in place of a traceback. Drafts of several days wait once for the digest's state, since every other writer waits meanwhile, and only the untold ones are named. A limit that is only looked at waits for nothing.

**What the third reader found (critic 3, 2026-12-27).** The first answer to that table was to let the next digest begin where the failed one did. So one Daily that stayed unreadable kept every later day's commits out, and had its session summarised again at each run, for money. Now the digest keeps in its state what it owes, by name: a session by its transcript, a commit line by its day and project. Everything else goes on as if nothing had failed, a session's Daily is read before the summariser is asked, and what is owed is tried at each run for 45 days, which is as long as counted commits are kept and shorter than a decided draft is remembered. A Daily that failed isn't tried again in the same run. Owed are also:

- a transcript that couldn't be opened, which counted as one without prompts (older than v22),
- the commits of a repo whose `git log` failed, which came back only if the last run was less than a day ago (older than v22),
- a Daily that isn't UTF-8, until somebody mends it (older than v22).

**What the fourth reader found (critic 4, 2026-12-27).** A Daily that can be read and not replaced, as when a program on Windows has it open, let the summariser be paid at each run all the same. What it said is kept with what is owed now, until it stands in the Daily or the session goes on. And while one repo of a project failed for good, lines of its other repo that a person had deleted or reworded came back: a line from before the usual two days is written only if it was itself owed, or if a commit was found for it that wasn't counted before.

**What the fifth reader found (critic 5, 2026-12-27).** Half of a character, as a reply that was cut can end in, can't be written as UTF-8. That failure counted as the Daily's, so one such summary kept its whole day out for 45 days, which no version did before. Only what fails to be read or replaced counts as the Daily's now, and every draft is cleaned of such halves. The reader broke the code in 21 places, and 19 were seen; the other two are about speed.

**What the sixth reader found (critic 6, 2026-12-27).** Two places on the reading side still called something gone that was only held, both older than v22:

| Place | What one failed read led to | Now |
|---|---|---|
| An account's drafts, on Home and beside a thread | The drafts of a project whose note is held weren't listed, and nothing said so | "Couldn't read the note of …" stands in their place |
| A project's page, its roadmap, inputs and decisions, and a tick | "There is no such note", for the owner too, and the page let go of what it had | "Try again", and the page keeps what it had |

Such a note is named only to an account that may read it; one that may only log there reads "Couldn't read a project's note". A held note of a project that it may not log to is waited for by nobody and changes no answer. An id that can't be judged for that reason isn't written into the list of refusals. This page had said that a line which an agent logs is cleaned of half characters as well: it isn't, and what the agents' tools do in these cases stays in the backlog.

**What the person still isn't told.** `R2-6`: a draft that was approved as it stands goes out as the tab closes; when the server refuses it then, no page is left to say so, and the draft waits on Home as before. With words of the person's in it the browser asks first. `R2-8`: a net that went away in the last second, which neither the browser nor the page knows of.

**What the walker missed here** (a message that comes and goes within one long step, a refusal taken for another objective's, a tab that goes although the browser had asked, and what a tab says that was shut out) it has learned since, in 03's third round ([walker.md](walker.md)).
