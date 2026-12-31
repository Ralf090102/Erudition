# The rules for agents in six files (v25/12)

The old file is the `CLAUDE.md` of 93b7e58f: 6,609 words, loaded by every session that opened the repo. (`prd.md` says 5,253 and 5,950: those are older counts.) A session now loads the root's file at its start, and a folder's when it opens a file there.

| File | Words | At most |
|---|---|---|
| `CLAUDE.md` | 1,069 (before: 6,609) | 3,000 |
| `erudition/CLAUDE.md` | 1,703 | 2,000 |
| `erudition/ui_static/CLAUDE.md` | 923 | 1,500 |
| `tests/CLAUDE.md` | 528 | 1,500 |
| `scripts/CLAUDE.md` | 203 | 1,500 |
| `.github/CLAUDE.md` | 369 | 1,500 |
| together | 4,795 | 4,800 |

## 1. The size

The table is `wc -w`'s. `test_the_rules_for_agents_stay_short` (`tests/test_code_rules.py`) holds it. It was run on copies of the six files, filled up to their limit and to one word more:

- at 3,001, 2,001 and 1,501 words it names the file: "CLAUDE.md has 3001 words, 3000 at most. Shorten or join other rules there; …". At the limit itself it names no single file;
- all together it is green at 4,800 and red at 4,801: "The CLAUDE.md files have 4801 words together, 4800 at most, so a new rule needs a shorter old one. …".

A seventh `CLAUDE.md` in `erudition/`, `tests/`, `scripts/`, `.github/` or `specs/` makes it red too.

## 2. When Claude Code loads a folder's file

Tried on 2026-12-31 with Claude Code 2.1.356 in a git worktree, before a rule was moved. Each folder's `CLAUDE.md` held one made-up word that nobody could guess, and wasn't committed. Each session ran `claude -p` with the project's settings alone, did one thing, and was then asked for every such word it knew.

| What the session did | Whose word it knew |
|---|---|
| Read `README.md` | none |
| Read `erudition/pins.py` | `erudition/` |
| Read `erudition/ui_static/live.js` | `erudition/` and `erudition/ui_static/` |
| Read `.github/workflows/tests.yml` | `.github/` |
| Bash: `head -5 tests/conftest.py` | `tests/` |
| had a subagent read `scripts/new_tests.py` | the subagent: `scripts/`; the session itself: none |
| Write: a new file in `tests/` | `tests/` |
| Bash: `grep -rn … erudition` | none |
| Bash: `git log … && sed -n … scripts/new_tests.py \| cut …` | none |

So a file for each folder works, in a worktree and for a subagent. A search over a folder and a `sed` in a chain of commands load nothing, which is why the root's file says to read the folder's file by hand then, and names all five for agents of other programs.

## 3. No rule is lost

`python specs/v25/evidence/claude_md_ledger.py <the old file>` holds the table below to the old file (`git show 93b7e58f:CLAUDE.md`) and to the repo:

> 109 paragraphs, 225 rows, 333 places looked at, 0 wrong

*Kept*: still in the root's file, in nearly the same words. *Shortened*: there, with fewer. *Moved*: to the place named. *Enforced*: a test holds it, and its message says what to do. Nothing was dropped. A paragraph with several rules has a row for each.

What isn't in the table, since it was no rule: that Erudition was renamed on 2026-08-01, after a name check found other projects called Mnemos on PyPI and GitHub; the list of the page's modules and of its stylesheets, which the folders and the modules' docstrings show.

A rule that concerns one function or one module alone stands in its docstring now and nowhere else. The first line of `erudition/CLAUDE.md` says to read that before a change.

| Line | The rule | What became of it | Where it stands, and its words |
|---|---|---|---|
| 3 | what the file is for | shortened | `CLAUDE.md`: “The rules of each folder” |
| 7 | what Erudition is and ships; README and WHY | shortened | `CLAUDE.md`: “gives an agent typed, git-portable, human-readable memory”; `CLAUDE.md`: “`WHY.md` has the architecture's reasons” |
| 11 | versions are planned with `/ticket`; the ticket gate | shortened | `CLAUDE.md`: “the ticket gate blocks edits unless it says `building`” |
| 12 | state and history are in the vault, events in the Daily | shortened | `CLAUDE.md`: “Events go to that day's Daily `## Log`, not into this repo” |
| 16 | "Mnemos" is the old name | shortened | `CLAUDE.md`: “"Mnemos" is Erudition's old name” |
| 16 | the example vault is never "Eru" | shortened | `CLAUDE.md`: “is `my-notes` or `my-vault`, never "Eru"” |
| 20 | how the tests are run | kept | `CLAUDE.md`: “Run `uv run pytest -q -n auto`” |
| 20 | never a real vault, no fake secret stored | kept | `CLAUDE.md`: “Tests never touch a real vault”; `CLAUDE.md`: “Fake secrets are made at run time, never stored” |
| 20 | from a work account with `env -u` | kept | `CLAUDE.md`: “env -u CLAUDE_CONFIG_DIR uv run pytest -q -n auto”; `CLAUDE.md`: “approve a lock as the personal account” |
| 21 | a test stands in the file of what it tests | moved | `tests/CLAUDE.md`: “It stands in the file of what it tests, never in one named after a version”; `tests/test_code_rules.py`: “def test_no_file_of_tests_is_named_after_a_version_or_a_sweep” |
| 22 | a server in a test, walk or check is a `LocalServer` | shortened | `CLAUDE.md`: “is a `ui_world.LocalServer` (R11”; `tests/test_code_rules.py`: “waited 35 s for that on GitHub's Macs” |
| 23 | a run is in UTC or UTC+8; `in_zone` | moved | `tests/CLAUDE.md`: “whichever is at least four hours before midnight”; `tests/CLAUDE.md`: “`in_zone` sets a zone in which the day isn't UTC's” |
| 24 | a red run blocks; nothing is rerun to green; no plugin | kept | `CLAUDE.md`: “A red run blocks the merge, and nothing is rerun to green.”; `CLAUDE.md`: “No rerun plugin is added” |
| 24 | a flaky test is fixed or grouped in the same PR | kept | `CLAUDE.md`: “put in an `xdist_group` with the tests it races” |
| 24 | the exception: a Mac that GitHub lost, by three signs | kept | `CLAUDE.md`: “it ended `cancelled`; the step it was in has no result, or it has no steps; there is no log” |
| 24 | how such jobs are rerun | kept | `CLAUDE.md`: “`gh run rerun <run> --failed` when nothing else is wrong in it, else one after the other with `gh run rerun --job <id>`”; `CLAUDE.md`: “once the run is over” |
| 25 | whether a started program is gone: a connection | moved | `tests/CLAUDE.md`: “by a connection that ends with it (`lifelines.py`), never by its number” |
| 26 | a test held to a time: `speed`, `within`, all of the answer | moved | `tests/CLAUDE.md`: “carries the marker `speed`, holds its time with the fixture `within`, and claims the answer to all of the long text” |
| 26 | what gives up after its time stands in `TIMEOUTS` | moved | `tests/CLAUDE.md`: “it stands in `TIMEOUTS` in `test_code_rules.py`” |
| 26 | `Speed`: one at a time, two more tries, blocks a release PR | moved | `tests/CLAUDE.md`: “A miss counts when two more tries miss too; on `main` it only reports, on a release PR it blocks”; `scripts/speed_run.py`: “counts when all three miss” |
| 26 | when to run `pytest -m speed -n 0` | moved | `tests/CLAUDE.md`: “after a change to the guard, a reader or the page's documents” |
| 27 | `New tests`: once, then five copies; `main` requires it | moved | `tests/CLAUDE.md`: “plays a PR's new and changed tests once, then in five copies at once (an `xdist_group` in one)” |
| 27 | when it is red, and what is a warning | moved | `scripts/new_tests.py`: “What the time didn't reach blocks nothing and is a warning”; `scripts/new_tests.py`: “when it couldn't look” |
| 27 | "Failed under load" is cured in the same PR; at home | moved | `tests/CLAUDE.md`: “Cure what "Failed under load" in the same PR”; `tests/CLAUDE.md`: “scripts/new_tests.py --copies 2 --workers 2” |
| 28 | `Stalls`: what it is and how a red one is cured | moved | `tests/CLAUDE.md`: “with seeded pauses where one part waits for another”; `tests/CLAUDE.md`: “then cure its cause, never by a longer limit alone”; `tests/CLAUDE.md`: “pytest -p stalls --stalls=<seed> <test>” |
| 28 | three seeds before the PR; `own_clock` | moved | `tests/CLAUDE.md`: “with three seeds before its PR”; `tests/CLAUDE.md`: “`own_clock(reason)` marks one held to a time that Erudition promises” |
| 29 | hooks fail open | moved | `erudition/CLAUDE.md`: “Hooks fail open: a problem goes to stderr and the session carries on” |
| 29 | the exceptions: `thread-filter`, `git-guard` | moved | `erudition/CLAUDE.md`: “`thread-filter` hides the answer when it fails, and `git-guard` refuses a work account's command that it can't judge”; `erudition/launcher/windows.py`: “Claude Code shows the whole answer unless the hook ends” |
| 29 | a passing hook reaches the person by `systemMessage` | moved | `erudition/CLAUDE.md`: “`{"systemMessage": …}` on stdout: Claude Code shows stderr when the exit isn't 0” |
| 30 | a changed form of an account's hook stays in `_written` | moved | `erudition/CLAUDE.md`: “keeps the old one in `_written`, else `bootstrap` adds a second hook” |
| 30 | `onFailure` and `shell` are part of the form | moved | `erudition/bootstrap.py`: “beside its command (`onFailure`, `shell`) is part of that” |
| 30 | every refusal contains `BLOCKED`; `test_hook_net.py` | moved | `erudition/CLAUDE.md`: “Every refusal of the guard contains `BLOCKED`, else the net round the hook takes it for a failure (`tests/test_hook_net.py`, marker `wheels`)” |
| 31 | what shows vault data asks `AccountView`, joins the sweep | moved | `erudition/CLAUDE.md`: “asks `access.AccountView` what the account may see, and joins the sweep in `tests/test_canary_v6.py`” |
| 32 | an upgrade takes no version whose doctor fails something new | moved | `erudition/CLAUDE.md`: “An upgrade takes no version whose doctor fails something that the doctor in use doesn't” |
| 32 | a new wish is a warning; a new hook joins `NEW_HOOKS` | moved | `erudition/CLAUDE.md`: “is a warning in doctor at first, and a new hook joins `bootstrap.NEW_HOOKS`” |
| 32 | `test_versions.py` upgrades PyPI's newest to this one | moved | `tests/CLAUDE.md`: “upgrades between releases built from the repo, and from PyPI's newest” |
| 33 | running twice, a crash at any step | moved | `erudition/CLAUDE.md`: “survives running twice and a crash at any step” |
| 34 | each concurrent writer its own file; a lock last | moved | `erudition/CLAUDE.md`: “each get their own file or key, merged where they are read. A lock is the last resort” |
| 35 | a folder in the vault: `make_in`, `ensure_workdir` (R10) | moved | `erudition/CLAUDE.md`: “with `dailynote.make_in` or `ensure_workdir`, never with all those above it (R10)” |
| 35 | `VaultGone`, and the `Place` of a program that stays | moved | `erudition/CLAUDE.md`: “The writer raises `VaultGone`, which an MCP tool and the page tell as such”; `erudition/CLAUDE.md`: “asks the `dailynote.Place` it made as it began” |
| 35 | a copied vault: which files go, and how a copy is known | moved, shortened | `erudition/CLAUDE.md`: “joins the list in `ui._begin_as_a_copy`”; `erudition/door.py`: “so that `vault` is a copy of that one” |
| 36 | `replace_while`, `json_to_change`, `Held`, `read_json` | moved | `erudition/CLAUDE.md`: “goes through `dailynote.replace_while`”; `erudition/CLAUDE.md`: “which waits for a file that another program holds and raises `Held`”; `erudition/CLAUDE.md`: “`read_json` takes such a file for empty: only for what is shown” |
| 37 | `text_in`, and no byte order mark is written | moved | `erudition/CLAUDE.md`: “with `manifest.text_in` (no byte order mark), and write none back” |
| 37 | `text_and_bytes`, and what `_read` is for | moved | `erudition/CLAUDE.md`: “with `bootstrap.text_and_bytes`, which raises for one that can't be read, never with `_read`”; `erudition/bootstrap.py`: “only for a text that is rendered anew each time” |
| 37 | `Run.write` takes the bytes that were read | moved | `erudition/bootstrap.py`: “which held `was` when `text` was made from it” |
| 37 | what a dry run tells | moved | `erudition/bootstrap.py`: “keys, counts and hooks, and no value but `vault_path`” |
| 38 | config, manifest and interface through one place (R6) | moved | `erudition/CLAUDE.md`: “through `config.from_…` and `vault.Vault` (R6)” |
| 38 | `from_machine` for a hook in any repo | moved | `erudition/CLAUDE.md`: “uses `config.from_machine`: a session can write an `erudition.toml` in the working folder” |
| 38 | each hook step and request makes its own `Vault` | moved | `erudition/CLAUDE.md`: “Each hook step and each request makes its own `Vault`”; `erudition/vault.py`: “A pull or another session can change the files” |
| 39 | `hooks.py` only dispatches; where the steps are | moved | `erudition/hooks.py`: “This module dispatches; each hook's steps are in `hook_start`” |
| 40 | `git-guard` and `prompt` pay for all that they load | moved | `erudition/CLAUDE.md`: “`git-guard` and `prompt` pay for all they load, at every call (`tests/test_hook_loads.py`)”; `tests/test_hook_loads.py`: “BARE_STARTS = {” |
| 40 | `records.record`, `shellread.lazily`, late imports | moved | `erudition/CLAUDE.md`: “a class is made with `records.record`, a pattern of the guard's with `shellread.lazily`”; `erudition/records.py`: “0.2 ms a class” |
| 41 | what doesn't load refuses a work account; `is_unloaded` | moved | `erudition/CLAUDE.md`: “begins with `if is_unloaded(exc): raise`”; `erudition/CLAUDE.md`: “even when its hook names no account, and lets the personal one's through with a line” |
| 41 | the one exception; a command in `JUDGED` | moved | `erudition/CLAUDE.md`: “the commit goes ahead with its line. A rule that loads another module gets a command in `JUDGED`” |
| 42 | the project of a folder: `projectnote.project_of` | moved | `erudition/projectnote.py`: “the one place that finds it. Hooks ask it too, so it loads nothing of the page” |
| 43 | `catchup.py` alone fetches behind a start | moved | `erudition/CLAUDE.md`: “Only `catchup.py` fetches behind a start” |
| 43 | the wish before the look, the look after the lock | moved | `erudition/catchup.py`: “looks again once it has let go of its lock” |
| 43 | what `arrivals.py` keeps, told once to each session | moved | `erudition/arrivals.py`: “the next message of each session is told of it once” |
| 43 | the order of the locks; no Stop takes the first | moved | `erudition/CLAUDE.md`: “Locks are taken in the order program, sync, vault writer; no Stop takes the first” |
| 44 | `merge_fetched`; a merge and a push name a commit | moved | `erudition/CLAUDE.md`: “Merge with `syncing.merge_fetched` alone. A merge and a work account's push name a commit”; `erudition/syncing.py`: “accounts' deny rules follow the lock” |
| 44 | the remote through `_with_the_remote` | moved | `erudition/CLAUDE.md`: “goes through `git_utils._with_the_remote`”; `erudition/git_utils.py`: “Past its time all of them are ended” |
| 44 | a fetch that others overtook twice is no failure | moved | `erudition/git_utils.py`: “the second time what it left there is good enough” |
| 45 | no test starts the program behind a start | moved | `tests/CLAUDE.md`: “the fixture `behind_the_start` keeps what would have begun, and `play()` plays it”; `tests/CLAUDE.md`: “waits until the program is done” |
| 46 | name and prove the one fact before changing a hook | moved | `erudition/CLAUDE.md`: “name the one fact the change is safe because of”; `erudition/CLAUDE.md`: “`index.lock`, `DETACHED_PROCESS`, `SystemExit`” |
| 47 | comments only for what is forced from outside (R5) | enforced | `erudition/CLAUDE.md`: “A comment says what an external behavior forces (`# platform:`)”; `tests/test_code_rules.py`: “def r5_comments” |
| 47 | MCP tools' docstrings are their interface | moved | `erudition/CLAUDE.md`: “An MCP tool's docstring is its interface: change it only on purpose” |
| 48 | a program by its full path, stdin named, `-P` with `-m` | moved, shortened | `erudition/CLAUDE.md`: “Start a program by its full path (`programs.py`), with its stdin named, and Python with `-P` before `-m`”; `erudition/programs.py`: “None when it isn't there” |
| 48 | `leave_out_the_current_folder()` begins each command line | moved | `erudition/programs.py`: “Every command, every hook and the MCP server begin with it” |
| 48 | `environment_given()` for the person's own program | moved | `erudition/CLAUDE.md`: “as the browser, gets `programs.environment_given()`” |
| 48 | `upgrade.py`'s child is given `uv`'s path | moved | `erudition/upgrade.py`: “it is given `uv`'s path, since it can't ask `programs`” |
| 49 | who writes and who reads `current` and `state.json` | moved | `erudition/CLAUDE.md`: “Only `versions.put` writes `current` (`x.y.z` and one line break) and `state.json`, only `launcher.windows.read` reads them” |
| 49 | a version's folder is whole | moved | `erudition/CLAUDE.md`: “A folder named as a version is whole and compared with its wheel” |
| 49 | an upgrade reads and writes under the lock | moved | `erudition/versions.py`: “An upgrade reads what it goes by, and writes, under this lock” |
| 50 | nothing depends on `steps.json`; tried once, in silence | moved | `erudition/CLAUDE.md`: “Nothing may depend on `steps.json`, which is only shown”; `erudition/installsteps.py`: “each write is tried once, and one that fails is left out in silence” |
| 50 | its keys are added, never changed | moved | `erudition/installsteps.py`: “keys and steps are added, never changed” |
| 50 | `_Beside.tell` names the state in the record first | moved | `erudition/upgrade.py`: “so that is written first. What this run writes of an earlier one (`tidy`, `is_done`) isn't its own” |
| 51 | what is said of an install comes from `updates.Here` | moved | `erudition/CLAUDE.md`: “All that the server says of an install comes from `updates.Here`”; `erudition/updates.py`: “a new state or reason is added here, and shows in both” |
| 51 | `away()` has the words while no server answers | moved | `erudition/ui_static/CLAUDE.md`: “`away()` in `server.js` what there is to say while no server answers” |
| 51 | a step without a name is left out | moved | `erudition/ui_static/installwindow.js`: “step of its own that has no name here is left out” |
| 52 | an older doctor run leaves the newer version's result | moved | `erudition/doctor.py`: “So the page begins no run while `updates.at_work`”; `erudition/doctor.py`: “It stays also when that version didn't come in use” |
| 53 | what the launchers may use and read | moved | `erudition/CLAUDE.md`: “The launchers use only the standard library or plain `sh`, and read nothing from the current folder or the environment” |
| 53 | `ASK`: only its `YES` becomes 0 | moved | `erudition/launcher/windows.py`: “which end with `YES` once it has let the command through. Any other end is 2” |
| 54 | `current` is `x.y.z` and one line break | moved | `erudition/CLAUDE.md`: “`current` (`x.y.z` and one line break)” |
| 54 | shell, Python and `pins` agree on the forms | enforced | `tests/test_launcher.py`: “def test_the_launchers_and_pins_agree_on_what_a_version_is”; `tests/test_launcher.py`: “def test_each_shell_takes_the_same_form_of_current” |
| 55 | ask the server through `_ask`, knock through `_is_held` | moved | `erudition/CLAUDE.md`: “through `ui._ask`, knock at a port through `ui._is_held`”; `erudition/ui.py`: “on takes 2 s to fail, and a second one after the knock can hang” |
| 55 | a refusal says nothing, the process does | moved | `erudition/CLAUDE.md`: “A refusal alone doesn't say that a server is dead; its process does (`ui._runs`), and one that can't be asked counts as running”; `erudition/ui.py`: “Windows refuses a connection also when a listener's queue is full” |
| 55 | a process is known by its number and when it began | moved | `erudition/CLAUDE.md`: “Know a process by its number and when it began (`updates.process_began`)” |
| 56 | what a hook starts goes through `launch.py` | moved, shortened | `erudition/CLAUDE.md`: “What a hook starts in the background goes through `launch.py`”; `erudition/launch.py`: “Each command here names the folder of the version that starts it” |
| 56 | tests see only their own processes | moved | `tests/CLAUDE.md`: “Tests see only their own processes (`only_own_processes`)” |
| 57 | a check that only the new `bootstrap` mends is a warning (said twice in the old file: line 32) | moved, shortened | `erudition/CLAUDE.md`: “So what only the new version's `bootstrap` can mend (a hook, a setting) is a warning in doctor at first” |
| 58 | what `updates.py` is for | moved | `erudition/updates.py`: “What the page says of a newer Erudition on this machine, and the click that installs it” |
| 58 | a process never by its number alone (said twice: line 55) | moved, shortened | `erudition/CLAUDE.md`: “never by the number alone: Windows gives numbers away again at once” |
| 59 | `upgrade.MEND` is the one repair | moved | `erudition/CLAUDE.md`: “`upgrade.MEND` is the one repair for every install” |
| 59 | who holds it as a text, compared by a test | enforced | `erudition/upgrade.py`: “What can't import this holds it as a text”; `tests/test_versions.py`: “def test_each_text_that_names_a_repair_names_the_one_that_works” |
| 59 | a repair goes past uv's cache | moved | `erudition/CLAUDE.md`: “Whatever repairs one goes past uv's cache, which can be damaged with it” |
| 59 | what an upgrade says at its end: `left_to_do` | moved | `erudition/upgrade.py`: “own doctor found when it was checked (`left_to_do`)” |
| 60 | `Vault.pin` (R9), `pins.older`; no hook asks PyPI | moved | `erudition/CLAUDE.md`: “The version a vault wants is `Vault.pin` (R9), compared with `pins.older`”; `erudition/CLAUDE.md`: “ask PyPI, never a hook” |
| 61 | `quoting=False` for anyone but the personal account | moved | `erudition/CLAUDE.md`: “uses `commit_write(…, quoting=False)` for anyone but the personal account” |
| 62 | a rule never parses a command itself | moved | `erudition/CLAUDE.md`: “takes its commands from `guard.walk` or `shellread.commands` and never parses one itself”; `erudition/shellread.py`: “`scripts(command)` is the same reader, closer to bash” |
| 62 | a new reading only adds refusals; Python beside access | moved | `erudition/CLAUDE.md`: “so a new reading only adds refusals”; `erudition/CLAUDE.md`: “refused unless every program in the command is in `guard._TAKES_TEXT`” |
| 62 | a new entry of `_TAKES_TEXT` | moved | `erudition/CLAUDE.md`: “needs its documentation read (options, config, plugins, hooks, pager) and a row in `tests/test_guard_mentions.py`” |
| 62 | a question to git or a disk goes by the guard's clock | moved | `erudition/CLAUDE.md`: “goes through `guard.asked`: the guard's own clock ends the git it waited for” |
| 63 | the reader that a rule is given; when `psread` is imported | moved | `erudition/CLAUDE.md`: “A rule takes the reader it is given (`guard.reader_of`), never `shellread` by name. `psread` is imported only for a PowerShell command” |
| 63 | what a changed `psread` is compared with | moved | `erudition/psread.py`: “After a change here compare it with PowerShell's own parser” |
| 64 | the search for tokens runs git through `_git` | moved | `erudition/CLAUDE.md`: “only through `hook_guard._git`”; `erudition/hook_guard.py`: “it starts no program that the repo names (a filter, a file monitor” |
| 64 | no text of a commit in a message; how a test makes a token | moved | `erudition/CLAUDE.md`: “No text of a commit goes into a message or an error”; `tests/CLAUDE.md`: “The fixture of a made-up token fails when the token is printed” |
| 65 | what joins `_only_prints` | moved | `erudition/CLAUDE.md`: “joins it only with a row in `tests/test_guard_reads.py` that shows what it can't do” |
| 66 | `denyrules.origin_of`, and `survey` for many | moved | `erudition/CLAUDE.md`: “Judge a repo by `denyrules.origin_of`, many by `denyrules.survey`, never by asking git directly” |
| 66 | how `survey` asks: at once, a limit each, no git left | moved | `erudition/denyrules.py`: “A repo that didn't answer within `REPO_SECONDS` has no origin”; `erudition/denyrules.py`: “Its threads see the context variables of whoever asks” |
| 67 | git's `close_fds`; nothing `inheritable` | moved | `erudition/CLAUDE.md`: “Start git with `close_fds=programs.closes_files()`, and open nothing with `inheritable` set”; `erudition/programs.py`: “Python on macOS copies its whole process first” |
| 68 | a plan and an apply; `Changed`, `Unreadable` | moved | `erudition/CLAUDE.md`: “the plan writes nothing, `apply` writes the plan's text or raises `Changed` (`Unreadable` when a file is held)” |
| 68 | the manifest only through `write_manifest` | moved | `erudition/CLAUDE.md`: “write the manifest only through `access_plan.write_manifest`” |
| 68 | whose login gets to it, one plan for a login, its id | moved | `erudition/CLAUDE.md`: “The page sends a plan's id, never a text (`accesspage.py`)”; `erudition/accesspage.py`: “for the owner's own login on a server the owner started”; `erudition/accesspage.py`: “A plan is kept for the login that asked” |
| 68 | a plan names personal notes | moved | `erudition/CLAUDE.md`: “it never goes into a log, an error's text or anything another account can read” |
| 69 | when the recorded runs are recorded again | moved | `erudition/CLAUDE.md`: “Record the runs of `tests/test_access_runs.py` again only when the commands' words are meant to change”; `tests/test_access_runs.py`: “`RECORD_ACCESS_RUNS=1` writes the recordings again” |
| 70 | `HintsUnread` is never "no hints" | moved | `erudition/CLAUDE.md`: “`HintsUnread` from `denyrules.live_hints` is never "no hints"” |
| 70 | a deny rule for both places; `keeps_open` | moved | `erudition/denyrules.py`: “is denied where that leads as well as it is written”; `erudition/denyrules.py`: “Whether a link to the repo at `real` denies no `tools` there” |
| 71 | where derived things lie; what the vault tracks | moved | `erudition/CLAUDE.md`: “lies under the vault's `.erudition/` or is rendered and untracked. The vault tracks only authored files” |
| 72 | the page's three layers | moved, shortened | `erudition/CLAUDE.md`: “Three layers: a module makes a JSON-ready dict of the vault”; `erudition/CLAUDE.md`: “New content starts in the module”; `erudition/ui_static/CLAUDE.md`: “holds no logic of the vault” |
| 72 | a decision's line is taken apart in one place | moved | `erudition/decisionline.py`: “This is the one place that knows the form” |
| 73 | the port says whether it is another machine's | moved | `erudition/CLAUDE.md`: “The port a request came in at says whether it is another machine's (`door.py`), never a header” |
| 73 | the lists of a new route | moved | `erudition/CLAUDE.md`: “A new route goes into `AT_BOTH`, `ONLY_HERE` or `ONLY_AT_THE_DOOR` in `ui.py`” |
| 73 | `elsewhere` beside the documents | moved | `erudition/CLAUDE.md`: “`elsewhere` is said beside the documents, never in one: every viewer of an account gets the same” |
| 73 | only `tailscale.py` runs `tailscale`, and what it changes | moved | `erudition/CLAUDE.md`: “Only `tailscale.py` runs `tailscale`”; `erudition/tailscale.py`: “It changes no port outside `PORTS`” |
| 73 | `Tailnet`, `Machines`, `tailscale.installed` | kept | `CLAUDE.md`: “They use `ui_world.Tailnet` and `Machines`, never the machine's real Tailscale”; `CLAUDE.md`: “makes `tailscale.installed` return None there first” |
| 73 | `door.RELEASED`; `Two` for two machines | moved | `erudition/door.py`: “False shuts every way in”; `scripts/CLAUDE.md`: “two machines with `Two` in `ui_checks/machines.py`” |
| 74 | a sentence that names a machine: `here()`, its list | moved | `erudition/ui_static/CLAUDE.md`: “goes through `here()`, and joins `IN_SCRIPTS` or `IN_MODULES`” |
| 74 | what is done at the host only is text elsewhere | moved | `erudition/ui_static/CLAUDE.md`: “is text on a page seen from elsewhere (`S.elsewhere`), never a button” |
| 75 | T3 Code's lists: their pace and their silence | moved | `erudition/ui.py`: “A new wish for the lists needs a pace of its own”; `erudition/ui.py`: “times as seldom at most: nothing else makes it silent” |
| 75 | a viewer's groups come from `Threads.bound_to(view)` | moved | `erudition/threadgroups.py`: “which are those of `Threads.bound_to(view)` alone” |
| 75 | a test with a page server sets `T3CODE_CLI_PATH` | moved | `tests/CLAUDE.md`: “and sets `T3CODE_CLI_PATH`” |
| 76 | a reader takes the `scan` and changes no note in it | moved | `erudition/CLAUDE.md`: “a reader takes the `scan` it is given (`vaultscan.py`) and changes no note in it”; `erudition/vaultscan.py`: “Hooks and commands read for themselves” |
| 77 | a builder names on `Sources` what it reads, before | moved | `erudition/CLAUDE.md`: “A builder names on `changes.Sources` what it reads before it reads it”; `erudition/CLAUDE.md`: “each moment its document gets old by the clock” |
| 77 | `made`, `part_failed`, one meaning of a name on `value` | moved | `erudition/CLAUDE.md`: “A kept part goes through `made`, one whose error is caught through `part_failed`”; `erudition/CLAUDE.md`: “A name on `value` means one thing in every builder” |
| 77 | the tests that a document joins or that hold it | moved | `erudition/CLAUDE.md`: “A new document joins `test_documents_of_one_look_are_what_each_is_alone`” |
| 77 | times and no ages; `ages()`; `generated_at` | moved | `erudition/CLAUDE.md`: “A document holds times, never ages; a view that shows how long ago something was exports `ages()`”; `erudition/CLAUDE.md`: “A document's tag leaves `generated_at` out” |
| 77 | a look handed out again; an answer to a follow-up | moved | `erudition/changes.py`: “so it says only whether something changed: what is built takes a look of its own”; `erudition/changes.py`: “if all of it could be read and `is_sure`” |
| 78 | `reader.unreadable(exc)`, never `NoNote` | moved | `erudition/CLAUDE.md`: “raises `reader.unreadable(exc)`, never `NoNote`” |
| 78 | `pending.unread_projects` before a draft "isn't there" | moved | `erudition/CLAUDE.md`: “ask `pending.unread_projects` before telling an account that a draft isn't there” |
| 79 | `story`, `with_unnamed`, `Files`, `_Asked` | moved | `erudition/sessions.py`: “a page counts for the few it shows”; `erudition/sessions.py`: “each path is asked once”; `erudition/threadpage.py`: “The sources of a part that is kept over the builds of a document” |
| 80 | what T3 Code writes itself: `is_notice`, `message_of` | moved | `erudition/transcript.py`: “Whether the prompt begins with what T3 Code writes by itself”; `erudition/transcript.py`: “The prompt (as `_prompt_text` gives it) without the notice” |
| 80 | `./` is the checkout, without it the vault | moved | `erudition/loadtree.py`: “has its path there, after `./`; a path without that is the vault's” |
| 81 | subagents: read when asked, who names their folders | moved | `erudition/subagents.py`: “They are read only when somebody asks”; `erudition/subagents.py`: “one listing for each session they count” |
| 81 | until when a call `is_open` | moved | `erudition/sessions.py`: “the report whose `task-id` is its `agent`” |
| 81 | how the thread's document gets old meanwhile | moved | `erudition/threadpage.py`: “the clock makes the document old, seldom once they all stand still”; `erudition/subagents.py`: “asks for the tree again when it says that they got further” |
| 82 | `installwindow.js` says how an install ended; `installing` | moved | `erudition/ui_static/CLAUDE.md`: “`installwindow.js` alone says how an install ended”; `erudition/ui_static/CLAUDE.md`: “The form of what is kept under `installing` stays: another version's page reads it after the reload” |
| 82 | `--foot` | moved | `erudition/ui_static/CLAUDE.md`: “keeps clear of the install's window by `--foot`, its height” |
| 83 | a lint rule sees the vault through `Reach` | moved | `erudition/CLAUDE.md`: “A lint rule sees the vault through `lint.Reach`, so a work account's run finds nothing it may not know of” |
| 83 | the command and the Stop use one function | moved | `erudition/lint.py`: “The command and the Stop both get them” |
| 84 | files outside the vault: `filesight.py` | moved | `erudition/CLAUDE.md`: “`filesight.py` says which files outside the vault a viewer may know of; any new place that names one asks it”; `erudition/filesight.py`: “as its path is written and with the links on it followed” |
| 84 | `shellfiles.place` or `reach` | moved | `erudition/CLAUDE.md`: “becomes a path only through `shellfiles.place` or `reach`” |
| 85 | what a tab asks without its key | moved | `erudition/ui_static/CLAUDE.md`: “Once logged in, a tab asks only `/api/hello` and a quiet page's `/api/ping` without its key”; `erudition/ui.py`: “The word that a quiet page's `/api/ping` carries in place of the key” |
| 85 | `ask()` proves the server; the farewell and `_LEAVING` | moved | `erudition/ui_static/CLAUDE.md`: “goes through `ask()`, which proves the server first”; `erudition/ui_static/CLAUDE.md`: “which the server takes for `_LEAVING` in `ui.py` only” |
| 85 | `CHANGING`, `LOOKED_AT` | moved | `erudition/ui_static/CLAUDE.md`: “joins `CHANGING` in `server.js`, else it isn't asked again when its answer is lost”; `erudition/ui_static/CLAUDE.md`: “joins `LOOKED_AT` in `tests/test_ui_static.py`” |
| 85 | `failure`; `inOrder` | moved | `erudition/ui_static/CLAUDE.md`: “with `failure` in `dom.js`, which knows "not saved" from "may be saved"”; `erudition/ui_static/CLAUDE.md`: “with `inOrder` in `state.js`” |
| 85 | what a reload would lose is told to `holds` | moved | `erudition/ui_static/CLAUDE.md`: “What a reload or leaving would lose is told to `holds` too” |
| 85 | where the key and its hashes may lie | moved | `erudition/ui_static/CLAUDE.md`: “only the entry `key` may hold the key. `.erudition/ui-logins.json` holds hashes, each good at its own `port`” |
| 86 | a hidden tab with the focus; `onShown` | moved | `erudition/ui_static/CLAUDE.md`: “T3 Code lends hidden tabs the focus and calls them visible”; `erudition/ui_static/CLAUDE.md`: “goes through `onShown` in `state.js`”; `erudition/ui_static/live.js`: “quiet page ask once and leaves it quiet” |
| 87 | when a page is quiet and what it asks then | moved | `erudition/ui_static/CLAUDE.md`: “After five minutes untouched a page is quiet”; `erudition/ui_static/CLAUDE.md`: “only whether its login stands and by which `rights`” |
| 87 | the ping reads no file; when what follows is seen | moved | `erudition/ui_static/CLAUDE.md`: “`/api/ping`, which reads no file of the vault”; `erudition/ui.py`: “a quarter of a minute later at most, and for a peek or a search's hits when they are asked for again” |
| 87 | what keeps a page awake: `runs`, `types` | moved | `erudition/ui_static/CLAUDE.md`: “as `runs` (a sync, an install) or `types` (a half-filled field)” |
| 87 | what must show within the second | moved | `erudition/ui_static/CLAUDE.md`: “narrowed rights show within that second, quiet or not (`scripts/ui_checks/quiet.py`): a route or a pace that changes this is wrong” |
| 88 | `live.js` alone asks for news; no refresh timer | moved | `erudition/ui_static/CLAUDE.md`: “no view gets a refresh timer”; `erudition/ui_static/machines.js`: “every other second” |
| 88 | `follows(route)`, `loading`, `limit` | moved | `erudition/ui_static/CLAUDE.md`: “in `follows(route)` (`name`, `held`, `load`, `lost`), loads them through `loading(name, read(…))` and passes on the `limit`” |
| 88 | `read` and `call` | moved | `erudition/ui_static/CLAUDE.md`: “`read` is for a document that is only looked at, and gives up after `READ_MS`. `call` is for what a person did: it waits, and holds back the reload” |
| 88 | `live.beside` | moved | `erudition/ui_static/CLAUDE.md`: “told to `live.beside(name, said, load, isWanted, every)`”; `erudition/ui_static/live.js`: “ever more seldom and each time waited for longer” |
| 89 | `dropNow`, `rights`, `isOutdated` | moved, shortened | `erudition/ui_static/CLAUDE.md`: “What the viewer may no longer see goes at once (`dropNow`), also while a person types (`isOutdated`)”; `erudition/ui_static/live.js`: “asked for again at once when the account's rights are others” |
| 89 | every view follows the look; Home's two marks | moved | `erudition/ui_static/CLAUDE.md`: “Every view follows the look (`settings.followed`)”; `erudition/ui.py`: “It tells nothing but that, since another machine's page has it too”; `erudition/accesspage.py`: “Another word once `Desk.table` may say something else” |
| 90 | typed text is an open edit; `TEXT_OF`; `unsaved` | moved | `erudition/ui_static/CLAUDE.md`: “Typed text is an open edit (`edits` in `state.js`)”; `erudition/ui_static/CLAUDE.md`: “Compare it with `unsaved` or `editsWithout` before you drop it. A new field joins `TEXT_OF`” |
| 91 | `data-k`, `LEADS`, a focused control, a panel's subject | moved | `erudition/ui_static/CLAUDE.md`: “A control's `data-k` names what it acts on”; `erudition/ui_static/CLAUDE.md`: “goes only to a place in `LEADS`”; `erudition/ui_static/CLAUDE.md`: “look up what it needs when it is pressed. A panel keeps the subject it was opened for” |
| 92 | one script and one stylesheet per view; what is shared | moved, shortened | `erudition/ui_static/CLAUDE.md`: “One script and one stylesheet per view, over the shared `tokens.css` and `style.css`. What two views share goes in `style.css`, `ridge.js` or `compact.js`” |
| 93 | a wide form: `isWide()`, `spread`, `beside`, `scrollTop` | moved | `erudition/ui_static/CLAUDE.md`: “asks `isWide()` of `room.js` at each drawing and says `spread`”; `erudition/ui_static/CLAUDE.md`: “Only `room.js` lets it scroll and sets its `scrollTop`” |
| 93 | which column comes first; `data-stays` | moved | `erudition/ui_static/CLAUDE.md`: “comes first in the page; where Tab has to reach the other one before, it says `data-stays="always"`” |
| 94 | colours in `.project-panel` | moved | `erudition/ui_static/CLAUDE.md`: “takes `--text` or `--accent` as anywhere else, never a `--panel-*` role” |
| 94 | `opens` and `fitLine` | moved | `erudition/ui_static/CLAUDE.md`: “stands in a part of the class `opens` (`fitLine` in `dom.js`)”; `erudition/ui_static/dom.js`: “The button is there while the line is cut” |
| 95 | `S.focus`; `settles` | moved | `erudition/ui_static/CLAUDE.md`: “where the view says with `S.focus` while it is drawn (`chosenOf` in `memories.js`)”; `erudition/ui_static/CLAUDE.md`: “an address written a moment after it was chosen, as `settles`” |
| 96 | `DESIGN.md`, `DIRECTION.md`, colour roles, ask first | moved | `erudition/ui_static/CLAUDE.md`: “`DESIGN.md` holds the binding tokens, `DIRECTION.md` where a change may wander”; `erudition/ui_static/CLAUDE.md`: “a new colour is first a new role in `erudition/themes.py`”; `erudition/ui_static/CLAUDE.md`: “Ask the user before a new kind of divider” |
| 97 | nothing from another host; the fonts and their texts | moved | `erudition/ui_static/CLAUDE.md`: “The page fetches nothing from another host: the fonts are in `fonts/`, with their OFL texts” |
| 97 | the page check fails such a request | enforced | `scripts/ui_check.py`: “asked another host for” |
| 98 | where page checks live; never `ruff --fix` | moved | `scripts/CLAUDE.md`: “never run `ruff --fix` on that file”; `scripts/CLAUDE.md`: “`ui_checks/<view>.py`” |
| 98 | what to run after a change to the page | moved | `erudition/ui_static/CLAUDE.md`: “python scripts/ui_check.py --shots <folder>` and look at the screenshots; CI doesn't” |
| 98 | `poll`, `ends_with`, `close_tab`, `another_version` | moved | `scripts/CLAUDE.md`: “calls `poll(page)` after it, closes its tabs with `ends_with` or `close_tab`, and plays another version with `another_version`” |
| 99 | the walks, `oracle.py`; a new control joins `maps/` | moved | `scripts/CLAUDE.md`: “hold every state to the rules in `oracle.py`”; `erudition/ui_static/CLAUDE.md`: “A new control joins `scripts/walks/maps/`” |
| 99 | a fault that a walk finds: `paths/open/`, `known.json` | moved | `scripts/CLAUDE.md`: “whose `name` says rule, view and a cause that `oracle.py` checks (never `*` for a view), and its file name in `known.json`”; `scripts/CLAUDE.md`: “`run.py --saved` is red while an open path holds” |
| 100 | files with old dates and macOS' temp folder | shortened | `CLAUDE.md`: “a run that builds files with old dates lies outside the system's temp folder”; `CLAUDE.md`: “each night at 03:35” |
| 101 | the page checks' folder is deleted however a run ends | enforced | `scripts/ui_check.py`: “A process of its own deletes them (`SWEEPER`)”; `tests/test_ui_check.py`: “What `scripts/ui_check.py` leaves behind” |
| 101 | a passed test's folders; `short_path` | moved | `tests/CLAUDE.md`: “so `tmp_path_retention_policy` isn't set. Use `short_path` for paths that Windows has to open” |
| 102 | `hook_speed.py`, `tabs_replay.py` | moved | `scripts/CLAUDE.md`: “`hook_speed.py` measures the hooks and the page's server, `tabs_replay.py` many tabs”; `scripts/hook_speed.py`: “no name of a note, a thread, a project, an account or a folder” |
| 102 | how two versions are compared | moved | `scripts/CLAUDE.md`: “Compare two versions side by side, or by bare starts of Python (`specs/v23/evidence/before.md`)” |
| 103 | `page_speed.py` and its test | moved | `scripts/CLAUDE.md`: “`page_speed.py` the page's targets (`tests/test_page_speed.py` holds them on a built vault)” |
| 103 | the port of a test's server | moved | `tests/CLAUDE.md`: “takes its port from `OWN_PORTS` or `keeps_a_port_of_its_own` (`test_ui_server.py`), since several suites run on one machine” |
| 107 | the same files are never tested twice: `look` | moved | `.github/CLAUDE.md`: “The same files are never tested twice”; `.github/CLAUDE.md`: “when the merged PR's last run was green for these very files. What can't be read runs everything” |
| 107 | git's tree tells it; `Tests summary` proves it again | moved | `scripts/what_to_test.py`: “Which files a run tested is told by git's tree”; `scripts/what_to_test.py`: “since `nothing` lets a release go out” |
| 108 | the cells and their parts | moved | `scripts/what_to_test.py`: “Into how many parts each system's cells are split” |
| 108 | a new job: `look`, `ENDS`, `EVENTS`, `JOBS` | moved | `.github/CLAUDE.md`: “goes by `look`'s answer, joins `ENDS` in `scripts/what_to_test.py` when the summary needs it, and `EVENTS` and `JOBS`” |
| 108 | a required job is never skipped by an `if` | moved | `.github/CLAUDE.md`: “is never skipped by an `if`: it reports always and leaves its steps out” |
| 109 | what a text is (each folder's `CLAUDE.md` is new) | moved | `.github/CLAUDE.md`: “Texts are `specs/**/*.md`, the `.md` files at the root and each folder's `CLAUDE.md`” |
| 109 | a test that reads one carries `texts` | moved | `tests/CLAUDE.md`: “carries the marker `texts`: when only texts changed, only those run (`pytest -m texts`)” |
| 110 | which parts test `uv.lock` | moved | `.github/CLAUDE.md`: “The parts on Linux with Python 3.11 install what `uv.lock` names” |
| 111 | Dependabot's rules; what can't be read is a no | moved | `.github/CLAUDE.md`: “`scripts/dependency_check.py` holds the rules for Dependabot's PRs”; `.github/CLAUDE.md`: “What it can't read or look up counts as a no” |
| 111 | a new required check changes `REQUIRED_CHECKS` | moved | `.github/CLAUDE.md`: “it also changes `REQUIRED_CHECKS` in `scripts/dependency_check.py`” |
| 112 | a token that can write; `${{ }}` in `run:`; the rights | moved | `.github/CLAUDE.md`: “holds `main`'s copy only (`ref: main`)”; `.github/CLAUDE.md`: “but a matrix value or `env.SHARDS`”; `.github/CLAUDE.md`: “lists each job's rights: add a new one's” |
| 113 | actions pinned to a commit | moved | `.github/CLAUDE.md`: “Pin an action to a full commit, with the version in a comment” |
| 113 | the group `no-publisher` | moved | `.github/CLAUDE.md`: “goes into the group `no-publisher` in `dependabot.yml`” |
| 114 | `pytest -m wheels` | moved | `tests/CLAUDE.md`: “It needs the network (CI: `upgrade`)” |
| 115 | when `Daily Mac` runs, and for a branch | moved | `.github/CLAUDE.md`: “on each release's tag, each day that `main` changed, and by hand (`gh workflow run daily-mac.yml`), for a branch on a commit that is no PR's head”; `scripts/already_tested.py`: “Whether a scheduled run has anything new to test” |
| 115 | a new job says whether it is for the Macs | moved | `.github/CLAUDE.md`: “An `if` says whether it is for the Macs, since `Daily Mac` calls `tests.yml` with `only-macos`” |
| 115 | how a red one is told, and what the issue may hold | moved | `.github/CLAUDE.md`: “in a public issue here (`scripts/mac_report.py`): names of tests, the version and a link, nothing else of the run's text”; `scripts/mac_report.py`: “closes the open issue and names the run” |
| 115 | read its last run before a ticket | shortened | `CLAUDE.md`: “read the last run of `Daily Mac` (the whole suite on macOS). A red one is cured at its cause in the next PR, unless GitHub lost the Mac” |
| 119 | a finished part is a release of its own | kept | `CLAUDE.md`: “A finished part of a version is a release of its own, once its own checks are green” |
| 119 | what comes before it, with its evidence | kept | `CLAUDE.md`: “CI runs no page check, no random walk, and no speed on a Mac”; `CLAUDE.md`: “a new walk of 20 minutes when a view changed”; `CLAUDE.md`: “a fresh reviewer who gets the diff and the ticket”; `CLAUDE.md`: “what else `plan.md` says” |
| 120 | a changed install: the whole suite and `install_proof.py` | shortened | `CLAUDE.md`: “has the whole suite run on the Mac, and all of `scripts/install_proof.py`”; `scripts/install_proof.py`: “A real install, watched from outside” |
| 120 | whose window a person sees during an install | moved | `erudition/installsteps.py`: “is that of the version they had before it” |
| 121 | no release waits for a whole run on macOS | kept | `CLAUDE.md`: “No release waits for a whole run on macOS: its PR runs only `upgrade` there, and `Daily Mac` starts by itself on the tag” |
| 121 | the speed on the Mac, and main's last `Speed` run | kept | `CLAUDE.md`: “`pytest -m speed -n 0` (CI holds no time on macOS)”; `CLAUDE.md`: “Look at main's last `Speed` run before the merge” |
| 122 | a release is a PR from `release/<x>`; no other changes `__version__` | kept | `CLAUDE.md`: “It is a PR from `release/<x>` that sets `__version__` to a greater `<x>`. No other PR changes `__version__` (`release-check`)” |
| 123 | merging is the release | kept | `CLAUDE.md`: “Merging is the release: after Tests passes on `main`, the Release workflow publishes `<x>` to PyPI and creates the tag `v<x>`” |
| 124 | never push a tag by hand | kept | `CLAUDE.md`: “Never push a tag by hand; it starts nothing” |
| 125 | confirm the run for your merge SHA; "already exists" | kept | `CLAUDE.md`: “Confirm that the Release run for **your** merge SHA says "releasing <x>" and went green”; `CLAUDE.md`: “another PR took the number: open a new one” |
| 126 | `erudition pin <x>`, then Install | kept | `CLAUDE.md`: “Then `erudition pin <x>` from the work account raises the vault's version, and Install on each machine's page puts it in use” |
| 127 | the one task, 80 minutes later | kept | `CLAUDE.md`: “sets itself one task in T3 Code, 80 minutes later: read the `Daily Mac` run on `v<x>`. Green: say nothing. Still going on: look again after 40 minutes” |
| 127 | lost Macs once; red: whose fault | kept | `CLAUDE.md`: “start those jobs again, alone and once, and look after 40 minutes. Red: find out whether the fault is Erudition's” |
| 128 | Erudition's fault: the pin goes back, the user hears | kept | `CLAUDE.md`: “set the pin back to the version before by editing `System/pins.toml` in the vault (`erudition pin` only raises it)”; `CLAUDE.md`: “`erudition upgrade --back` for a Mac that installed it” |
| 128 | a test's fault | kept | `CLAUDE.md`: “If it is a test's: cure it in the next PR, and tell the user in one sentence” |
| 129 | a failed or missing Release run | kept | `CLAUDE.md`: “the README's Recovery section (rerun, or dispatch Release on the full merge SHA from `main`)” |

### Rules of the old file that weren't quite true

The builder left them as they were and named them; the coordinator then corrected the first three.

1. Line 119, "CI runs neither the page checks, nor the walks": the job `walks` of `tests.yml` plays the saved paths and the broken pages on each full run. Only the random walk is by hand alone.
2. Line 88, "`machines.js` has the one [timer] beside it": `home.js` asks again by a timer while doctor runs, and `sync.js` while a sync does.
3. Line 85, "the only routes a tab asks without its key": a login has no key yet either, and a closing tab's last requests go with its farewell.
4. Line 92's list of the views' stylesheets lacked `memories.css`, `machines.css`, `installwindow.css` and `fonts.css`. The new text has no list.
5. Line 39's list of the hooks' steps lacked `catchup.py`. The docstring of `hooks.py` has it.

## 4. A fresh reader

The ten questions were written from the old file before a word was changed: three on tests, CI and the walks, three on the page, two on hooks and installs, one on the vault's files, one on a release that has to be taken back. Five rest on an exception or a half sentence inside a long bullet. A session of Sonnet that had seen neither the old file nor `specs/` answered them in this checkout, with reading tools alone, and named file and line for each. **All ten agree with the old file.** It opened each folder's file by itself, and followed two of them on into a docstring.

## 5. Neither the wheel nor the page's server has one

- `uv build`, then `unzip -l` on the wheel: 160 lines, 55 of them in `ui_static/`, no `CLAUDE.md`, and none in the sdist. The same build without `exclude-package-data` in `pyproject.toml` has `erudition/ui_static/CLAUDE.md`.
- `ui.static_files()` lists 55 files, none that ends in `.md`, since the server knows no such kind; `tests/test_ui_static.py` holds that, and that `GET /CLAUDE.md` is answered with 404.

## 6. What a change to one of them runs

`scripts/what_to_test.py` counts the five folders' files among the texts: `test_a_pull_request_of_texts_alone_runs_only_the_tests_that_read_them` plays a pull request that changes `tests/CLAUDE.md` alone, and one that changes the other four. A `CLAUDE.md` in the tests' made-up vault is no text (`NOT_TEXTS_ALONE`). `Tests` on the pull request itself comes with it.
