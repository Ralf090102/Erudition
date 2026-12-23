# Sentences the tickets hand to this release

Each builder returns what README, DESIGN and CLAUDE.md need; the release ticket edits them in.

## 01 address

**README**

- The page keeps one address per vault (`.erudition/ui-address.json`), and a tab stays logged in for 7 days, also when the server restarts. A login counts only at the address it was made at: when another program holds the port, the server takes the next free one and tabs log in again. Only hashes of the keys are on disk.
- When the server stops, the tab says so and comes back by itself. It sends its key only to a server that has just proved it knows the login, and a tab that closes or reloads never sends it, so another program at that address doesn't get it.
- Not protected against: a program that runs as your own user, which can read the logins file; the text (not the key) that a tab sends as it closes, in the seconds before it noticed that the server stopped; and a hostile program that held the address while no server ran and whose page was opened there. That one can keep a key from the tab's storage, or a script in the browser (a cached file or a service worker), until the server is at that address again.
- What such a program can catch from a tab that closes is a value for the goodbye. With it, it can add a line to the inbox, and approve or discard a draft whose text it knows, for up to 7 days and at that address only.
- A server started for a thread stops 8 hours after its last use. One started with `erudition ui` ends as before.
- `erudition upgrade` stops the page's server before it installs and starts it again afterwards, for the same account.
- After an update the page reloads by itself, once no text you typed is unsaved.

**DESIGN**

- The bar at the top is `error` when Erudition has stopped or another program has its address, and `panel` with `panel-text` when it was updated and waits for your text.

**CLAUDE.md**

- `/api/hello` is the only route a tab asks without its key; a new request that carries the key goes through `ask()` in `server.js`, which proves the server first. A tab that closes or reloads sends its farewell (`X-Erudition-Leaving`) instead, which the server takes for `_LEAVING` in `ui.py` only.
- `.erudition/ui-logins.json` holds key hashes only, each good at its own `port`, and is written with `_write_private`. Nothing in the browser's storage but the entry `key` may hold the key; `dropKey()` removes it.
- Text a person types is an open edit (`edits` in `state.js`), so the page doesn't reload over it; a new field also goes into `TEXT_OF` in `tests/test_ui_static.py`.
- A test that starts a real server takes its port from `OWN_PORTS` or `keeps_a_port_of_its_own` (`tests/test_ui_server.py`): several suites run on one machine.

## 05 small-fixes

**README**

- Signing out first sends the drafts still held. If one gets no answer within 5 seconds or is refused, the page stays and says so; signing out again leaves anyway. The message goes if the late answer did save the draft. The same when the server doesn't take the sign-out itself: the login then ends by itself within 7 days.
- `[checks] shared_identity = ["acme"]` declares that an account shares the personal git email; `doctor` then reports it as ok.
- The share prescan names every file and folder it couldn't read (over 1 MB, not text, unreadable), the projects folder included, and asks before going on.
- A setting's change record is kept for 90 days after a newer one replaced it. Undo never claims a setting made by hand.
- `redact` also masks keys that begin with `sk_` or `rk_`, after every other rule.
- A work account's MCP server ignores an `erudition.toml` in the working folder; the personal account's still reads it.
- A repo's origin is read without its own `include`, `includeIf` and `insteadOf`; your global rewrites still apply.

**CLAUDE.md**

- Whoever judges a repo by its origin asks `denyrules.origin_of`, never git directly.
- A work account's MCP server takes its config from `from_machine`; only the personal account's reads the working folder.

## 02 changes

**README**

- The page's server keeps what it has read of the vault and reads only the files that changed, so open tabs cost next to nothing.

**CLAUDE.md**

- `vaultscan.py` keeps the vault for the page's process: a reader takes the `scan` it is given and never changes a note in it. Hooks and commands read for themselves.
- `changes.py` keeps the page's documents by viewer and topic. A builder names on `changes.Sources` what it reads before it reads it: a file or folder by its path, everything else by `value`, which is kept per viewer, and every moment its document gets old by the clock. A part that is kept goes through `made`. A builder that catches a part's error reports it with `part_failed`, so the document isn't kept. `tests/test_changes.py` fails on a file that isn't named.
- No document holds an age: it holds the time, and the page says how long ago that was.

## 25 live-page

**README**, in "The page", after "Every view sits in one frame…"

- A page you leave open stays current by itself. Home, a thread and a project show a new thread, a question, a Log line, a ticked box or a server switched off in a terminal within about two seconds. Once a second the tab asks whether anything changed, and loads only what did. Nothing moves while you type, have text selected, hold a button or a key, or have a list open; it is drawn when you let go. If a thread or a project's note goes away while you type about it, your text stays on the page to copy. A tab in the background doesn't ask, and catches up when you come back to it. The Log, Memories, Health, Settings, search, a note and a project's roadmap are read when you open them.

**DESIGN**, in "Motion & Micro-interaction"

- What changes by itself never moves under a person: while one types, selects, holds a button or a key, or has a drop-down's list open, the redraw waits until they let go. A person's own click draws at once. The focus stays on its control, and a message that says the same words is left alone, so a screen reader doesn't read it again.

**CLAUDE.md**

- `live.js` is the one place where the page asks whether anything changed; no view gets a refresh timer. A view that stays current names its documents in `follows(route)` (`name`, `held`, `load`, `lost`) and loads them through `loading(name, read(…))`. `read` is for a document that is only looked at; `call` is for what a person did, and holds back the reload for another version until it is answered.
- A page check that changes an answer on an open page calls `poll(page)` after it.
- A control's `data-k` names what it acts on, so that a redraw finds the same one again; focus that lost its control goes only to a place in `LEADS`.
- `redraw` keeps a focused control with the handler it was drawn with. That handler looks up what it needs when it is pressed, and says so when it is gone.
- A panel keeps the subject it was opened for. What a person typed is compared with `unsaved` / `editsWithout` before it is dropped.
- A loader in `follows` passes on the `limit` it is given.
- Page checks close their tabs with `ends_with` / `close_tab`, and play another version with `another_version`.

## 03 page-speed

**README**, the project page

- "All N" loads the older decisions when you press it.

**README**, Inputs, in place of its last sentence

- The first look reads the transcripts, which can take some seconds. After that the eight sessions written last are read on from where they ended, another one that changed is read again, and while nothing changed the same answer is given. Nothing is written to disk.

**DESIGN**

- A button that loads what it opens reads "Loading" until it is there. A failure is said under the list, which stays.

**CLAUDE.md**

- `scripts/page_speed.py` measures the page's four speed targets; `tests/test_page_speed.py` holds them on a built vault. What `inputsread.py` keeps goes through `changes.Documents`, by viewer.
- What a kept document takes from the disk, an account's rights among it, is asked through `changes.Sources`, so that the next look asks again.

## 04 story-reads

**README**, the Story

- Notes read, notes changed with what changed in them, Log lines, compactions. A `.md` file outside the vault that the session read, with a read tool or a shell command, stands there with its folder and without a link ("Read plan.md · specs/v20"), and as "Searched" when only a search went through it. A shell command's file is listed only when the command and its result leave no doubt that it was read: not one that wasn't there, nor one behind `||` or a test, nor one in a folder the command doesn't spell out.
- "Show commands" adds the shell commands, each where it belongs in time. Those that only look around or do everyday git work wait behind a button at the end of the list ("60 routine commands"), which puts them in their places in muted text. A command that can destroy work, or writes a file through a redirect, is never routine; nor is one that failed, unless it was a search or comparison answering no. A `git checkout` whose result says that files were put back is shown.
- In place of "Notes a subagent or a shell command reads or changes don't show in the story, nor do the commands a subagent runs": Notes a subagent reads or changes, and notes a shell command changes, don't show in the story, nor do the commands a subagent runs.
- A thread without a title is called by the first prompt you typed; a message another thread sent names it only when you typed none.

**README**, on a work account's page

- In Story it is told of a `.md` file outside the vault only when that lies, as its path is written and with the links on it followed, in its session's repo, its Claude folder, or a repo of a zone it may read. Of any other, Story says nothing, not even a count. A command is named by its first part that isn't routine.

**DESIGN**

- **Story:** a file outside the vault is its name in text and its folder muted after " · ", never a link. Routine commands are mono in muted text, in their places by time; the underlined text button that brings them ends the list.
- Text the page didn't write (names, folders, commands, log lines) stands in `<bdi>`.

**CLAUDE.md**

- `filesight.py` says which files outside the vault a viewer may know of, judging a path as written and with its links followed; the Story, What fills it and How it got here ask it, and so does any new place that names such a file.

## 29 own-programs

**README**, where it says what Erudition runs

- Erudition starts `git`, `ssh`, `uv`, `claude`, `gh` and `t3` only from a folder that your `PATH` names in full, never from the folder it happens to run in, so a repo can't bring its own.
- At `summarizer`: its program is a name on the `PATH` or a full path.
- At the config's resolution order: the hooks, and the digest that a session's end starts, read the machine's file and never an `erudition.toml` of the repo.

**CLAUDE.md**

- Whatever starts a program gets its full path from `programs.find` (None when it isn't there) or `programs.require` (fails as the system does; Windows' own programs with `programs.of_windows()`): Windows would run one that lies in the repo a session was opened in (R7 in `tests/test_code_rules.py`). `upgrade.py`'s child can't import it and is given `uv`'s path. The command line begins with `programs.leave_out_the_current_folder()`, so what a started `.cmd` starts in turn isn't taken from there either; a program that is the person's own and outlives Erudition (the browser) gets `programs.environment_given()`. Every start names its stdin: below the MCP server, the inherited one is the client's next request. Python started with `-m` gets `-P`, or it takes the module from that repo on every system. R8 has every start name its stdin.

## 28 guard-reader (only when it ships in this release)

**README**, work accounts, after the access files

- It reads a command as the shell does, including code handed to `bash -c`, `eval`, a heredoc or `tmux`, three levels deep. Code it can't read there (a variable, a substitution, what a program in a pipe makes of it, a quote that doesn't close) is refused when it names something a rule is about; write it without nesting, or as separate commands. It also refuses `erudition ui` with `CLAUDE_CONFIG_DIR` unset or changed, a command that opens the vault's `ui.json` or `ui-logins.json` or its `.erudition` folder as a whole, and one that reads the vault as a whole (`grep -r x <vault>`, `cp -r`, `rg` while standing in it). `cd`, `git -C` and erudition's own commands may name the vault. A command that takes more than about a second to judge is refused. What gets through: a script a command writes and then runs, a copied program, a path or command put together from pieces (`$cmd`, `$P/ui.json`), `xargs erudition` with its words from a pipe, and another language's own environment.

**README**, where the guard is described

- It judges the raw text and the command as the shell composes it, so quotes, a line break or `bash -c '…'` don't hide one. For the personal account the checks on the raw text always run to their end; when the second reading takes too long, the command runs, with a line on stderr.

**CLAUDE.md**

- `shellread.scripts` is the one reader of shell commands: a guard rule takes its commands from `guard.composed_calls` or `shellread.commands` and never parses one itself. The checks on the raw text stay as they are; a new reading goes behind `composed=True`, which the hook asks for only when the raw text shows nothing, so it can only add a refusal.
- `git-guard`'s time limit is held from outside by `hook_guard._in_time`, whatever a rule is doing. A question to git or the disk goes through `guard.asked` (once a judgement, its waiting counted), and a regular expression over a command has to be linear, since nothing can interrupt one: add what it repeats to `REPEATED` in `tests/test_guard_reader.py`.
- A test that runs generated commands in real bash runs them through `in_a_cage` of `tests/test_guard_files.py` (`specs/v21/evidence/cage.sb`), with stand-ins for every program that matters.

## 22 scoped-lint (in whichever release it ships first)

**README, `erudition lint`**

- `erudition lint --scope acme` lints as that work account; in the account's own session, plain `erudition lint` does the same. It reads only the notes the account may read and ends with `as acme: N notes` and the counts. A link it can't resolve is `info` ("can't be checked from this account"), whether the target is hidden or missing; `info` never changes the exit code. Unused resources and images are left out, and L15 names only what could never be an account. A path the account may not read and one that doesn't exist get the same line: `not a note this account can lint`. A work session's Stop reports the same findings for the files the account may write.
- The rule table: L7's level is `warn` (`info` for a work account).
- A note that can't be read is named as `<path>: couldn't be read`, and the run ends with exit 1.
- `bootstrap`, `doctor`, `pending`, `upgrade`, `digest --stats` and a `lint` without `--scope` run as the personal account only where every vault concerned, this machine's and the one the command reads, calls the Claude config folder personal.

**CLAUDE.md**

- A lint rule takes a `lint.Seen` and never reaches the vault itself; a new one gets its row in `HIDDEN` in `tests/test_lint_scope.py`.
