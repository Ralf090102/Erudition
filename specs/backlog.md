# Backlog

What is open and worth keeping, by theme, each thing once. Sorted anew on 2026-12-25 (v22/05): what was done or dropped is out, and git has the old file. The verdict and the evidence for each old entry are in [v22/backlog-judged.md](v22/backlog-judged.md); what is being fixed now is in [v22/backlog-list.md](v22/backlog-list.md) and comes back here if v22 doesn't get to it.

## Waits for a day

- **Before 2027-01-06:** Inputs may leave out sessions whose worktree is deleted. The code places such a folder by its repo's name (`erudition/sessionrepo.py:76`), which speaks against it: count once more before the look at the hints.
- **After 2026-12-30:** declared inputs in area notes, once the hints on real prompts have been looked at.
- **2027-01-02:** count how many digest drafts were discarded and edited (`erudition digest --stats`), then decide whether drafts go straight into the Log, and whether a session gets no draft that did nothing or whose work the day's Log already has. The private harness miscounts trivial sessions, so mend its rule first. (`erudition/digest.py:42` skips only sessions that logged themselves.)
- **After 2027-01-02, if at all:** a daily message with two or three proposals for the next piece of work. First only the message, and a threat model before any reply may start something.
- **2027-02-01:** do the four working rules of v21/17 help? Count the corrections again with `scripts/corrections.py`, over as many days as `specs/v21/evidence/corrections.md` did. A cause that still comes up on more than half as many days as in December gets an automatic check.

## Waits for something else

- **T3 Code:** "Compact now" can meet a question that opens at that moment, and T3 Code's `thread send` can't refuse then. Take it up when it can.
- **The launch:** what a stranger's first run lacks. v22/04 measured it and says what each thing takes ([v22/evidence/stranger.md](v22/evidence/stranger.md), "What a launch needs"); a launch plan cures it (`erudition init`). Three small ones could go before it: `doctor` and `bootstrap` send a new user to each other about the machine's name; neither says what makes a folder a vault; and the `session-start` hook gives nothing outside the vault, without a word.
- **Before strangers install Erudition:** a vault whose config names another `manifest_path` has no accounts, no pin and no mapped projects for `access`, `bootstrap`, `upgrade` and the guard. Support it or take the key out.
- **The first real offboarding:** `erudition scope remove`, a command that takes an account or a zone away. Today it is done by hand.
- **A second provider in use:** its sessions as a source for the page and the digest.
- **A real near-miss:** the guard stops `rm -r`, a dropped database table or a cloud deletion.
- **A vault of 10,000 notes:** the page's server holds a vault in about 8 times its size (264 MB there). A plan of access takes about 3 s at 1,500 notes and 10 zones, 9 s at twice that; the cure is to keep a zone's path in its comparable form (`erudition/access.py:137`).

## The digest

- It sometimes takes a side item or the wrap-up for a session's main work, since the last reply is cut first (`erudition/transcript.py:341`). Needs the private eval to judge a change.
- A next round on its prompt: the outcome says what the result means first, with at most one reference (the owner's preference, 2026-12-11).

- The Story still shows two reads as none: `cat specs/{plan,board}.md` and a `for` loop over files (`erudition/shellfiles.py`). And four rarer texts of T3 Code count as typed prompts: a pull request's watch that Stop ended, a scheduled run's answer above a message, a link that failed or was declined (`erudition/transcript.py`).

## The guard

The user set its rare forms aside on 2026-12-25, but for three that are being closed (v22/08).

- **What it lets through:** a work account's command that reaches the vault by a way the reader doesn't follow: a folder in a variable or a name built from escapes, `git ls-files | xargs cat`, `os.walk` in code, a loop over `ls`, a heredoc behind `caffeinate`, abbreviated options of git, a program it doesn't know (`rclone`, `rga`, `parallel`), a file named inside the language of a program that isn't an interpreter (`sqlite3 ".import …"`, `duckdb`, `psql`, `vim -c`, `sed`'s `r`; the page's own files too), odd Windows spellings such as `C:/../Users/…`, PowerShell built from parts, `fd --base-directory`, a list of files that `tar -T` or a second command reads, a worktree of the vault's repo that lies outside the vault, a loop or a list for `--git-dir` (`for r in ~/code/*/.git; do git --git-dir=$r show; done`), `git stash show` with an option of colour or blanks, `git log --check`, `-p` of `add`, `checkout`, `restore` and `commit`. A module that changes access started by a name put together from parts (`printf 'access_%s' …`). Tried: all pass, as in 0.22.0. The gravest form is code that starts `erudition access approve` as a program of its own with the account taken out of its environment; it needs intent.
- **`tailscale` by a hidden name** (v22/01, judged in three reviews): `$SUDO "$TS" up`, `CMD='tailscale up'; $CMD`, `ssh host <<EOF`, `for h in a b; do ssh $h "$TS up"; done`, `$TS --socket=/x up`, `parallel tailscale ::: up`, `osascript`, `trap`, one string for `node` or `ruby`, `pexpect.spawn('tailscale', ['up'])`. A program put between the two machines that way is still found when a page is opened: the host answers only while Tailscale shows the door as the one handler (01's rule 7), not for a page that is already open.
- **What it refuses without need:** `cd ~/Projects && git clone <url> .`, `rsync -a host:~/ backup/`, `install -d ~/Projects`, `rg -A 2 / src`, counting a vault's notes through `sort`, `awk`, `sed`, `tac` or `tee`, `fd` over the vault, a commit after `cd $X`, and `git diff` in one's own repo after `(cd <vault> && …)`: a `cd` in brackets counts as still in force.
- **What it refuses without need about Tailscale:** where a variable or a helper leaves open what runs and `tailscale up` or the like stands in the same command: a Python heredoc that edits such text and starts something through a helper, `$DRY_RUN git commit -m '… tailscale up …'`, `ssh "$HOST" 'docker compose up -d tailscale web'`.
- **An answer about threads is shown whole** when the filter's hook takes longer than Claude Code's 600 seconds or its shell is killed. `onFailure`, which closes this for commands, can't hide an answer (v22, `evidence/hook-shells.md`); the hook would have to end itself in time.
- **The search of a commit for tokens** doesn't see an alias of git, `git stash pop` or `git apply --index` just before, a UTF-16 file, or a password without a known form.

## Access and notes

- An approval doesn't name every repo that opens: a linked repo's own place outside the projects folder (3 of 260 made-up tables), or one that opens at a later start because the projects folder was away.
- The search for client names misses one written without its space, with `%20` or `&amp;`, with a curly apostrophe or with bold inside.
- **`bootstrap`, as in 0.24.1:** two runs in the same second share a backup's name, so the older state can be lost from it; a killed run leaves its temp file beside the settings, and a file that is read-only leaves one at every run; a read-only manifest is told with Windows' own words and the advice to run again.

## Groups of threads

- One of "3 more open" that is opened by the keyboard doesn't get the focus back on Back: that list is folded again by then.
- In a folded group "Waiting on you" stands under the fullest thread's title, also when another one of the group waits.
- An account that times it can tell that the owner is looking at a page: a quiet thread of the account, whose project has nothing else of the account's on Home, shows its group after 60 s if the owner looks at a page and has a thread of the same project on Home, and after 600 s else. No name and no number is told.
- In the panel a group's name of 30 characters loses its last few at most widths from 700 to 1920 px. The tip has it whole.
- No test sees when a page's goodbye counts as asking for the lists, or when the lists near Home no longer go first.
- After more than ten minutes without T3 Code a group can stay one thread short for up to 18 minutes, not ten: when the first list it didn't give was that of a project which has only that quiet thread in the group. Cure: once T3 Code gives something again, the failure that began the silence is taken back.
- A T3 Code that is gone for good, or too old to know of groups, is asked for as many lists as a good one, up to 136 an hour at about a second of processor time each. Cure: ask less often once a silence has lasted ten minutes, until the first answer.
- Groups can be gone for a moment when a tab comes back after more than ten minutes, if the last list asked for before it was hidden is one that is never given. Cure: count a silence only while lists are asked for.

## The page, by the walker

Each has its path in `scripts/walks/paths/open/`, and why it waits stands in v22's `09-walks/cures.md`.

- **`R1-4`**: the word that the memories are narrowed by goes when the page loads itself anew.
- **`R2-14`**: the owner deletes a memory of an account that just lost its access, and reads "There is no such memory".
- **`R2-16`**: what a server refuses while the page is about to load itself anew is seen by nobody (a draft, day or night).
- **`R2-21`**: Undo of a move puts an objective last when the one after it is in the note twice. What it should do is to be decided.
- **`R2-22`**: day or night chosen in the rail within 150 ms before the page loads itself anew is forgotten.
- **`R4-30`**: "This page reloads once your text is saved" stays for good over a draft that was handled elsewhere.
- **`R4-31`**: "How it got here" misses "declared: always" of a project whose note was held as it was opened.
- **`R4-32`**: Settings and a search don't say that they are old while the approved access can't be read.
- **`R4-33`, `R4-35`**: a thread, a note or a project without a tag whose first answer failed isn't asked for again by itself.
- **`R4-34`**: an Undo whose answers were lost twice was done, and the list of objectives goes on without it.
- **`R4-36`**: what waits for approval has no "See what changes" once the last other account went while "Applied" stands there.
- **`R2-6`, `R2-8`, `R2-9`**: what is sent as its tab closes, and is refused, or meets a net or a server that went away seconds before: no page is left to say so. A draft waits on Home as before.
- **`R4-4`**: a search doesn't follow what changes until its tab is shown again.
- **`R4-6`**: a thread whose transcript was deleted by hand goes on as it was until the server begins anew.
- **`R4-10`, `R4-14`, `R4-17`**: one word or number of "How it got here" is old until the thread is opened again.
- **`R4-12`, `R4-25`**: the server doesn't tell the open page of a thread that something changed when the thread's account lost its access, or when no session has begun in it; the latter looks every ten seconds.
- **`R4-13`**: "1 selected" stands beside a draft whose neighbour went.
- **`R4-28`**: "See what changes", pressed in the very second in which what waits is taken back and comes again, says "Nothing: access is this way already" and stays so.

## Another machine's page

From the security review of v22/01 and 06 and from 06's critic. None of them shows an account more than it may see.

- **A pairing can be ended by a stranger's "no".** A program that stands in the place of the other machine's stopped page and answers "not paired" makes this machine forget the pairing; it has to be paired again. Keeping it isn't enough: Settings offers "Enter a code" only for a machine that isn't paired, and after a real removal there the other machine can't prove itself any more.
- **A program on the same machine can use up a pairing code**, by guessing or by asking for its proofs. The person makes a new code.
- With a stolen copy of the host's file and a changed address in the synced vault, a program can catch the visitor's secret. It opens nothing without the owner's own Tailscale login.
- After the switch is turned off, a tab that is open on the other machine keeps showing what it had, under the banner that says the page doesn't answer. Its login is dead.
- The answer that refuses a stranger of the same tailnet names Erudition in its `Server` header.
- **Codes:** where two tabs at the host each show a code within five seconds, the first keeps showing its own, which is "wrong" at the other machine (the server could give each code an id). A second tab that types the code in once more is told "used already", though the machine is paired. A code half typed for a machine that then leaves the list has no field any more, but a reload still asks about unsaved text.
- **A half-typed inbox line is lost** by Back, then the browser's Forward, then the strip's link; also when the visitor's own login ended meanwhile, and with the scroll position when the way there takes over ten seconds (the last one read in the code, not seen).
- Why a switch couldn't be turned is gone if one leaves the Machines tab before the answer.
- Once the login on the other machine has ended there is a sentence but no link back; the browser's Back needs one press for each view that was opened there.
- **"Look again"** can say "Nothing new." too early: by an answer of `/api/home` from before the press, or by the old document when that answer is an error. And the sentence stays when a page arrives later.
- **"This machine isn't paired any more"** can outlive a new pairing where the visitor couldn't write its file and the pairing was made in another tab; in that case Settings also shows no field for a code until the machine's name is pressed again.
- After signing out at home first, the other machine's page still says that the login at home stays.
- No check sees it when pairing one machine ends another machine's sentence, when Back to `?open=` jumps to that memory, or when a held sync without files is told as one with files.
- "Paired machines" tells days in UTC: before 08:00 in Manila the last use reads as yesterday's (read in the code, not seen).
- **A switch's file that is held just after it changed** (v22's sweep): if another program holds `ui-machines.json` for more than five seconds before the server has read what it says now, the logins of the other machines' open tabs end, and a doctor run at that moment tells them that the page is closed. The next press on the machine's name opens it again; the address comes back with the next doctor run or server start.

## Tests and tools

- Each hook pays for what it imports, most of all on Windows. Measure before the next module joins.
- The page checks run one after another; five parts at once took a quarter of the time (3.9 minutes for 317).
- **On Windows** a test run that crosses midnight can still fail: test files read the day when they are loaded. Elsewhere `tests/conftest.py` sets a time zone that is far from midnight, one of two (UTC and UTC+8). It can't be just any: two tests in `test_gitsource.py` fail from UTC+9 on, three in `test_digest.py` and one in `test_ui_accounts.py` at UTC-8, since they hold a fixed time in UTC against a day.
- **Updates, rare (v22/08 D2):** a hidden tab that never saw the install begin says "stopped" until the server is back; after 90 s without a server the bar says "has stopped" while Home still says "Installing … comes back by itself"; a warning of doctor's that a lowered pin made untrue stays until its next run; a version of the form `0.25.0.dev12` is cut in the sidebar (releases are `x.y.z`); no page check covers the bar "Installing … on <machine>" on another machine's page.
- **A start of the page, rare (v22/08 D3's reader, all as in 0.24.1):** a start that meets a server which is just ending waits 1 to 3 s, since each holds what the other wants (`ui.json` and the start's lock); a server that was told to stop still gives out a login link, so once in 24 tries nobody was left to answer it; a program at the old port that drips its answer holds a start for over 45 s, because `_ask` has a limit for each piece and none for the whole; a server paused for longer than 20 s is joined by a second one, and so is a paused one of another version or a work account's, whose word to stop is lost: with a full queue it isn't told, and else `_control` answers first and stops second, so an asker that has hung up keeps it alive (`session.stopped.set()` in a `finally` gave 5 s and one server where it was 20 s and two). On the Mac a start that waits for the old server's port asks `ps` every 50 ms when that one began, for up to 20 s; once per wait would do.
- **The tests' floor against the real Tailscale (v22/09's eleventh reader):** a server that a test starts through the real command (`tests/test_thread_hook.py`, `tests/test_upgrade.py`, the `wheels` tests, `scripts/attack.py`) has no `tailscale.installed` that says None. Of these `attack.py` alone turns the switch on, with the stand-in in its page's server and a sandbox that starts no real `tailscale`; another that did would start the machine's own. In the page checks Chromium also takes another certificate whose sender adds the run's made-up root to it.
- **A page check that failed twice in one minute, on 2026-12-27, with the Mac under heavy load:** `a_tab_that_closes_before_its_bar_shows_sends_no_key` found the port of a server that it had just killed still held. Not a clash of port ranges, and not a child that the server was starting: 0 of 270 kills of the real server, six side by side. It didn't fail again in 30 runs; if it does, `StandIn` names who holds the port.
- **Two objectives ticked at once on a project's page, as in 0.24.1:** when the list is read for the first tick while the second has no answer, the second box shows unticked for a moment and takes a click. Both are saved. Leaving the project and coming back while a tick is out does the same.
- **Test runs, rare (v22/08 D2):** a test's own background work that runs for over a minute can lose its files; what clears a test's folder changes the mode of an outside file that is hard-linked into it, and of the folder's target when it is itself a link; the page checks' clean-up ends a dead server by its number alone, so after a killed run another program that got the number is ended.
- **On Windows** with very long paths and no `core.longpaths`, the memory mirror keeps old copies; nothing is lost.
- **Pages that stay current, left (v22/08 D1):** a note that is open in the side panel and a work account's open Machines tab don't follow the disk; `look.js` still makes a first request of its own at each page start.
- **And by its reader:** the words that are selected in the title band or the sidebar keep a lost note standing there until the selection ends, and the memories' filter keeps a lost decision while one types in it; a line that is added above moves what one reads down by its height; a search that stays open still lists a note under the name it had. No check sees it when a session's folder is looked up only once, nor when one of the guards against a late answer is taken out (`mark` in `note.js`, `feed` in `objectives.js`, `M.changes`, what waits in `settings.js`): give each a check, or remove those that do nothing.
- **Repairs, rare:** a version that an older Erudition installed is called damaged once if a dependency ever ships with a wrong record; two upgrades at once on a damaged version install it twice; an upgrade started from the page while uv's program is in front puts the launcher back without making the version anew.
- **Files that another program holds** (v22/09, all rare and older than v22): the log of an upgrade loses its earlier lines, a sync forgets that its other step hung lately, a session can be given its hints twice, "no looks for new versions" is passed over once, and the page shows the settings' defaults while their file is held.
- **More of the same, found by v22/09's readers:** `erudition pending` and `resolve_pending` call a draft unknown while its Daily is held; a log line's Daily is begun without its template while that is held; a `git-counted` file that can never be opened again keeps all commit lines waiting until its day is 45 days old; a repo whose `user.email` couldn't be read once loses its commits if the last digest was more than a day ago; a Daily that is a link to a folder or to itself holds every sync, and an account is told of any held sync that "a Daily line needs fixing"; what a digest owes is given up after 45 days without a word, and a project that is renamed loses its owed commit lines; a second server starts on another port while `ui.json` is held; a server that starts while the list of logins is held writes it anew without the earlier ones; and the mirror deletes its copies of a folder that can't be listed.
- **The agents' tools and files that are held** (v22/09, older than v22): `list_pending` leaves out the drafts of a project whose note is held without saying so, and `resolve_pending` calls such an id "not found", after waiting for the note, and writes it into the list of refusals. `append_log_line` ends with an encoder's error for a text with half of a character, and logs nothing.
- **And by its fifth reader:** several Dailies that stay locked cost a digest 5 s each at every run under the vault's lock, so another writer can fail once with "lock held"; a summary that is owed isn't searched again for a word that `deny_terms` got since (the search before a sync reports it); a stand-in line that is owed isn't replaced by the summariser's later; a commit that git can't tell the content of within 60 s (gigabytes of text) keeps its project's commit lines waiting for 45 days; a transcripts folder that can't be listed loses its sessions without a word.
- **And by its seventh reader:** a split or a tree that failed once isn't asked for again by itself when its view was left before the second try; when only the question for news hangs, the page says so after a minute; a roadmap, search or tree that always takes longer than two minutes never comes; "N earlier" does nothing while the page's own try is on its way. An account's drafts of a project whose note isn't UTF-8 are "gone" without a word on Home, a note without read rights is called one that another program holds, and a project folder that can't be listed, also one of another zone, ends each of its draft actions in an error (all three as in 0.24.1 or rarer).
- **And by its eighth reader**, all of them with 0.24.1's fault or a rarer one: what an account lost stays while words are selected in the sidebar or the header band and a text is unsaved (`dropNow` lets go of a selection in the view only); a thread's tab that loads while it is hidden, and whose account loses something before it is first shown, keeps "How it got here" as it was until the thread goes on (`rights` is unknown until the first question); the search box loses its last letters when the page reloads; the bar says "once your text is saved" also when the text's project was the one that was lost; after a restart of the same version each account's page reloads once, and what was unfolded is folded again; the "N earlier" lines of a project grow by a page when rights change. No test sees it when the page keeps only the first hash it heard, or forgets a change of rights beside a new version that came and went.
- **And by its tenth reader:** a compaction can be asked for twice when two answers to the first got lost and something else was changed in between (the page has said by then that it may be done); an objective added again after a lost answer and another change, or a restart of the server, says "Not saved: That objective is already there." and keeps its form open, though the note holds it once; a day or night saved in another tab doesn't end what the rail says of one that wasn't. No check sees it when the same change pressed again while the first is out gets an id of its own, when the answer to an older change ends the newer wish (`changed` in `server.js`), or when a text typed back to what it was during a save counts as saved (`saved` in `state.js`).
- **A page check that failed twice** (v22, beside other long runs): `every_control_there_is_answered` and `the_whole_way_from_the_switch_to_the_other_machines_page` each ended once in Chromium's ERR_TOO_MANY_RETRIES for a font that came through the checks' stand-in for Tailscale. Chromium says so of a request that it began 32 times, and it begins one anew after each certificate error; every request there met at least one. Since 2026-12-27 the checks' browser trusts the stand-in (`Tailnet.browser_args`), so none is begun twice. The failure was never brought about on purpose: if it comes again, that wasn't the cause.
- A settings file that its own owner may not read is refused at each change; 0.24.1 replaced it, with all that it held.
- `uv tool upgrade --reinstall` fails after an install of Erudition's own, and uv names the setting. Belongs in the README's Recovery section.
- A message that a person sent under one of T3 Code's notices, and that has a line "User message:" of its own, is shown and digested from that line on. Cutting at the first such line would cut the notices that quote another agent, which is commoner (v22's sweep).

- **Ticking on a project's page** (v22's twelfth reader): two objectives with the same words, one of them indented: after a tick the other one takes the ticked one's place and looks unticked (0.24.1 ticked the next one there); the answer's line would tell them apart. A second press after 150 ms or more unticks again, as a checkbox does. Undo after leaving the page and coming back leaves the objective among the done ones until the next visit.
- **A project folder that goes away during a review** (the same reader): `resolve_pending` with an unknown id lists each folder three times, and only the third listing survives a folder that is gone; one that is held at that moment alone makes a draft count as gone, and not as unsure. And `health.publish_page` can remove the summary that a first doctor run wrote in the same milliseconds; the next doctor run writes it again.

## Not now, by the user

- Update alerts and one-click install for other projects, a desktop app, and a phone (which needs a way in of its own beside v22's paired machines, and a threat model).
