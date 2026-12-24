# Sentences the tickets hand to this release

Each builder returns what README, DESIGN and CLAUDE.md need; the release ticket edits them in.

## 11 dependencies

**README** (development)

- Dependabot opens PRs for `uv.lock` and for the actions once a week, with versions at least 7 days old. The Dependencies workflow looks at them once a day, and by hand with `gh workflow run dependencies.yml`. It merges an update of `uv.lock` when each changed package is a patch or minor update (for 0.x a patch only), PyPI names the same publishing repository for the new version and the one before it, the new version is at least 7 days old and not withdrawn, every commit is Dependabot's own, and the required checks are green on that very commit. Anything else gets one comment with the reasons and waits for a person.
- A run merges one PR at most, because the next one's checks ran on the lock before it. That PR merges after Dependabot has rebased it; its `rebase` command asks for that.
- An update of an action always waits, since GitHub lets no workflow's own token change a workflow. The comment says whether the new pin is the commit its tag names, and whether the action is GitHub's own.
- A merged update releases nothing, and starts no run on `main`: the next merge's run covers it.
- GitHub turns the daily run off after 60 days without activity in the repository. The workflow's page under Actions then says so; "Enable workflow" or `gh workflow enable dependencies.yml` turns it on again.

**CLAUDE.md**

- Dependencies: `scripts/dependency_check.py` holds the rules for Dependabot's PRs, and `.github/workflows/dependencies.yml` runs it daily from `main`. What it can't read or look up counts as a no.
- A workflow job whose token can write holds `main`'s copy only (`ref: main`), and no `${{ }}` stands inside a `run:` except a matrix value or `env.SHARDS`. `tests/test_release_workflow.py` lists each job's rights; a new job is added there.
- Actions are pinned to a full commit with the version in a comment.
- A new or renamed required check also changes `REQUIRED_CHECKS` in `scripts/dependency_check.py`.
- A dev package whose releases name no publisher on PyPI goes into the `no-publisher` group in `.github/dependabot.yml`.

**The coordinator's steps on GitHub, at 11's merge:** look that merge commits are allowed, that `main` asks for no review and not for "up to date before merging". Nothing else is needed.

## 08 pins

**README**, "Upgrading"

- The version a vault wants stands in `System/pins.toml` (`[erudition]`, `version = "0.22.0"`). The manifest's `erudition_version` is the floor: a file that names less, or no version, doesn't count, and `erudition doctor` says why. Without the file the manifest's version is the pin.
- `erudition pin` prints the pin, where it comes from, the floor and the installed version. `erudition pin <x.y.z>` raises it, and `--check` only says what it would do. A work account needs read and write on `System/pins.toml`. To lower the pin, edit the file.
- `pin` and `upgrade` take a version only when PyPI says this project's release workflow published each of its files and it isn't yanked. That is PyPI's word over HTTPS: the signature isn't checked, and who published the dependencies isn't asked.
- `upgrade` installs the wheel it asked about and takes the dependencies from PyPI alone. Index settings in uv's environment and every `uv.toml` are left out, so an `exclude-newer` in a `uv.toml` doesn't hold for this install; `UV_EXCLUDE_NEWER`, `UV_CACHE_DIR`, `UV_SYSTEM_CERTS` and proxies in the environment do. An empty folder `erudition-mcp-wheel` stays beside uv's tools folder.
- A version below the installed one needs `erudition upgrade --to <x> --older`.
- `upgrade` needs uv 0.8.4 or newer. An upgrade that was cut short is done again by the next run.

**README**, `auto_commit`

- A commit holds only the note it is for. A work account hears that a commit failed, not what git said.

**README**, lines that change

- The opening of "Upgrading": doctor fails, and the session start speaks, only when the installed version is below the pin.
- The Windows refusal ends "… then run in a plain terminal: erudition upgrade"; "or run the raw uv line yourself" goes.
- The comment in the manifest's example becomes `# the lowest version this vault takes`.
- "Rolling a machine back": the command is `erudition upgrade --to <previous> --older`. The sentence on versions below 0.10.0 goes: those are refused as yanked, missing or without a publisher.
- Turning it on, once, by the personal account: a zone `shared/pins` with the note `System/pins.toml`, read and write for the work account, approved; then the manifest's `erudition_version` set to 0.22.0, committed and pushed. The exact commands are the README's, tried in a test vault by 08's builder.

**CLAUDE.md**

- The version a vault wants is read through `Vault.pin` (R9 in `tests/test_code_rules.py`) and compared with `pins.older`. Only `erudition pin` and `erudition upgrade` ask PyPI, never a hook.
- A warning after a write uses `commit_write(…, quoting=False)` for anyone but the personal account.

## 15 memory-hygiene (merged before this release, so its words go here)

**README**, after the Memories paragraph

- **To tidy**, above the list and closed at first, names memories that nearly repeat each other (at least 60% of their runs of three words, or the same title), side by side, and those older than 60 days that no thread on this machine opened in the last 60. If this machine keeps its sessions for less than 60 days, it says so and lists none. Nothing is deleted by itself: you edit, delete, or press "Keep", which hides a memory or group for 180 days or until its text changes. "Bring back" shows all kept ones again. While another program holds a file, these buttons wait for it, then say that it is busy; nothing is changed. A work account's page goes by the memories that account may read and by its own sessions.
- A memory counts as opened when a session read it with a tool or a shell command, when Claude Code attached it, showed it again or named it after a compaction, or when the session changed or saved it. A shell command that names the memory's folder without spelling out the files counts as having opened all of them. A bare listing opens nothing. What can't be told counts as opened. If a command nobody can read may have opened any of them, the list stays empty and says so, with the day of that thread. The start note and the threads file are never listed, since every session is given them.

**README**, the table of `.erudition/`

- `memory-keep/`: which memories and groups you chose to keep in "To tidy", per account, for 180 days.

**DESIGN**, Components

- **To tidy:** a card with one fold, its count in the head. Memories of a group stand side by side from 230 px each, the group's Keep at the right edge above them; hairlines between groups. Red only on the Delete that confirms and on Save.

**CLAUDE.md**, the page's modules

- `memoryuse.py` for the memories to tidy.

## 09 versions (used only where the version folders are, which 26 sets up; its words go in with 26's)

**README**, "Upgrading"

- Where each version has its own folder, `erudition upgrade` installs the new one beside the one in use, compares it with the published wheel and checks it: its version, its MCP server, and `doctor` for each account. Only then does it switch. A check that fails leaves the version in use as it was, and the message names the check.
- Nothing has to be closed, on Windows either. An open session keeps its version until it ends, and the next start gets the new one.
- The versions are in `~/.local/share/erudition/` (macOS, Linux) or `%LOCALAPPDATA%\erudition\` (Windows). The version in use and the two before it are kept.
- "Windows": the paragraph on closing sessions and the background install applies only to a uv tool install.
- Every `erudition upgrade` first tidies up after an earlier run that was cut short, also when nothing has to be installed. If that run had stopped the page's server, it starts it again.
- A version that is there and damaged is installed again. If a session runs from it, the message says which folder's sessions to close.
- To go back to a version before 0.22.0, use `uv tool install --force erudition-mcp==<x>`; `erudition upgrade --to` says so.
- "Recovery": after an upgrade that was cut short, run `erudition upgrade` again. If `erudition` says that no version is installed, run `uv tool install --force erudition-mcp`.

**CLAUDE.md**

- `versions.py` and `launcher/` own the version folders. `current` and `state.json` are written only by `versions.put` and read only by `launcher.windows.read`. A folder named as a version is whole and compared with its wheel.
- The launchers use only the standard library or plain `sh`, and read nothing from the current folder or the environment.
- Both launchers ask a version about a work account's guard with the lines in `launcher/windows.py` (`ASK`). Only its `YES` becomes 0; every other end is 2.
- `current` is `x.y.z` and one line break, at most nine digits a part. Shell, Python and `pins` are held to one table of forms.
- An upgrade reads what it says and writes under the lock. `page.json` exists only while the page's server is stopped for an upgrade.
- A program started by a relative path, or one that can't be told, counts as running from every version. Tests therefore see only their own processes (`only_own_processes`).
- The code rules read packages inside `erudition/` too.
- What a hook starts in the background goes through `launch.digest_command` or `launch.launch_server`, which name the version's folder. An upgrade sees by that path that the version is in use.
- A new check in `doctor` that only the new version's `bootstrap` can mend is a warning at first: an upgrade stops when the new version's doctor fails something the old one's didn't.
- `pytest -m wheels tests/test_versions.py` upgrades between three releases built from the repo. It needs the network, and the CI job `upgrade` runs it.

## 28 guard-reader

**README**, work accounts, after the access files

- It reads a command as the shell does, including code handed to `bash -c`, `eval`, a heredoc or `tmux`, three levels deep. Code it can't read there (a variable, a substitution, a quote that doesn't close) is refused when it names something a rule is about: write it without nesting, or as separate commands.
- It also refuses `erudition ui` with `CLAUDE_CONFIG_DIR` unset or changed, a command that opens the vault's `ui.json` or `ui-logins.json` or its `.erudition` folder as a whole, a `find` that hands one of these to another program, and a command that reads the vault as a whole (`grep -r x <vault>`, `cp -r`, `rg` while standing in it). `cd`, `git -C` and erudition's own commands may name the vault.
- A command that takes more than about a second to judge is refused, and one whose git doesn't answer within about three seconds: "run it again".

**README**, git-guard's list of destructive commands

- It judges the raw text and the command as the shell composes it, so quotes, a line break or `bash -c '…'` don't hide one. For the personal account, a command that takes too long to judge runs, with a line on stderr.

**README**, what the guard doesn't see

- A script that a command writes and then runs, a copied program, a path or a command put together from pieces (`$cmd`, `$P/ui.json`), `xargs erudition` with its words from a pipe, and another language's own environment.
- A folder named through a variable: `cp -r "$HOME/vault" x` and `find "$HOME/.." -name ui.json -exec cat {} +` get through. Such a `find` is refused only when a pattern spells `.erudition`.
- A search from a folder above the vault (`grep -r x ~`). (Leave this out if 27 closes it.)
- On Windows this machine by another loopback address (`//127.1/C$/…`, `//[::1]/C$/…`) or by a named share, a path through `/proc/self/…`, and PowerShell's commands as a whole, until 30.
- What a `grep` between a `find` and the program that opens its list leaves out isn't worked out: such a command is refused.

**CLAUDE.md**

- `shellread.scripts` is the one reader of shell commands: a guard rule takes its commands from `guard.walk` or `shellread.commands` and never parses one itself. The checks on the raw text stay, so a new reading only adds refusals.
- A question to git or to a disk inside a judgement goes through the guard's own clock, which ends the git it waited for.

## 15 memory-hygiene, its last round (replaces the second bullet's end above)

**README**

- "To tidy" lists memories that no thread is known to have opened on this machine in 60 days. It can't see a search from a folder above that doesn't name the memory folder (`rg word notes`, `git -C notes diff`), or a name put together from pieces, read from a list or built by `cmd /c`; nor a script written in one call and run in a later one. Look at a memory before you delete it; a deleted one can be brought back for 30 days.
