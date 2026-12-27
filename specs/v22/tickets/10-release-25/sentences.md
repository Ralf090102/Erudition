# Sentences the tickets left for 10

As their builders wrote them; 10 checks each against the code before it goes in. The eleven README sentences that are wrong today are in [stranger.md](../../evidence/stranger.md).

## README

**From the security review of 01 and 06**

- "Who can open it" says that no other computer reaches the page. That stays true only while the switch in Settings, Machines is off: say what changes when it is on.
- "What still gets through" gets a line on another machine's page. Its words wait for the user's decision on the pairing.

**01, at "Who can open it"** (with 06, and only once the user has said yes to the door)

- With "Open this machine's page from your other machines" on, your own machines reach the page through Tailscale, and nobody else does. Each is paired once with a code. A pairing ends after 30 days without use, or when you remove it. Changing access and installing a version stay at the machine itself.
- A work account may read what Tailscale does, and may not change it.
- **06, there too:** Settings, Machines opens this machine's page to your other machines through Tailscale; each is paired once, with a code.

**02, in place of the paragraph "When git-guard itself can't load"**

- When Erudition is broken or missing, a work account's `git-guard` refuses every shell command and its `thread-filter` hides every thread; the refusal says what to run. Accounts set up before 0.25.0 get this with `erudition bootstrap --scope <name>`, which `doctor` and the session start ask for. The personal account's commands run, with a warning.

**02, at `--back`**

- After going back to 0.24.1 or older, the session start asks for that version's `bootstrap`. You needn't run it: the hooks work as they are. If you do, the guard runs twice, which costs time and lets nothing through; the next `bootstrap` of 0.25.0 makes one of the two.

**07, at "Working now"**

- Threads that T3 Code has in one group share one card, with the group's name, how many threads are open, and its fullest thread. Press it to see them all; the page remembers which groups you left open. An account sees only its own threads of a group.
- A thread that works or waits shows a new group within 20 seconds, a quiet one within 70 when its project has something on Home, any other within ten minutes. A hidden tab asks T3 Code for no list.

**07, at `ui-settings.json`**

- the page's settings and the groups left open, per account

**08 part B**

- `zone add` refuses a folder that isn't there; `--allow-missing` says it is meant.
- `access show <account>` names the repos of this machine that are open because no zone claims them.
- `doctor` warns when Claude Code's hooks are switched off or one of ours runs in the background.
- `bootstrap --dry-run` says what would change in each file.
- Files saved with a byte order mark are read; Erudition writes them back without it, except for the deny rules in an account's settings.

**08 part C**, at the guard's list

- Instead of "Listings (`ls ~`, `find ~ -name x`) run, and `cd`, `git -C` and Erudition's own commands may name the vault": Listings (`ls ~`, `find ~ -name x`) run, but not a `find` from above the vault that hands what it finds to a program that shows it (`-exec cat`, `| xargs grep`); `-not -path '*/<the vault's folder>/*'` before the other tests leaves the vault out. `cd`, `git -C` and Erudition's own commands may name the vault; git may show its state and history there (`status`, `log --oneline`, `diff --stat`), and lines of its files only for a file or folder that is named (`git show HEAD:<note>`).
- At the end of the line on access: A command that only names such a module beside the word "python" runs, as a search or a commit message does.

**08 part E** wrote its own sentences into the Recovery section.

**08 part D2**, near "Update on the page"

- The last lines of an upgrade name each account that still needs `erudition bootstrap`, or say that there is nothing to do.

## CLAUDE.md

**01**

- `door.py` is the page's second entrance. The port a request came in at says whether it is another machine's, never a header. A new route goes into `AT_BOTH`, `ONLY_HERE` or `ONLY_AT_THE_DOOR` in `ui.py`.
- Only `tailscale.py` runs `tailscale`, and it changes no entry but the door's. Tests use `ui_world.Tailnet` and `Machines`, never the real one.
- `elsewhere` is said beside the documents, never in one: every viewer of an account gets the same document.

**02**

- An account's `git-guard` and `thread-filter` are written by `bootstrap.scope_hook`, one form for sh and one for PowerShell, and recognised by `_written`. Whoever changes a form keeps the old one there, else `bootstrap` adds a second hook. Every refusal of the guard contains `BLOCKED`: the net takes a 2 without it for a failure. `tests/test_hook_net.py` (marker `wheels`) damages real installs.

**06**

- `machines.js` asks `/api/machines/state` itself, when its tab is loaded, after an action, and every other second while a code is open or a lost answer of the switch is awaited; it is the one timer beside `live.js`.
- A sentence that names a machine goes through `here()`, and joins `IN_SCRIPTS` or `IN_MODULES` in `tests/test_ui_static.py` with its reason. What is done at the host only is text on a page seen from elsewhere (`S.elsewhere`), never a button.
- Checks with two machines use `Two` in `scripts/ui_checks/machines.py`.

**07**

- `threadgroups.py` keeps what T3 Code says of its groups and runs nothing; `T3Lists` in `ui.py` asks for the lists, about a second of processor time each: a new wish for them needs a pace of its own. Only a list that isn't given begins a silence. A viewer's groups are made only from the threads in `Threads.bound_to(view)`. A test that starts a page server sets `T3CODE_CLI_PATH`.

**08 part A**

- A write that checks before it replaces goes through `dailynote.replace_while`.
- What T3 Code writes into a session itself is told by `transcript.is_notice`; `message_of` gives the message under it.
- In "How it got here" a path that begins with `./` is in the thread's own checkout; a path without it is the vault's.

**08 part B**

- A file a person may have saved is decoded with `manifest.text_in` (no byte order mark); what is written back has none.
- Whoever keeps or judges what is in a file reads it with `bootstrap.text_and_bytes`, which raises for one that can't be read; `_read` is only for a text that is rendered anew. `Run.write` takes the bytes that were read.
- `bootstrap` writes the manifest only through `access_plan.write_manifest`.
- A dry run tells keys, counts and hooks, and no value but `vault_path`.

**08 part C**

- Instead of "The checks on the raw text stay, so a new reading only adds refusals": The checks on the raw text stay, so a new reading only adds refusals. The one exception is Python beside a module that changes access: such a command is refused unless every program in it is in `guard._TAKES_TEXT`. A new entry there needs its documentation read (options, config, plugins, hooks, pager) and a row in `tests/test_guard_mentions.py`.

**08 part E**

- `upgrade.MEND` is the one repair that heals every install; the launchers, `bootstrap.UNCHECKED` and `hooks.py` hold it as a text, and a test compares them. uv's cache can be damaged with an install, so whatever is made to repair one goes past it (`--no-cache`).

**08 part D1**

- A name on `changes.Sources.value` stands for one thing in every builder: documents of one moment share it. A new document joins `test_documents_of_one_look_are_what_each_is_alone`.
- The look is followed in every view (`settings.followed`). Home carries `access_mark` and `machines_mark`, which say only that the owner's table or machines may have changed.
- `dropNow` in `live.js` lets go at once of what the viewer may no longer see. The answer to a question for news holds an account's `rights`, a keyed hash of its own ones: when that is another, the page reloads, and until a typed text is saved `drawSoon` waits for no typing (`isOutdated` in `server.js`) and everything told to `live.beside` is asked for again.

**08 part D2**

- `tests/conftest.py` empties a passed test's folders 60 seconds after it, so `tmp_path_retention_policy` isn't set. Use `short_path` for paths that Windows has to open.
- `scripts/ui_check.py` has a second process that deletes its run's folder however it ends.
- What an upgrade says at its end comes from `upgrade.left_to_do`.

## DESIGN.md

**06**

- A page seen from another machine has a strip on top: the host's name, and the link back.

**07**

- Group card: a thread card with a chevron before its name; open, it spans the row and holds its threads' cards on the canvas colour. No divider of its own.

**08 part D2**

- The bar is `panel` with `panel-text` also while an update that this tab saw begin installs.

## From 09 and 03, for CLAUDE.md

- Whoever writes something by what a file of `.erudition/` holds (that file with a change, a note, a commit) reads it with `dailynote.json_to_change`, which waits for a file that another program holds and raises `Held`; `read_json` takes such a file for empty, and is for what is only shown.
- A fault that `scripts/walks/` finds gets a path in `paths/open/` and an entry in `known.json`; its name says rule, view and a cause that `oracle.py` checks, never `*` for a view. Whoever cures it moves its path up to `paths/`: `run.py --saved` is red while an open path holds.
- What a view shows without following it (a roadmap, a tree, a search) is loaded with `read` and its answer told to `live.beside(name, said, load, isWanted, every)`: what the server couldn't give is asked for again, ever more seldom, while the view shows it. `read` gives up after `READ_MS`; `call`, for what a person did, waits.
- `generated_at` is left out of a document's tag: whatever a view shows of the day or of time comes from another part of the document. A view that shows how long ago something was exports `ages()`, else it stands still while nothing changes.
- A reader that found a note and then can't read it raises `reader.unreadable(exc)`, never `NoNote`: the page says "try again" and keeps what it had. `AccountView.projects` leaves out a project whose note can't be read; whoever tells an account that a draft isn't there asks `pending.unread_projects` first.

## After #208 (2026-12-27)

**README**, at "When git-guard itself can't load":

- A work account's command is refused too when its guard hangs or is killed. That needs Claude Code 2.1.295 or newer; an older one runs the command.

**README**, where pairing is explained, and "What it protects against, and what it doesn't" (the user's decision on the pairing):

- After pairing, whatever runs under your login on one machine can open your personal page on the other, also a script that a work account's agent wrote and started: a pairing is kept in a file of that vault, and the guard reads commands, never what a script does. Pair only machines on which you'd leave both accounts alone.

**CLAUDE.md**, at the hooks' form:

- What an account's hook wants beside its command (`onFailure`, `shell`) is part of its form: `_is_as_written_here` compares it, so that `doctor` and `bootstrap` see one that lacks it.
