# Rules for `erudition/`

Read the docstring of a module or function before you change it: a rule that concerns it alone stands there. R5 to R10 are checks in `tests/test_code_rules.py`; their messages say what to do.

## Everywhere

- Whatever newly shows vault data or another account's work asks `access.AccountView` what the account may see, and joins the sweep in `tests/test_canary_v6.py`.
- Every hook and command survives running twice and a crash at any step: derive the change from the current state, write a temp file, rename it into place.
- Concurrent writers (parallel sessions, hooks, obsidian-git) each get their own file or key, merged where they are read. A lock is the last resort.
- What is derived (search index, renders, digest state) lies under the vault's `.erudition/` or is rendered and untracked. The vault tracks only authored files.
- A comment says what an external behavior forces (`# platform:`); all else becomes a name, a type, a test or a docstring (R5). An MCP tool's docstring is its interface: change it only on purpose.
- Start a program by its full path (`programs.py`), with its stdin named, and Python with `-P` before `-m`: else a repo's own `git.exe` or `erudition/` runs (R7, R8). One that is the person's own and outlives Erudition, as the browser, gets `programs.environment_given()`.
- Start git with `close_fds=programs.closes_files()`, and open nothing with `inheritable` set: on macOS every program is given a new pipe for a moment.
- Know a process by its number and when it began (`updates.process_began`), never by the number alone: Windows gives numbers away again at once.

## The vault's files

- Make a folder in the vault with `dailynote.make_in` or `ensure_workdir`, never with all those above it (R10): a vault that was moved, or whose disk is away, is never made anew. The writer raises `VaultGone`, which an MCP tool and the page tell as such. A program that stays asks the `dailynote.Place` it made as it began: another folder may stand there now.
- A new file of the page with logins, secrets or addresses joins the list in `ui._begin_as_a_copy`: a copied vault brings such files along, and its first server removes them.
- A write that checks before it replaces goes through `dailynote.replace_while`. Whoever writes anything by what a file of `.erudition/` holds (that file, a note, a commit) reads it with `dailynote.json_to_change`, which waits for a file that another program holds and raises `Held`. `read_json` takes such a file for empty: only for what is shown.
- Decode a file that a person may have saved with `manifest.text_in` (no byte order mark), and write none back. Whoever keeps or judges what is in a file reads it with `bootstrap.text_and_bytes`, which raises for one that can't be read, never with `_read`.
- Read config, manifest and note interface through `config.from_…` and `vault.Vault` (R6). A hook that runs in any repo or for a work account uses `config.from_machine`: a session can write an `erudition.toml` in the working folder. Each hook step and each request makes its own `Vault`.
- The version a vault wants is `Vault.pin` (R9), compared with `pins.older`. `erudition pin`, `erudition upgrade` and the page's daily look ask PyPI, never a hook.
- A warning after a write uses `commit_write(…, quoting=False)` for anyone but the personal account.
- A lint rule sees the vault through `lint.Reach`, so a work account's run finds nothing it may not know of.

## Hooks

- Before changing a hook, name the one fact the change is safe because of (what else runs at that moment, which git state it assumes) and prove it by running it. Hook bugs surface far from the diff: `index.lock`, `DETACHED_PROCESS`, `SystemExit`.
- Hooks fail open: a problem goes to stderr and the session carries on. The exceptions are the account checks: `thread-filter` hides the answer when it fails, and `git-guard` refuses a work account's command that it can't judge.
- What doesn't load also refuses a work account's command, even when its hook names no account, and lets the personal one's through with a line. So a catch in the guard around a late import begins with `if is_unloaded(exc): raise`. The one exception is the search of a commit for tokens: the commit goes ahead with its line. A rule that loads another module gets a command in `JUDGED` (`tests/test_hook_loads.py`).
- A hook that lets a call through reaches the person only by `{"systemMessage": …}` on stdout: Claude Code shows stderr when the exit isn't 0. Every refusal of the guard contains `BLOCKED`, else the net round the hook takes it for a failure (`tests/test_hook_net.py`, marker `wheels`).
- Whoever changes a form in which `bootstrap.scope_hook` writes an account's hook (for sh, for PowerShell) keeps the old one in `_written`, else `bootstrap` adds a second hook.
- `git-guard` and `prompt` pay for all they load, at every call (`tests/test_hook_loads.py`). There a class is made with `records.record`, a pattern of the guard's with `shellread.lazily`, and what only some commands need is imported in the function that needs it.
- What a hook starts in the background goes through `launch.py`: by the path it names, an upgrade sees that the version is in use.
- Only `catchup.py` fetches behind a start. Locks are taken in the order program, sync, vault writer; no Stop takes the first.
- Merge with `syncing.merge_fetched` alone. A merge and a work account's push name a commit, since the upstream's name can move at any moment. What talks to the remote goes through `git_utils._with_the_remote`.

## git-guard

- A rule takes its commands from `guard.walk` or `shellread.commands` and never parses one itself. The checks on the raw text stay, so a new reading only adds refusals. The one exception is Python beside a module that changes access: refused unless every program in the command is in `guard._TAKES_TEXT`. A new entry there needs its documentation read (options, config, plugins, hooks, pager) and a row in `tests/test_guard_mentions.py`.
- `_only_prints` allows what is known to be harmless. A program, an option or a word of awk joins it only with a row in `tests/test_guard_reads.py` that shows what it can't do.
- A question to git or a disk inside a judgement goes through `guard.asked`: the guard's own clock ends the git it waited for.
- A rule takes the reader it is given (`guard.reader_of`), never `shellread` by name. `psread` is imported only for a PowerShell command.
- The search for tokens (`hook_guard._token_guard`) runs git in a repo nobody trusts: only through `hook_guard._git`. No text of a commit goes into a message or an error.

## Access

- A change of access is a plan and an apply (`access_plan.py`): the plan writes nothing, `apply` writes the plan's text or raises `Changed` (`Unreadable` when a file is held). The access commands and `bootstrap` write the manifest only through `access_plan.write_manifest`.
- A plan names personal notes: it never goes into a log, an error's text or anything another account can read. The page sends a plan's id, never a text (`accesspage.py`).
- Record the runs of `tests/test_access_runs.py` again only when the commands' words are meant to change.
- Judge a repo by `denyrules.origin_of`, many by `denyrules.survey`, never by asking git directly.
- `HintsUnread` from `denyrules.live_hints` is never "no hints".

## Versions and installs

- An upgrade takes no version whose doctor fails something that the doctor in use doesn't. So what only the new version's `bootstrap` can mend (a hook, a setting) is a warning in doctor at first, and a new hook joins `bootstrap.NEW_HOOKS`.
- `versions.py` and `launcher/` own the version folders. Only `versions.put` writes `current` (`x.y.z` and one line break) and `state.json`, only `launcher.windows.read` reads them. A folder named as a version is whole and compared with its wheel.
- The launchers use only the standard library or plain `sh`, and read nothing from the current folder or the environment (`launcher/windows.py`).
- Nothing may depend on `steps.json`, which is only shown (`installsteps.py`).
- All that the server says of an install comes from `updates.Here`.
- `upgrade.MEND` is the one repair for every install. Whatever repairs one goes past uv's cache, which can be damaged with it.

## The page's server

- Three layers: a module makes a JSON-ready dict of the vault (`home.py`, `threadpage.py`, `project.py`, …), `ui.py` serves it, `ui_static/` draws it. New content starts in the module.
- A new route goes into `AT_BOTH`, `ONLY_HERE` or `ONLY_AT_THE_DOOR` in `ui.py`, and into a list named in `ui_static/CLAUDE.md`, "Asking the server".
- The port a request came in at says whether it is another machine's (`door.py`), never a header. `elsewhere` is said beside the documents, never in one: every viewer of an account gets the same. Only `tailscale.py` runs `tailscale`.
- Ask the server that `ui.json` names through `ui._ask`, knock at a port through `ui._is_held`: a plain connection can hang on Windows. A refusal alone doesn't say that a server is dead; its process does (`ui._runs`), and one that can't be asked counts as running.
- A builder names on `changes.Sources` what it reads before it reads it: files and folders by path, all else (an account's rights too) by `value`, each moment its document gets old by the clock. A name on `value` means one thing in every builder. A kept part goes through `made`, one whose error is caught through `part_failed`. A new document joins `test_documents_of_one_look_are_what_each_is_alone` (`tests/test_changes.py`).
- A document holds times, never ages; a view that shows how long ago something was exports `ages()`. A document's tag leaves `generated_at` out, so what a view shows of the day comes from another part.
- In the page's process a reader takes the `scan` it is given (`vaultscan.py`) and changes no note in it.
- A reader that found a note and can't read it raises `reader.unreadable(exc)`, never `NoNote`: the page then keeps what it had. `AccountView.projects` leaves such a project out: ask `pending.unread_projects` before telling an account that a draft isn't there.
- `filesight.py` says which files outside the vault a viewer may know of; any new place that names one asks it. What a tool or command named becomes a path only through `shellfiles.place` or `reach`: anything else isn't looked up on the disk and isn't told to an account.
