# 04 story-reads

Story shows which `.md` files the shell read, and its commands leave the routine ones out (D8, D9).

## Behaviour

1. **Reads.** When a shell command returns without an error, each `.md` file it read (`shellfiles`, letter case aside) becomes a `read` event at the call's time, beside those of the read tools. `searched: true` when only a search program read it: `grep`, `egrep`, `fgrep`, `rg`, `Select-String`; so does the Grep tool on one `.md` file. `shellfiles.reads(command, cwd, powershell) -> list[Read(path, searched)]` is new and `read_by` stays as it is, on top of it. A command that failed, was refused or runs in the background gives none.
2. **Which files a viewer sees.** A vault note: as today. Any other path: the personal account sees each; another account only a file in its session's repo, in its own config folder, or in a repo of a zone it may read. A file it may not see gives no event at all. The rule moves out of `loadtree._Shown` into `filesight.py` (new), which both use; "How it got here" says what it said.
3. **How it reads.** An event outside the vault carries `path` and `folder`: the folder below its repo (`specs/v20`), the repo's name for a file at its root, else the folder with the home folder as `~`. Past 40 characters the last two parts stand behind "…/". The page: "Read plan.md · specs/v20", the folder muted, no link. A vault note keeps its link to the peek. "Searched" in place of "Read" for `searched`.
   - Reads in a row fold as today, searches with them: "Read 3 files, searched 2", or "notes" when all are vault notes.
4. **Routine commands.** `commands.is_routine(command)`: true when every part of the command names a program of `ROUTINE`, nothing else, and none has a form of the second list, which can destroy work (D9) or hides a write.
   - `ROUTINE`: `ls cat head tail grep egrep fgrep rg find sed awk wc sort cut tr uniq echo printf mkdir cp mv touch chmod ln which pwd date sleep ps jq diff cmp basename dirname realpath stat file tree` and the shell's own words that run nothing; `git` with `status diff log show add fetch pull switch checkout branch merge worktree remote tag rev-parse ls-files blame`.
   - **The second list, never routine:** a redirect to anything but `/dev/null` or a descriptor, `tee`; `sed -i`, `sort -o`; `find` with `-delete`, `-exec`, `-execdir`, `-ok`, `-okdir`, `-fprint` or `-fls`; `awk` with `system`, `getline`, a pipe or a redirect; `git diff --output`; `git checkout` with a path, `--`, `-f` or `--force`; `git switch` with `-f`, `--force`, `-C` or `--discard-changes`; `git branch` with `-d`, `-D`, `-m`, `-M`, `-f` or `--delete`; `git worktree remove` and `prune`; `git tag -d` and `-f`; `git merge --abort`; `git remote` with anything but `-v`, `show` or `get-url`; `git -c`. A `git checkout` is routine only with one word after its options, and that word isn't `.`.
   - A command that can't be read isn't routine.
   - A routine command that failed is shown, unless its last program is one whose exit code 1 is an answer: `grep egrep fgrep rg diff cmp which`, and `git diff`.
5. **What a command is called.** For an account, `named` says the first part that isn't routine (`git add -A && git commit` → `git commit`), and as today when all are. Every word still comes from its lists.
6. **The document.** `story.commands` holds the newest 200 that aren't routine; `story.routine` is how many are. `POST /api/routine {"thread"}` → `{"commands": [...], "more"}`, the newest 200 of them.
7. **The page.** "Show commands" is there when there are any of either kind. Open, the commands stand in their place by time as today; the list ends with a button "60 routine commands", which loads them and puts them in their places in muted text; it then reads "Hide routine commands". Both choices last for the tab.
8. **A thread's title.** A message T3 Code relayed is no longer taken for the first prompt: without a title of its own the thread is called by the first prompt a person typed, and only without one by the relayed text after T3's header.

## States

No commands; only routine ones; a thread of reads only; a routine list that fails to load; night and day; 400 to 1280 px.

## Non-goals

Reads of files that aren't `.md` ("How it got here" has them); a setting for the list; output; opening a repo file.

## Files

**May touch:** `erudition/commands.py`, `erudition/shellfiles.py`, `erudition/sessions.py`, `erudition/threadpage.py`, `erudition/loadtree.py`, `erudition/filesight.py` (new), `erudition/ui.py` (one route), `erudition/ui_static/story.js`, `thread.js`, `thread.css`, `tests/test_commands.py`, `test_shellfiles.py`, `test_sessions*.py`, `test_threadpage.py`, `test_loadtree.py`, `test_filesight.py` (new), `scripts/ui_checks/thread.py`.
**Must not touch:** `shellread.py` (the guard reads by it), `project.py`, `inputsread.py`, `project.js`, `redact.py`.

## Depends on

25. Beside 03 both add a route to `ui.py`: one line each in `_ROUTES`, merged by the coordinator.
