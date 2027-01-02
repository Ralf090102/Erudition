# Erudition

Portable, typed, git-friendly memory for AI agents.

Claude Code's built-in memory is local-only and opaque. It lives inside Claude Code itself, isn't portable across machines, and isn't something you can casually read, diff, or edit by hand. Erudition is an [MCP](https://modelcontextprotocol.io) server that gives an agent read/write access to a memory store that's none of those things: a plain folder of markdown files, organized around a real taxonomy instead of a junk drawer, editable in whatever notes app you already use, and portable across every machine you own via git.

This README covers what Erudition does and how to install it. For the reasoning behind why it's built this way, and just as importantly, why it isn't built several other, more obvious ways, see [WHY.md](https://github.com/Ralf090102/Erudition/blob/main/WHY.md).

## What it is

- **An MCP server.** Works with Claude Code, Claude Desktop, or any other MCP-compatible client, exposing fifteen tools (see [Tools](#tools) below).
- **A markdown vault, not a database.** Every memory is a `.md` file with YAML frontmatter, in a folder you fully control. No proprietary format, no service to run, no account to create. Obsidian is a good viewer/editor for it, but Erudition doesn't require Obsidian. Any plain-text editor works.
- **One vault, several Claude accounts.** A personal account sees the whole vault; a work or client account sees only the [zones](#access) it is granted: its own notes folders, a few shared files, its own Log lines. Each account keeps the same tools, hooks and skills, and opens its own [page](#the-page).
- **A page for you.** `erudition ui` shows the threads working now and how full each one is, what waits for you, each project as a view with its links as a graph, and lets you search and read your notes. In T3 Code it [opens beside each new thread](#the-page-of-a-thread).
- **A taxonomy, not a junk drawer.** Memories are typed (`user` / `feedback` / `project` / `reference` by default), so an agent (and you) can tell "a fact about how I like to work" apart from "a fact about this specific project" at a glance.

## What it isn't

- Not a hosted product. It runs locally, wherever your agent runs.
- Not a "chat with your notes" RAG plugin. Erudition is about agent *memory* (what an agent should remember across sessions). Its search matches words; no model answers from your notes.
- Not a replacement for Claude Code (or Claude Code's own memory). It's a layer on top, and it's designed to stay small rather than grow into a competing agent runtime.

## Quickstart

### 1. Install

With [uv](https://docs.astral.sh/uv/), on macOS, Linux and Windows:

```bash
uv tool install erudition-mcp
```

This installs the `erudition` command (the PyPI distribution is named `erudition-mcp`; the import path and CLI command stay `erudition`) in the folder that `uv tool dir --bin` prints. If uv says that this folder isn't on your `PATH`, run `uv tool update-shell` and open a new terminal.

On a Mac with an Intel processor, one package that comes with the MCP SDK (`cryptography`) has had no ready-made build since June 2026. It is compiled there, which takes a few minutes and needs Rust and OpenSSL: `brew install rust openssl@3`.

`pip install erudition-mcp` works too, best in a virtual environment. The command is then only in that environment's folder, so in step 3 put the full path that `which erudition` prints there (`where.exe erudition` on Windows) in place of `$(uv tool dir --bin)/erudition`, and [`erudition upgrade`](#upgrading) needs the install by uv.

For local development:

```bash
git clone https://github.com/Ralf090102/Erudition.git
cd Erudition
pip install -e .
```

To move to a newer version later, see [Upgrading](#upgrading).

### 2. Choose a vault

A vault is a folder; an empty one will do. Name it in `~/.config/erudition/erudition.toml` (on Windows `C:\Users\<you>\.config\erudition\erudition.toml`), which the server, the commands and most hooks read wherever they run:

```toml
vault_path = "~/my-vault"
```

A path written with backslashes goes in single quotes: `vault_path = 'D:\Notes\my-vault'`. For the auto-commit toggle or a taxonomy of your own, copy [`erudition.example.toml`](https://github.com/Ralf090102/Erudition/blob/main/erudition.example.toml); [Configuration](#configuration) lists every option.

That is enough for the server. `erudition doctor` and [`erudition bootstrap`](#bootstrap-and-doctor) want a folder that is an Obsidian vault or holds a [machine manifest](#machine-manifest).

### 3. Connect it to your MCP client

For Claude Code, in every folder you open it in:

```bash
claude mcp add --scope user erudition -- "$(uv tool dir --bin)/erudition"
```

The full path is there because a client that wasn't started from your terminal may have another `PATH`. For another client, add the same to its MCP server config. There you can name the vault in the entry itself, which wins over the file:

```json
{
  "mcpServers": {
    "erudition": {
      "command": "/home/me/.local/bin/erudition",
      "env": {
        "ERUDITION_VAULT_PATH": "/path/to/my-vault"
      }
    }
  }
}
```

In JSON a Windows path needs forward slashes or doubled backslashes (`C:/Users/me/my-vault`); with single ones the whole file can't be read.

Restart your client. You should see all fifteen tools below available. To try them, say "Remember that my sister's bakery opens at 6:40 on Saturdays, with Erudition", and ask for it in a new session in another folder. The server takes no arguments: `erudition` followed by anything that isn't one of its commands (`erudition --help` lists them) exits 2 instead of starting it, so name the vault in the file or through `env`, not in `args`.

Erudition keeps its search index and what belongs to this machine in `{vault}/.erudition/`, which git ignores: see [What is stored where](#what-is-stored-where).

## Upgrading

A vault names the Erudition version it wants, its *pin*. When a machine runs an older one, the session start and `erudition doctor` say so, and so does the [page](#the-page): under Waiting on you and in Health. There **Install** asks once and then upgrades in the background; the page goes away with its server and comes back in the new version. A small window in its lower right corner shows each step, how long it took and what is left to do, or at which step it failed and why, with Try again and Copy details; Hide puts it away. Your other open pages have **Show steps** beside the line about the install, also for one that you started in a terminal. The same in a terminal, as the personal account:

```bash
erudition upgrade
```

The new version is installed in a folder of its own beside the one in use, compared with the wheel that PyPI has, and checked: its version, its MCP server, and `doctor` for each account. Only then do new sessions get it. If a check fails, the version in use stays as it was and the message names the check. Nothing has to be closed, on Windows either: an open session keeps its version until it ends.

- `erudition upgrade --check` prints the plan and installs nothing.
- `erudition upgrade --back` returns to the version before, without the network; the page has a button for it too. The version you left is then *held*: nobody is asked to install it again until the vault pins a newer one, or `erudition upgrade` runs without `--back`. `--back` a second time goes forward again. After going back to 0.24.1 or older, the session start of a work account asks for that version's `bootstrap`. You needn't run it, since the hooks work as they are, though that version's `doctor --scope` fails `hooks` and `reach` (it doesn't know their new form, which works all the same); if you do, the guard runs twice until the next `bootstrap` of a newer version.
- `erudition upgrade --to <version>` installs that version instead of the pin; one below the installed version needs `--older` as well. Versions before 0.22.0 have no folders of their own, so `uv tool install --force erudition-mcp==<version>` goes back to those.
- `erudition --version` prints the version in use.
- The versions are in `~/.local/share/erudition/` (macOS, Linux) or `%LOCALAPPDATA%\erudition\` (Windows), about 45 MB each. The one in use, the two before it and the pinned one are kept.
- An upgrade that was cut short is finished or tidied up by the next `erudition upgrade`, also when there is nothing to install.
- An upgrade changes no account's settings. A hook that is new in a version reaches them through [`erudition bootstrap`](#bootstrap-and-doctor), once per account; the last lines of an upgrade name each account that needs it, or say that there is nothing to do. 0.25.0 is such a version for every work account: `erudition bootstrap --scope <name>`.

Upgrading needs [uv](https://docs.astral.sh/uv/) 0.8.4 or newer and an Erudition that was installed with `uv tool install erudition-mcp`. An install from source is replaced by the release first; a second `erudition upgrade` gives it its folder. On Windows that first step finishes in the background: start no `erudition` and no Claude session for a minute, then run `erudition upgrade --check` for the result.

### The version a vault wants

```bash
erudition pin            # the pin, where it comes from, the floor, and what is installed
erudition pin 0.25.0     # raise it; with --check, only say what would happen
```

The pin is `version` under `[erudition]` in the vault's `System/pins.toml`. The manifest's `erudition_version` is the floor: a file that names less, or no version, doesn't count, and `erudition doctor` says why. Without the file, the floor is the pin. To lower the pin, edit the file.

A work account may raise the pin when it has read and write on that one note, which the personal account grants once:

```bash
erudition zone add shared/pins --notes System/pins.toml --yes
erudition zone grant <account> shared/pins read,write --yes
erudition access approve --yes
```

That is safe to hand out, because the pin decides nothing by itself. `pin` and `upgrade` take a version only when PyPI says that this project's own release workflow published each of its files, and that it isn't yanked. This is PyPI's word over HTTPS; the signature itself isn't checked, and who published the dependencies isn't asked.

`upgrade` takes the dependencies from PyPI alone. It leaves out every `uv.toml` and the index settings in uv's environment, so an `exclude-newer` in a `uv.toml` doesn't hold for this install; `UV_EXCLUDE_NEWER`, `UV_CACHE_DIR`, `UV_SYSTEM_CERTS` and proxies in the environment do.

While the page is open, it asks PyPI once a day for the newest version and says when there is one the vault doesn't pin yet. The request says nothing about you or your notes. "Look for new versions" in [Settings](#settings) turns it off; off for one account is off for the machine.

### Moving from 0.21 or older

One command moves a machine, whatever version it has and with sessions open:

```bash
uvx --from erudition-mcp==0.25.0 erudition upgrade
```

It leaves uv's old install in place for the sessions that still run from it, and ends with the command that deletes that folder once they have ended. Don't use `uv tool uninstall` for it: that would delete the new `erudition` as well. If a later `uv tool upgrade --all` puts uv's own program back, `erudition doctor` says so and `erudition upgrade` mends it.

On Windows a session from before the move can hold `erudition.exe` open. New sessions get the new version all the same, and the first upgrade after that session has ended replaces the program.

**From 0.19 or older with a work or client account,** give that account's settings the new hooks first. Its `doctor` fails without them, and an upgrade stops when a check fails that passed before:

```bash
uvx --from erudition-mcp==0.25.0 erudition bootstrap --yes --scope <account>
```

**From 0.19 or older in general,** run `erudition bootstrap` once on each machine after the upgrade. It adds the hooks that [name a project's declared inputs](#declared-inputs), [sync the vault from other repos](#syncing-from-other-repos) and open the [page](#the-page-of-a-thread). A tab of the page that is still open from 0.20 or older has to be opened once more. The page changed after 0.17: see [what changed for you](#coming-from-017).

**From 0.3.0 to 0.12.0: move soon if you use the `stop` hook.** In those versions the hook treated Claude Code's memory folder as a plain copy of the vault's. A session in any other repo ended its turn by deleting the memories Claude Code had written there itself, and by replacing its `MEMORY.md`. In 0.2.0 a `sync_memory()` call did the same to the folder it was pointed at. Fixed in 0.13.0: see [what the sync changes and what it leaves alone](#saving-and-syncing-memories). Erudition kept no copy of the deleted files, so only a backup of `~/.claude/projects` can bring them back. Vault memories the old hook copied into other repos' folders stay there and are no longer updated.

## Tools

| Tool | What it does |
|---|---|
| `read_note(path)` | Read a note's contents. |
| `list_notes(folder="")` | List markdown notes in a folder, recursively (empty string lists the whole vault). |
| `search_notes(query, folder="", include_archive=False)` | Search note contents, backed by a rebuildable SQLite FTS5 index rather than a linear scan. This makes matching token-based, not raw substring: `wid*` matches "widgets," a bare `idget` doesn't the way a plain substring scan would. Supports FTS5 phrase (`"exact phrase"`) and boolean (`AND` / `OR` / `NOT`) syntax. Falls back automatically to a plain linear scan if the local `sqlite3` build lacks FTS5. Notes in the archive folder named by the vault's [note interface](#note-interface) are left out unless `include_archive=True` (or `folder` is inside the archive). Returns matching file paths and the lines that matched; if a query is still slow despite the index, the result includes a one-line note suggesting the staleness check itself might be worth revisiting. |
| `write_note(path, content, overwrite=False, dry_run=False)` | Write a note; refuses to clobber an existing one unless `overwrite=True`. `dry_run=True` writes nothing and returns a preview (new content, or a diff against what's there) instead. |
| `append_to_note(path, content, dry_run=False)` | Append to a note, creating it (and any parent folders) if it doesn't exist yet. |
| `str_replace_in_note(path, old_string, new_string, dry_run=False)` | Replace one exact, uniquely-matching string within an existing note, in place — for a small correction to one part of a note without rewriting the rest. Refuses if `old_string` doesn't match exactly once (zero matches, or more than one), rather than guessing which occurrence you meant. |
| `list_memory_types()` | List the vault's configured taxonomy: valid `type` values for `save_memory`, and what each is for. |
| `save_memory(type, name, description, content, sessions="", overwrite=False, dry_run=False)` | Save a typed memory (validated against the taxonomy), with standard frontmatter, indexed in `MEMORY.md`. A note interface can require `sessions` and provenance tags; see [below](#save_memory-requirements). |
| `append_log_line(project, what, outcome="", source="manual", id="", date="")` | Append one event line to a Daily note's `## Log`. Needs a [note interface](#note-interface). |
| `list_pending(days=14)` | List draft Log lines waiting for review (the [transcript digest](#transcript-digest)'s `## Log (pending)` sections), newest first. |
| `resolve_pending(approve=[], discard=[], edits={})` | Approve (move into `## Log`, optionally with new text), or discard draft Log lines by id; `["all"]` takes every one. |
| `recent_log(project="", days=14)` | Read recent `## Log` lines (never pending drafts), newest first, optionally for one project. |
| `scope_info()` | Which part of the vault this session sees: `personal (full vault)`, or the account, its zones with their grants, and its projects. |
| `sync_memory()` | Copy the vault's memories into Claude Code's memory folder for the vault, or into `local_memory_dir`. Never changes a file Erudition didn't write. |
| `rebuild_search_index()` | Force a full rebuild of the search index from scratch. Rarely needed, since `search_notes` already self-heals from a cheap per-search staleness check; mostly a manual escape hatch for peace of mind after a large batch of external edits. It also makes a damaged index anew. |

## Access

Two Claude accounts often share one machine, a personal one and one for an employer or a client, while the second brain stays one vault. Erudition gives the second account the same tools, hooks and skills on the part of the vault it is granted, and keeps everything else out of its sessions.

### Vocabulary

- **Account:** one Claude Code config folder (`~/.claude`, `~/.claude-acme/.claude`), with an ID (`personal`, `acme`). It is who is acting.
- **Zone:** a named set of vault paths and code repos. Its ID is `<kind>/<name>`, where the kind is `professional` (one employer or client) or `shared` (open to several accounts): `professional/acme`, `shared/reference`. Every path no zone claims is personal. A path belongs to one zone at most.
- **Grant:** an account's permission on a zone: any of `read`, `write` and `log` (append Log lines about the zone's projects). The personal account holds all three everywhere; every other account holds only what the approved lock lists.
- **Deny:** a path prefix an account may never touch, whatever its grants say.
- **Lock:** `System/access.lock`, the approved copy of the access tables. Work accounts run on the lock, never on the live manifest, so an edit to `machines.toml` changes nothing until the personal account approves it, with `erudition access approve` or [on the page](#access-from-the-page). Git carries the lock to every machine.
- **Personal repo:** a folder under `projects_root` that no zone claims and whose `origin` owner is one of the personal `github` logins, or that has no remote. A repo's origin is read without the repo's own `include`, `includeIf` and `insteadOf`, so a repo can't name another one; your global rewrites still apply.

Accounts and zones are separate on purpose: a freelance client gets a zone and no Claude seat, so the work runs on the personal account while the client's notes stay exportable and purgeable as theirs.

### The manifest

The access tables live in the [machine manifest](#machine-manifest):

```toml
[access]
schema = 2

[accounts.personal]
github = ["my-github-login"]                   # repos owned by these logins are personal

[accounts.acme]
config_dir = "~/.claude-acme/.claude"          # the account's CLAUDE_CONFIG_DIR
grants = [
  { zone = "professional/acme", allow = ["read", "write", "log"] },
  { zone = "shared/reference", allow = ["read"] },
]
deny = ["01-Projects/Acme/Contracts"]          # never, whatever the grants say

[zones."professional/acme"]
notes = ["01-Projects/Acme", "00-Inbox/Acme"]
remotes = ["github.com/acme-corp"]             # every clone of the org's repos belongs here

[zones."shared/reference"]
notes = ["Memory/writing.md", "Templates"]
```

A zone can also claim single repos by folder name under `projects_root` (`repos = ["Garden"]`). An account table can set `skills` and `claude_md`, as v5 scopes did. A machine whose config folder lives elsewhere sets `account_config_dir = { acme = "D:/claude-acme/.claude" }` in its `[hosts.<name>]` section.

### What a work account gets

A session runs as the account whose config folder holds its `CLAUDE_CONFIG_DIR` (or its transcript). The server checks every call against the lock:

| Tool | In a work account |
|---|---|
| `read_note`, `list_notes`, `search_notes` | only paths in zones it can `read`, checked as written and with links followed; anything else is refused without saying whether it exists or which zone holds it |
| `write_note`, `append_to_note`, `str_replace_in_note` | only paths in zones it can `write` |
| `append_log_line`, `list_pending`, `resolve_pending`, `recent_log` | only Log lines about projects in zones it can `log` |
| `save_memory`, `sync_memory`, `list_memory_types` | refused: memory tools are personal-only |
| `scope_info` | the account, its zones and grants, and its projects |

What a work account writes outside its own professional zone is stamped: the note gets `touched_by: [acme]` in its frontmatter, and its Log lines end `(manual, acme)`.

The hooks follow the account too. `session-start` injects a short brief about the current repo's project instead of `CURRENT.md`: what is next, where to look first, the newest gotchas and decisions, the next ticket and the last Log lines. Gotchas and decisions that were moved to a note of their own (a line `Spilled to [[my-app-Gotchas]]` in the section) are read there, if the account may read that note. `stop` lints and commits only what the account may write. `session-end` digests only the account's own sessions. A problem shows as a fixed sentence ("open a personal session"), never the detail. `git-guard` blocks a commit or push in a repo the account can't write: a personal repo, a zone without `write`, or a repo it can't place (`cd "$X" && git push`). It also blocks changes to a repo's remotes, and any command that opens or changes the vault's `machines.toml` or `access.lock`; a command may still mention those names, or use a repo's own file called that, and a search or a commit message may name a module of Erudition's that changes access beside the word "python". Bootstrap writes the account's Claude Code `permissions.deny` rules for the vault, every repo it may not open (T3 Code's worktrees of it included), the other accounts' saved Claude Code conversations and T3 Code's own records, plus an `Edit` rule for every repo it may read but not write, and the hooks keep them in line with the lock. What a link leads to is denied there too, so the account's settings name the full path that a personal repo's link leads to, not only the names of repo folders. `thread-filter` runs after T3 Code's tools that read threads and leaves out what the account may not see. Read-only means the account's file tools can open the repo but not change it, and git-guard refuses its commits and pushes. Bash is outside these rules: the guardrail is against accidental exposure, not a sandbox.

**What the guard reads.** `git-guard` reads a command as the shell does, including code handed to `bash -c`, `eval`, a heredoc or `tmux`, three levels deep. For a work account it refuses, besides the above:

- code it can't read there (a variable, a substitution, a quote that doesn't close) when it names something a rule is about. Write it without nesting, or as separate commands
- `erudition ui` with `CLAUDE_CONFIG_DIR` unset or changed, and a command that opens the vault's `ui.json`, `ui-logins.json`, `ui-machines.json`, `ui-paired.json` or `ui-address.json`, or its `.erudition` folder as a whole
- `tailscale`, but for reading (`status`, `ip`, `ping`, `serve status`): with `serve` it could put a program between two of your machines
- a command that reads the vault as a whole, there or from a folder above it (`grep -r x <vault>`, `cd ~ && rg x`, `cp -r ~ /tmp/x`), with the advice to name the folder that is meant. Listings (`ls ~`, `find ~ -name x`) run, but not a `find` from above the vault that hands what it finds to a program that shows it (`-exec cat`, `| xargs grep`); `-not -path '*/<the vault's folder>/*'` before the other tests leaves the vault out. `cd`, `git -C` and Erudition's own commands may name the vault. git may show its state and history there (`status`, `log --oneline`, `diff --stat`), and lines of its files only for a file or folder that is named (`git show HEAD:<note>`)
- Python code that starts Erudition's own command line or its page (`from erudition.cli import main`), whether it comes by `python -c`, `py`, `ipython`, `pypy3`, a heredoc or `uv run -`. The `erudition` command is the way in. A script that only edits or prints such text runs
- a command that takes more than about a second to judge, or whose git doesn't answer within about three: "run it again"

When Erudition is missing, a work account's `git-guard` refuses every shell command and its `thread-filter` hides every thread. When it is damaged, the guard refuses each command that needs what doesn't load. The refusal says what to run ([Recovery](#recovery)). An account that was set up before 0.25.0 gets this with `erudition bootstrap --scope <name>`, which `doctor` and the session start ask for. With Claude Code 2.1.295 or newer the command is refused as well when the guard hangs or is killed; an older one runs it. The personal account's commands run, with a warning.

**Credentials.** Erudition blocks a commit to an ungranted repo in the hook, but the git identity is yours to set: give the work config its own git email and token (or SSH key), so its pushes never go out as you. `erudition doctor --scope acme` warns when they match the personal ones. If they are meant to match, `[checks] shared_identity = ["acme"]` in the manifest says so, and the check is ok. A remote through an SSH host alias (`git@github-acme:acme-corp/app.git`) is recognised as long as `ssh -G` resolves it. In a new work repo, add the remote (or a `repos` claim) before the first commit: a repo with no remote counts as personal, so the guard blocks the work account's commit.

### What it protects against, and what it doesn't

It stops accidents: personal content reaching a work account through a tool result, injected context, a page or a search. It is no sandbox. For someone who wants in, use a separate OS user.

| What a work session could read | Blocked? |
|---|---|
| Notes outside its zones | Yes: the server refuses, Claude Code's `Read`, `Grep`, `Glob` and `Edit` are denied on the vault |
| Repos it has no grant on, and T3 Code's worktrees of them | Yes: the same file tools, plus commits and pushes |
| Other accounts' saved Claude Code conversations | Yes: the same file tools |
| T3 Code's database, logs and captured pages | Yes: the same file tools |
| Threads in T3 Code | Mostly: its own are whole. In a project it may read, another account's thread shows its messages and no tool output. Of any other thread, only the title. On a linked machine it counts every thread as another account's |
| The page (`erudition ui`) | Yes: a login it makes opens its own view |
| Single files, with a shell command (`cat`, `sqlite3`) | No |

A work account's MCP server and every hook take their settings from the machine's own file and never from an `erudition.toml` in the working folder, which a session could write. Erudition starts `git`, `ssh`, `uv`, `claude`, `gh` and `t3` only from a folder that your `PATH` names in full, never from the folder it happens to run in, so a repo can't bring its own.

What still gets through:

- a shell command that reads single files directly, or someone with admin rights on the machine
- a command put together from pieces (`$cmd`, `cp -r "$HOME/vault" x`), a script that a command writes and then runs, a copied program, and a search from a folder above the vault that a variable names (`D=~; grep -r x $D`)
- on Windows, a PowerShell command put together from pieces, and this machine named by another loopback address or a share
- the personal page, when you open it yourself in a work thread's browser (a thread's own page does end when another account's session starts in that thread)
- your personal page on [another machine](#your-other-machine) that this one is paired with, by a script that uses the pairing's file: it can read and change there what you can from here
- a thread you switch from one account to another: T3 Code hands its history over itself
- a reply in a shared project's thread that quotes a personal note
- thread titles, repo folder names, and the prompts of T3 Code's scheduled tasks
- images attached in other threads: pasted images are opened from the same folder
- sessions of other providers than Claude Code, which run no Erudition hooks
- a shell without `CLAUDE_CONFIG_DIR`: it counts as personal
- T3 Code's threads, if Claude Code can't start the filter at all. If the filter starts and fails, it hides the thread instead

`erudition doctor --scope acme` checks one account: its `reach` check runs the installed filter on a made-up thread, fails when the thread gets through, and lists what the account can reach. `tests/test_canary_v6.py` plants markers in every place each account must not see and checks that no tool, hook, command or page ever prints one.

### Onboarding a job

One command in the vault, one approval, and one bootstrap per machine:

```console
$ erudition scope add Acme
Added account 'acme' with zone professional/acme (01-Projects/Acme, 00-Inbox/Acme) and read on shared/reference; config_dir ~/.claude-acme/.claude.
Created 01-Projects/Acme/Acme.md, 00-Inbox/Acme/.gitkeep.
$ erudition access approve --yes
first approval
$ erudition bootstrap --scope acme
```

`approve` prints what changed and asks first; `--yes` skips the question. A zone or an account that is new or goes is shown with all it holds, and right before the question stands each repo that opens to every account because no zone claims it any more. If the manifest or the approved lock changes while the command waits for your answer, it writes nothing more and says "The manifest changed meanwhile; look again." (or "The approved access changed meanwhile; look again."): run it again. If something that follows an approval can't be written (an account's deny rules, its `CLAUDE.md`), it says that the approval stands, names what is missing and exits 1: put that right and approve again. An approval that was cut off is finished the same way. While the live manifest can't be read, no deny rule is dropped, a repo that no zone claims counts as personal, and a work account's merge needs a review.

`bootstrap --scope` fills the account's config folder: its `CLAUDE.md`, skills, hooks, deny rules, and the MCP server. Then log in once with `CLAUDE_CONFIG_DIR=~/.claude-acme/.claude claude` and `/login`, and point your client at that folder (in T3 Code: a provider with driver Claude and that `CLAUDE_CONFIG_DIR`). Each further company is the same three commands with its own name, and sees nothing of the others. `CLAUDE_CONFIG_DIR=~/.claude-acme/.claude erudition ui` opens [the page](#the-page) as that account.

After the bootstrap, each `approve` re-renders the `CLAUDE.md` of every account with a `claude_md` template whose config folder is on the machine, and the account's next session start does the same on other machines after a pull, so its zone list stays current without another `bootstrap --scope`. The file is rendered, so a hand edit is overwritten.

**Checking** what an account can see, without printing any note's contents:

```console
$ erudition access show acme
Account acme
Zones:
  professional/acme (read, write, log): notes 01-Projects/Acme, 00-Inbox/Acme; repos none; remotes none
  shared/reference (read): notes Memory/writing.md, Templates; repos none; remotes none
Deny: none
Linked, not granted: none
Lock: matches the live table
$ erudition doctor --scope acme
✅ reach: professional/acme (read, write, log)
   shared/reference (read)
   Threads: its own in full, other accounts' conversations in its projects (T3 Code wasn't found here)
   Page: its own view
   Not blocked: a shell command that reads files directly
```

### Access from the page

[The page](#the-page) of the personal account shows the same tables under Settings → Account and access: for each other account, the zones with a box each for Read, Write and Log. Ticking a box changes nothing yet. "See what changes" says what waited for your approval already, what your change is, which places may be private, how many notes and repos open or close, and which linked files could join their zone. "Apply" then writes the manifest and approves it, as `zone grant`, `zone revoke` and `access approve` do together. What you looked at is good for ten minutes and for one Apply, and for none when the manifest or the approved access changed in the meantime. Accounts and zones are still made in the terminal.

Only a tab of the personal account, on a server that the personal account started, can do this. When a work session started the server, the tab says so: run `erudition ui` in your own terminal, and it takes over at the same address. This holds against what the commands hold against: a work agent's plain commands are refused, one that hides a command in a script gets through, and an agent that can click in your open tab can click there as you do. A separate OS user is what keeps it out.

### Sharing a project

A project moves into a shared zone case by case. `zone add` on a shared zone first scans its notes and repos for personal content (personal note names, emails, phone numbers, the manifest's `deny_terms`), names every file and folder it couldn't read (over 1 MB, not text, closed to it), and asks before going on:

```console
$ erudition zone add shared/garden --notes 01-Projects/Garden --repos Garden
$ erudition zone grant acme shared/garden read,write,log --yes
$ erudition access approve --yes
+ zone shared/garden
+ notes shared/garden 01-Projects/Garden
+ repos shared/garden Garden
+ grant acme shared/garden read,write,log
```

`zone add` refuses a folder that isn't there, since a wrong name would protect nothing; `--allow-missing` says that it is meant (a folder still to come, or one on another machine). `erudition zone revoke acme shared/garden` takes a grant back, after the next approve.

**Linked notes.** A zone's notes often link to files its readers still can't read. `zone grant` (with `read`) and `access approve` (for each zone its diff widens) offer those links one `[y/N]` at a time. A personal file joins the zone's `notes`, flagged `⚠ widens into personal` because `access export` will then carry it, and only after the same personal-content scan. A file in another `shared/*` zone becomes `read` on that zone for each reader that lacks it. An accepted offer is an ordinary manifest change that shows in the approve diff. Unresolved and ambiguous links, hard-denied paths, another org's `professional/*` zone and a file a reader's own `deny` blocks are listed and never offered. `erudition access suggest shared/garden` offers a zone's links at any time, and `access show` lists them under `Linked, not granted`. Under `--yes` or without a terminal nothing is accepted. Accepting rewrites the `[accounts.<id>]` or `[zones.<id>]` table it changes, without the comments inside that table.

### Offboarding

Delete that client's clones first: a repo that no zone claims is open to every account (`erudition access show <account>` names those on this machine). Then take the record with you, see what the account left in shared notes, then remove its traces:

```console
$ erudition access export professional/acme ~/acme-export
$ erudition access purge acme
Nothing changed; rerun with --apply to remove the tagged lines and the touched_by entries.
$ erudition access purge acme --apply --yes
```

`access export` copies the zone's notes, its Log lines and the notes the zone's accounts touched into a folder outside the vault, with a README. A touched note that another zone claims stays out, so one client's export never carries another zone's notes; a touched personal note goes with it. `access purge --apply` removes the account's tagged Log lines and its `touched_by` entries; without it, lint flags them once the account is gone. Then move `01-Projects/Acme` to the archive, drop the account, its zone and any `account_config_dir` entry for it in `[hosts.*]` from the manifest, approve, and delete `~/.claude-acme`.

`erudition scope show` and `scope export` still work as aliases of `access show` and `access export`.

A manifest still in the 0.6.x format (a `[scopes]` table, or `scope_config_dir` in a `[hosts.<name>]` section) is refused with an error naming the file. 0.11.0 is the last version that can migrate it: install `erudition-mcp==0.11.0`, run its `access migrate` command, then upgrade.

## The taxonomy

Erudition's default memory types, and what each is for:

| Type | What goes here |
|---|---|
| `user` | Who the person is: their role, goals, expertise. Lets an agent tailor how it explains things. |
| `feedback` | Corrections and confirmed approaches, like "don't do X, we tried it and it broke Y" or "yes, that approach was right." Stops an agent from repeating a mistake or re-litigating a settled call. |
| `project` | Ongoing context about *why* (decisions, deadlines, stakeholders) that isn't visible in the code or git history alone. |
| `reference` | Pointers to where information actually lives, e.g. "bugs are tracked in Linear project X," not a copy of the bugs themselves. |

This is a starting point, not a fixed schema. Define your own types under `[taxonomy.*]` in `erudition.toml` if your vault needs a different shape. See `erudition.example.toml`.

## Saving and syncing memories

Beyond generic `write_note`, Erudition understands the taxonomy. `save_memory` validates the `type` you pass against the vault's configured types, writes the memory to `Memory/{type}_{slug}.md` with standard frontmatter, and keeps `Memory/MEMORY.md` as a lightweight index, one line per memory:

```python
save_memory(
    type="feedback",
    name="Prefers terse commit messages",
    description="User wants one-line commit messages, no bullet lists.",
    content="One-line commit messages, no bullet lists (stated 2026-06-02).",
    sessions="2026-06-02",
)
```

The frontmatter gets `sessions` (when given) and `updated: <today>`. A vault with a note interface can make both `sessions` and the provenance tag mandatory; see [save_memory requirements](#save_memory-requirements). The same call again, after an answer that got lost, leaves the memory as it is and adds its line to the index if that is missing. With other words it is refused, unless you pass `overwrite=True`.

If your agent also keeps its own local memory folder (Claude Code does), `sync_memory()` copies the vault's memories into it, so a memory is written once. They go to `local_memory_dir` when it is set, else to Claude Code's memory folder for the vault. The [`stop` hook](#hooks) does the same after every turn.

The agent writes memories of its own into that folder, so the sync tells the two apart:

- **A file is overwritten or deleted only if Erudition wrote exactly what it holds.** `.erudition-mirror.json` in the folder records that. Any other file with a vault memory's name is left alone and named: `memory sync left <file> in <folder> alone: not what Erudition wrote. Delete a file there to get the vault's copy.` If that record can't be read (damaged, or written by a newer version), a file is taken as Erudition's when the vault's git history holds its exact bytes at that path, as on the first sync after an upgrade, and that run deletes nothing.
- **`MEMORY.md` is shared.** The vault's lines sit between `<!-- erudition:start -->` and `<!-- erudition:end -->`; everything around them is the agent's and stays. A line the agent adds inside the block is moved below it.
- **A copy goes when its memory is deleted from the vault**, unless it was edited since.
- **Only the vault's own sessions get the copies.** A session in another repo has memories of its own, so the hook does nothing there. `memory_mirror = "everywhere"` copies the vault's memories into every repo's folder, under the same rules.

## Write safety: a permanent design choice, not a limitation

Erudition's own writers (every MCP write tool, the Log and pending-line writers, the digest, the [page](#the-page)) take one per-vault lock file, `.erudition/log.lock`, from reading a note through writing it, so two Erudition sessions on one machine never lose each other's update. A writer that can't get the lock within 10 seconds writes nothing and says so. Anything else that edits the vault, a human in Obsidian or obsidian-git, doesn't take that lock: if it writes the same note within moments of an Erudition write, the later write silently wins. No merge, no conflict marker, no error.

This is deliberate, not an oversight. Closing that gap for every editor would mean row-level locking, which means becoming a database. That trades away the one thing that makes a markdown vault worth using over a SQLite-backed alternative: you can open, read, and edit every memory in any plain-text editor, no tooling required. Instead, Erudition offers durability without locking: an optional `auto_commit` setting that git-commits every write with a distinct, identifiable message (`erudition: write <path>`). It doesn't prevent a collision, but it means a collision is always recoverable via `git log` / `git diff` instead of silently gone.

If you run more than one agent session against the same vault at the same time, that's exactly the scenario this boundary is about. Treat "one writer at a time" as a real constraint, the same way you would with any file two processes might edit concurrently.

Separately from durability, `write_note`, `append_to_note`, and `save_memory` all accept `dry_run=True`: nothing gets written, and you get back a preview instead, either the full content for a brand-new note, or a unified diff against what's already there for an overwrite. Useful for checking what a change would actually do before committing to it, especially with `overwrite=True`.

## Hooks

Claude-Code-specific and optional: a companion to the MCP server, not a change to it. If you don't use Claude Code, skip this section.

Two problems this solves: remembering to read a "where we left off" note at the start of every session, and remembering to call `sync_memory()` after making changes. Claude Code's own hook system (separate from MCP) covers both: `SessionStart` injects context when a session begins, and `Stop` runs after every turn. The hooks are subcommands of the `erudition` command, so the same settings work on every OS. Add this to `~/.claude/settings.json` (or let `erudition bootstrap` merge it in, see below). Claude Code looks for `erudition` on the `PATH` it was started with, so write the full path if its folder isn't there:

```json
{
  "hooks": {
    "SessionStart": [
      { "matcher": "*", "hooks": [{ "type": "command", "command": "erudition hook session-start" }] }
    ],
    "UserPromptSubmit": [
      { "hooks": [{ "type": "command", "command": "erudition hook prompt" }] }
    ],
    "Stop": [
      { "hooks": [{ "type": "command", "command": "erudition hook stop" }] }
    ],
    "SessionEnd": [
      { "hooks": [{ "type": "command", "command": "erudition hook session-end" }] }
    ],
    "PreToolUse": [
      { "matcher": "Bash", "hooks": [{ "type": "command", "command": "erudition hook git-guard" }] },
      { "matcher": "PowerShell", "hooks": [{ "type": "command", "command": "erudition hook git-guard" }] },
      { "matcher": "Edit|Write|NotebookEdit", "hooks": [{ "type": "command", "command": "erudition hook ticket-gate" }] }
    ]
  }
}
```

- `session-start` injects the note at `session_start_note` (default `Memory/CURRENT.md`) as session context when the session is opened in the vault. In any other folder it adds nothing, unless `ERUDITION_VAULT_PATH` is set where Claude Code starts. It also says so when the installed Erudition is older than [the version the vault pins](#upgrading). With a [note interface](#note-interface), it first renders `CURRENT.md`, `Dashboard.md` and `Installed.md`, and injects the fresh `CURRENT.md` instead.
- `stop` copies the vault's memories into the `memory` folder next to the session transcript, which is where Claude Code reads memory from. It does so for sessions opened in the vault, and leaves every file it didn't write alone ([the rules](#saving-and-syncing-memories)). With a note interface, it also lints the vault (showing only findings that are new in files that changed) and re-renders `Dashboard.md` when a note changed.
- `session-end` starts the [transcript digest](#transcript-digest) for the session that just ended, in the background, when the vault turns it on. It belongs in the user-level settings, since work happens in every repo; it reads the vault from the user-level config, not the project folder.
- `repo-start` and `repo-stop` [sync the vault](#syncing-from-other-repos) from sessions in every other repo. `erudition bootstrap` adds them to the personal account's settings, with timeouts long enough for git.
- `prompt` reads each prompt you send for the trigger words that the project's note declares, and names the files behind them, once a session: see [Declared inputs](#declared-inputs). It also says when [newer notes](#newer-notes-behind-a-start) arrived since the session began; without it, a session hears of them only when it is resumed or compacted. `erudition bootstrap` adds it as a `UserPromptSubmit` hook. It asks no network, and git only after a merge that conflicted, whether somebody has resolved it since.
- `git-guard` blocks git commands that destroy work: force pushes (`--force`, `-f`, `--force-with-lease`, `+refspec`), remote branch deletes, `--mirror` and `--prune` pushes, hard resets, `clean -f`, forced branch deletes, and `checkout .` / `restore .`. A plain push only fast-forwards, so it goes through. Global options such as `git -C <path>` don't hide a command, and neither do quotes, a line break or `bash -c '…'`. For the personal account, a command that takes too long to judge runs, with a warning, which Claude Code shows you in the session and doesn't give to the model. It also enforces the [review policy](#review-policy) for every account, and does two more things:
  - It reads what a `git commit` would add, and refuses it when a line holds a token of a known form: a private key, or a key of Anthropic, OpenAI, GitHub, AWS, Google, Slack, PyPI or Stripe. The refusal names the file, the line and the form, never the token. A placeholder as manuals print it (twelve `x` or `0` in a row, or the word `EXAMPLE` at its end) passes. When it is no token, end the line with a comment that says `erudition: not a secret`. It searches the first 2 MB for at most a second, and a commit it couldn't search goes ahead with a warning. A generic password, a binary file and an alias that commits aren't seen.
  - It judges Claude Code's `PowerShell` tool as it judges `Bash`, once `erudition bootstrap` ran for the account; `doctor` says when that is missing. The code given to `cmd /c`, `powershell`, `Invoke-Expression`, `Start-Process`, `git rebase --exec`, `git submodule foreach` and `npx concurrently` is read too. It doesn't follow `-WorkingDirectory`, `-EncodedCommand`, or in `cmd` a variable, a bracket, `if` or `for`: a command that uses one of these and names what a rule is about is refused for a work account, and runs with a warning for the personal one, unless the part that can be read loses work.
- `ticket-gate` holds code edits in a project until its version plan (`specs/vN/plan.md`) says `status: building`.

Hooks find the vault from the project folder, so a vault opened as a Claude Code project needs no environment variables. When the manifest turns on `[git_sync]`, `session-start` also brings [the newer notes](#newer-notes-behind-a-start) of your other machines and `stop` commits and pushes yours (both skip while conflict markers exist). Hooks never block a session: a problem goes to stderr and the session carries on. In a T3 Code thread, `session-start` and `repo-start` also open [the thread's page](#the-page-of-a-thread).

A work account's settings get one more, `thread-filter`, from `bootstrap --scope`. It is the exception to the rule that hooks never block a session: when it fails, the thread's content is hidden, since Claude Code would otherwise show all of it. Claude Code saves a long answer to a file, and one that the filter never got to, because it was ended first, is filtered or emptied when a session of the account starts, once the file is ten minutes old. If that can't be done, the session is told which file to delete.

### Review policy

A project says whether its repo needs a human reviewer before a merge, in its note's frontmatter:

```yaml
---
type: project
repo: my-app
review: required   # or: none
---
```

`review: none` lets agents merge their own PRs; any other value counts as `required`. With no `review:` key, a project in a `professional` zone needs a reviewer, and a personal or shared one doesn't. The notes that speak for a repo are the one `[automation.projects]` maps its folder to and every note whose `repo:` names it. The strictest of them wins. For a repo in a professional zone, only notes in that same zone count, so a note in a shared zone can't speak for a client's repo. A repo no note speaks for needs a reviewer when it is in a professional zone (by its folder under `projects_root`, else by its remote).

Only the personal account loosens a review. Through the MCP write tools, a work account can set `review: required` but can't set `review: none` or drop a `review: required`; that write is refused and logged.

`git-guard` enforces it, for the personal account and work accounts alike:

- **In a repo that needs a reviewer, merges go through a review gate only.** It blocks `gh pr merge` in any form (`-R`, `--repo`, a PR URL, `GH_REPO`; with none of them, every remote of the checkout counts), a `PUT` to the REST merge endpoint and the GraphQL `mergePullRequest` and `enablePullRequestAutoMerge` mutations (through `gh` or an HTTP client such as `curl`), a push that reaches the default branch (by name, `HEAD` or `@` on it, a pattern or matching refspec, `--all`, or a plain push under `push.default=matching`), judged by the remote it goes to, and the MCP merge tools (`mcp__<server>__pull_request_merge` and `mcp__<server>__merge_pull_request`). A gate script that checks the reviewer's signal and then calls `gh` from its own process is not seen by any hook, so it still merges.
- **No commit on the default branch, in any repo but the vault.** The vault commits to its default branch by design (its hooks and obsidian-git do). A repo's first commit is allowed too, since it is what creates the default branch, and so is its first push, made from a branch with no commit yet when the command is judged. The default branch is the one `origin/HEAD` names, else `main` and `master`, read from the files in `.git` without running git. The message says what to do instead: `git switch -c <type>/<slug>`.

A merge or push git-guard can't place (`cd "$X" && gh pr merge`, an MCP call that names no repository) is blocked for a work account and allowed for the personal account. A GraphQL merge names a pull request, not a repo, so it counts as placed only when the folder it runs in needs a reviewer. When the policy check itself fails, a work account is blocked and the personal account goes ahead with a warning. The block message names the repo and the rule, never the note. The notes are read whatever the account may see, since the policy has to hold for a repo whose note the account can't open; what the account learns is one bit about a repo it is already working in.

`erudition bootstrap` registers `git-guard` on the MCP merge tools (`PreToolUse`, matcher `mcp__.*__(pull_request_merge|merge_pull_request)`) for the personal account and in each work account's scoped hooks; `doctor` warns until it is there. Words are read with quotes stripped, as for the destructive patterns, so a commit message that quotes `gh pr merge` counts as one in a repo that needs a reviewer.

### Syncing from other repos

With `[git_sync] enabled = true`, a personal session in any repo pulls the vault [behind its start](#newer-notes-behind-a-start), and after each turn commits, pulls and pushes whatever changed in it. The vault must be a git repo of its own with an upstream branch. A turn that changed nothing asks no network. One sync runs at a time per vault. A problem is one line in the session, said when it is new.

| What happens | What the sync does |
|---|---|
| The remote can't be reached | keeps the local commit; the next sync pushes it |
| Another machine pushed first | merges what it pushed, and pushes both |
| The merge conflicts | aborts it, pushes nothing, and keeps the local commit for you to merge by hand |
| A merge or rebase of yours is open, or a file has conflict markers | touches nothing until you finish it |
| A new automated Daily line matches a [redaction rule](#transcript-digest), or the check can't run | still pulls, but commits and pushes nothing |
| `machines.toml` or `access.lock` differs from the pushed one | still pulls, but pushes nothing until you press "Sync now" on the personal page, which names the files and sends only the version it showed |

A session opened in the vault itself still pushes access files at its `stop`, as before. The [page](#the-page) runs the same sync when it opens and after each change you make in it. Another account's page says only that the vault synced or didn't, never why.

`repo_hooks = false` under `[bootstrap]` in the manifest, then `erudition bootstrap`, takes both hooks out, and `prompt` with them. Personal sessions outside the vault then no longer open the page by themselves or hear of declared inputs either, and a session opened in the vault isn't told of [newer notes](#newer-notes-behind-a-start) until it is resumed or compacted.

### Newer notes behind a start

No session waits for the network. Its start merges what was fetched before and leaves the rest to a program in the background, which fetches, merges and ends. When that brought notes, the next message of each session that began earlier adds one line, once (from the `prompt` hook: if you copied the [list of hooks](#hooks) before 0.26.0, add it, or a session works on the notes it began with and isn't told until it is resumed or compacted):

> Pulled 3 commits into the vault since this session began.

- A work account's session is told only when a note came in that it may read: "Newer notes arrived: read again what you rely on."
- A fetch that failed or a merge that conflicted is told the same way, once for each session while the reason stays the same. If no message told it, the next start does. Of a fetch it says that the last one failed, since the next one is on its way by then.
- A change of access holds as soon as it is merged. A newer pinned version, a changed manifest and a re-rendered `CLAUDE.md` count from the next start on.

Two setups still pull before the session begins: a vault that isn't the one this machine's config names, and a vault whose git tracks what a start renders (`CURRENT.md`, `Dashboard.md`, `Installed.md`).

## Machine manifest

A vault can carry `System/machines.toml`, which describes the Claude Code setup it expects on every machine that uses it. Every part is optional, and the server and the page work without the file, with defaults and nothing enabled. `erudition doctor` fails until the file lists the machine it runs on.

```toml
erudition_version = "0.22.0"       # the lowest version this vault takes

[notes]
interface = "System/note-interface.toml"   # turns on lint, rendered views, append_log_line

[hosts.my-laptop]                   # one section per machine: its short hostname, lowercased
projects_root = "/Users/me/Code"    # any key here becomes a {placeholder} in the settings fragment

[bootstrap]
mcp = true                          # register Erudition as a user-scope MCP server
mcp_name = "erudition"              # the server's name (default "erudition")
claude_md_import = "System/Claude/CLAUDE.md"
skills_dir = "System/Claude/skills"
settings_fragment = "System/Claude/settings.fragment.json"
repo_hooks = true                   # the default: personal sessions in any repo sync the vault

[git_sync]
enabled = false                     # pull behind each session start, commit and push at Stop

[ticket_gate]
exempt = ["notes"]                  # project folders the gate never blocks

[checks]
untracked = [".erudition/"]         # derived paths the vault should never track

[checks.commands]                   # command = install hint
git = "https://git-scm.com/downloads"
uv = "https://docs.astral.sh/uv/"

[checks.skills]                     # skills that come from elsewhere: name = install hint
pdf = "claude plugin install pdf"
```

The host key is the machine's hostname up to its first dot, lowercased; set `ERUDITION_HOST` to override it. A section may be empty: its header line alone lists the machine. While the file lists none and `bootstrap` has nothing to ask, `doctor` names the line, which goes at the file's end: a key like `erudition_version` below it would become that machine's. A vault-relative path other than `System/machines.toml` goes in `manifest_path` in the config file.

## Bootstrap and doctor

`erudition bootstrap` turns a fresh clone of a vault into a working setup on the current machine:

```bash
cd path/to/my-vault
erudition bootstrap --dry-run   # show the plan, change nothing
erudition bootstrap
erudition doctor
```

Run from another folder, bootstrap takes `--vault <path>`, else the vault this machine is already set up for (`ERUDITION_VAULT_PATH`, then `~/.config/erudition/erudition.toml`), and says so: `vault: <path> (configured)`.

Bootstrap checks the commands under `[checks.commands]` and adds a `[hosts.<this machine>]` section if there isn't one, asking for each value the other hosts define (with another host's value as an example). It can't ask with `--yes`, and has nothing to ask while the file lists no machine and no settings fragment needs a value: then write the section yourself at the file's end, an empty `[hosts.my-laptop]` with the name that `doctor` gives. On a machine that already has a section, it asks only for the values the settings fragment needs and the section lacks, and writes them in. It points `~/.config/erudition/erudition.toml` at the vault, and adds the [`repo-start` and `repo-stop` hooks](#syncing-from-other-repos) to `~/.claude/settings.json` unless `repo_hooks = false`. When `[bootstrap]` asks for them, it also:
- registers the MCP server as plain `erudition`, also in place of an entry with a full path: its folder has to be on the `PATH` that Claude Code starts with
- writes `~/.claude/CLAUDE.md` as an import of the vault's copy
- links each vault skill folder into `~/.claude/skills/` (a junction on Windows, a symlink elsewhere)
- merges the settings fragment into `~/.claude/settings.json` (placeholders: `{vault_path}`, `{home}`, `{vault_rule}`, and any key of the host's section; objects merge, lists union). `{vault_rule}` is the vault in Claude Code's permission-rule form, e.g. `Read({vault_rule}/**)`: `//d/Notes/vault` on Windows, `//Users/me/vault` on macOS, `//home/me/vault` on Linux. A host can still set its own.

Every file it replaces is backed up first, and running it again on a set-up machine changes nothing. It never installs system packages; it prints where to get them. `--yes` never prompts; `--home <dir>` sets up a different home folder.

With `--dry-run` it says what would change in each file: the keys, the hooks and how many entries of a list, but no value except the vault's path. Files that Windows saved with a byte order mark are read; Erudition writes them back without it, except the deny rules in an account's settings.

**Moving the vault.** Move or rename its folder, then run `erudition bootstrap --vault <its new place>`, the same with `--scope <account>` for each work account, and start new sessions. Close the sessions that were opened before the update to 0.26.1 first, on every system: they keep their older version, which makes the old folder again and writes into it. On Windows close the page and all sessions first: it moves no folder that a program works in. While the vault isn't at its place, nothing is written: the MCP tools and your own page say so, and nothing makes a new folder at the old place. If another program makes one there, the MCP servers and the page that were open at the move don't take it for the vault, as long as the vault had a manifest or was a git repository when they started. Everything else goes by the folder that stands there: a new session, a hook, a digest. A page that starts on that folder also makes the moved vault count as a copy of it, and a copy begins without the logins and paired machines. So run `bootstrap` first. When the vault is back at its place or its disk is connected again, the MCP servers and your page go on by themselves. A work account's tab ends in the meantime, since nobody can tell what it may see: open it again with a new link. `erudition ui` at the new place ends the page's server of the old one, and your tabs go on there. A copy of a vault gets a page of its own, which starts without the first one's logins and paired machines. Two kinds of copy begin with them: one whose first vault isn't there or can't be looked into when the copy's page is first opened (its disk is off, say), since that looks like a move, and one made from a vault whose page hadn't run with 0.26.1 yet.

`erudition doctor` checks the same things without changing anything and prints one line per check: `✅` fine, `⚠️` works but has drifted, `❌ <problem> → <fix>`. It exits 1 if anything is `❌`. The personal run ends by naming the command that checks each other account set up on the machine. Run it after bootstrap, after pulling manifest changes, or whenever a session behaves oddly. It also warns when Claude Code's hooks are switched off, or when one of Erudition's runs in the background, where it can stop nothing. `--json` prints the same checks as one JSON document for an agent to read, with the same exit code:

```json
{
  "schema": 1,
  "erudition": "0.8.0",
  "generated_at": "2026-12-10T08:00:00Z",
  "host": "my-laptop",
  "scope": null,
  "vault": "/home/me/my-vault",
  "checks": [
    {"id": "skills", "status": "fail", "subject": null, "detail": "not linked: tdd", "fix": "run erudition bootstrap"}
  ],
  "failed": true
}
```

- `status` is `ok`, `warn`, `fail` or `info`; `fix` is set exactly on a `fail`; `failed` is true exactly when some check failed.
- `subject` tells apart repeated records of one check (each missing command, `email` or `gh` for the identity check); otherwise it is null.
- `scope` is the account for `--scope acme`, null for the personal run; `vault` is null when no vault was found.
- Check IDs are listed in `erudition.doctor.CHECK_IDS` (`vault`, `commands`, `skills`, `access`, `claude_md`, `deny`, `identity`, …). Adding a check or a field keeps schema 1; renaming or removing one bumps the number.

Every personal-account run (text or `--json`, without `--home`) also saves this document to `<vault>/.erudition/doctor/<host>/<account>.json`, which git ignores. A session start reads its own account's file and adds one line when doctor last found a problem, a result is missing or over 7 days old: `doctor (today): ❌ skills → run erudition doctor --scope acme from the personal account`. It never runs doctor itself and never shows a check's details.

When the vault's manifest turns on `[git_sync]` and lists this machine, those runs also write a summary to `health/<host>.json` beside the manifest (`System/health/` by default): the Erudition version, and for each account the time of the check and the IDs of the checks that failed or warned. It holds no details and no paths. While this machine's page is [open to your others](#your-other-machine), it holds that page's address as well. The vault's own sync carries it, so the [page](#the-page) on one machine can say that another one has a problem or has been silent for over 7 days. Each machine writes only its own file, and only when the result changed, the file is a day old, or the page was opened to the other machines or closed.

Both refuse a folder that holds neither the manifest (`System/machines.toml`, or the config's `manifest_path`) nor an Obsidian `.obsidian/` folder, so a parent folder typed by mistake never becomes the vault.

## Note interface

Lint, the rendered views, `append_log_line` and the `save_memory` checks all read one file: the vault's note interface, a TOML file the manifest names under `[notes] interface`. It says where things live, which note type each location holds, what each type must contain, and how big a note may grow. Every table is optional and falls back to the defaults below; a vault without `[notes] interface` has these features off.

```toml
[folders]
projects = "01-Projects"            # project notes: 01-Projects/<P>/<P>.md
areas = "02-Areas"                  # area notes:    02-Areas/<A>/<A>.md
daily = "Daily/{yyyy}-{mm}/{yyyy}-{mm}-{dd}.md"
daily_template = "Templates/Daily.md"
memory = "Memory"
archive = "04-Archive"              # search and lint skip it
threads = "Memory/threads.md"       # open threads, injected at session start
attachments = "Attachments"

[locations]                         # glob -> note type; {folder} is the note's own folder name
"01-Projects/*/{folder}.md" = "project"
"02-Areas/*/{folder}.md" = "area"
"Notes/**/*.md" = "resource"

[types.project]
required = ["type", "status", "blocked"]
enums = { status = ["building", "paused", "done"] }
sections = ["Why", "State", "Objectives", "Decisions", "Links"]
optional_sections = ["Milestones"]
tier = "note"

[types.resource]
required = ["type"]

[tiers.note]                        # size in KB: target, warning, flag for the user
ideal = 4
caution = 8
action = 12

[tiers.memory]
ideal = 2
caution = 3
action = 4

[exempt]
paths = ["Inbox/", "Templates/"]    # exempt from the rules for note types

[log]
sources = ["manual", "auto:git"]    # allowed Log-line sources (fnmatch patterns)

[memory]
require_sessions = true
require_provenance = true
types = ["user", "feedback"]        # allowed memory types for lint; empty = any

[render]
current = "CURRENT.md"
dashboard = "Dashboard.md"
installed = "System/Installed.md"
```

**Project folders.** A project is a `<P>/<P>.md` note with `type: project`, either directly in the projects folder or one level deeper: `01-Projects/Acme/Client-App/Client-App.md` is a project nested under `Acme`. `CURRENT.md` lists it right after its parent and the Dashboard shows it under the parent's row; add a second `[locations]` line (`"01-Projects/*/*/{folder}.md" = "project"`) so lint checks nested notes too.

A malformed interface never stops a session: the features that need it switch off and say why.

### Declared inputs

A project note can say what a session on it should read, and when. Put the lines in a `### Inputs` block directly under the note's `## Links`:

```markdown
## Links
### Inputs
- always: [[my-app-Gotchas]], the traps
- when planning, version, backlog: `specs/board.md`, `specs/vN/plan.md`, what is decided and open
- when release, publish: `README.md#Releasing`
```

A line is `always:` or `when <words>:`, then its targets, then why they matter:

- **A target** is a wikilink to a note, or a path in backticks from the top of the project's repo. `#Heading` after either names the part that is meant (a heading written with `#`, not underlined). A `vN` in a path stands for the newest `v<number>` that holds the file, so the line stays true from one version to the next.
- **`always:`** is for what nothing loads already. Claude Code reads a repo's `CLAUDE.md` by itself; naming it again only costs context.
- **The words after `when`** are single words, separated by commas, and match whole words of a prompt, case aside. `planning` matches "Planning v20", not "planned", and a hyphenated word matches by its parts too. A phrase matches nothing. Choose words that you use for that work and rarely otherwise.
- **The why** is what follows the last target. A file or link that it names counts as a target too.

A session whose repo is the note's `repo:` is told at its start what holds for every session:

```text
Declared in [[my-app]] for every session, read what you need:
- [[my-app-Gotchas]]: the traps
```

And at a prompt that holds one of the words, what that line names:

```text
[[my-app]] declares for "planning": `specs/board.md`, `specs/v20/plan.md` (what is decided and open). Read what you need.
```

Only names are given, and the model decides whether to read. Each line comes once a session, again after a compaction or when you change it, and at most three at one prompt. A line at a prompt has at most 300 characters: the why is shortened first, then the last targets are left out. At a session's start there is room for 5 lines or 600 bytes, and a last one says how many more the note has. A target that isn't there is left out. A work account hears only of notes it may read, and of files in a repo that its zones let it read. [Lint's L16](#erudition-lint) says what in a block can't work, the page of a thread shows [what a session read because of it](#the-page-of-a-thread), and a project's page [how often it is read at all](#a-project).

### `erudition lint`

```bash
erudition lint                  # the whole vault
erudition lint Notes/ a.md      # report on these paths only
```

Reports, never fixes. One line per finding, `level path: rule message`; exits 1 when there is an error. A note that can't be read is named and exits 1 too.

Run by a work account, or with `--scope acme` by you, it lints as that account: the notes its zones let it read, or the given paths among them. It ends with "as acme: N notes". A link whose target the account can't see, hidden or missing, says "can't be checked from this account" and is no error; an unlinked resource or image is left out, since a note it can't see may use it.

| Rule | Checks | Level |
|---|---|---|
| L1  | type, required frontmatter, enum values, `repo:` not absolute | error / warn |
| L2  | `##` sections in the type's order | warn |
| L3  | size past the tier's caution / action | warn / error |
| L4  | a Log line that doesn't start with `- [[` | warn |
| L5  | a Log line with no source tag, or `auto:` with no `^id` | warn |
| L6  | two notes share a basename | error |
| L7  | a wikilink or embed that points at nothing | warn |
| L8  | a resource nothing links to | warn |
| L9  | a non-image in attachments, or an image nothing embeds | warn |
| L10 | memory: index length, provenance tags, memory type | warn |
| L11 | the threads file over 5 lines | warn |
| L12 | `### Now` with more than 5 open items | warn |
| L13 | a project folder without `<P>.md` | warn |
| L14 | a `## Log (pending)` line without a `^id`, which `list_pending` can't see | warn |
| L15 | a `touched_by` entry or a Log tag that names an account the manifest doesn't declare | error |
| L16 | [declared inputs](#declared-inputs): a line that isn't `always:` or `when <words>:`, a word that can't match, a path or heading that isn't there, more than 8 lines | warn |
| L17 | a client's name in a note, in its text or its file name, in exempt folders too | error |
| L18 | a rule in the vault's skills or `CLAUDE.md` templates that names no check | warn |

The Stop hook runs the same checks when anything changed, keeps the result in `.erudition/lint.json`, and only speaks up about findings that are new in files that changed. It also says once when the list of client terms or of accepted rules can't be used.

**L17** looks for the lines of `erudition-client-terms.txt` in an account's config folder on this machine (UTF-8, up to 1 MB, a file of its own and not a link), so the list itself never enters the vault. They match as whole words, letter case aside; a common word as a term flags ordinary prose. An account's run uses its own list, and yours those of every account here. The finding names the line and not the term.

**L18** takes a line with must, never, always, "do not" or "don't" for a rule. Say `enforced: <what>` or `prose only` in the same paragraph or list item. `erudition lint --accept-rules` accepts the rules that are there now, once, from your own account; a line that changes later counts as new.

### Rendered views

Three files are rendered, never edited by hand (each is overwritten on the next render), so the vault only tracks what people write:

- **`CURRENT.md`**, at session start: open threads, projects in progress (blocked first), areas, the last 7 days of Log lines, and a lint count. If a render fails, the last one is injected with a warning.
- **`Dashboard.md`**, at session start and at Stop when a note changed: one row per project and area (status, next step, open and recently done objectives, milestones, blocker, last activity), plus each project repo's most-changed files over 30 days. A project whose `repo:` names a `/ticket`-style repo takes its open count and next step from that repo's `specs/board.md`. `repo:` is the name of one folder under this machine's `projects_root` (`my-app`): with a path, a URL or a folder that links to somewhere outside `projects_root`, the row keeps the note's own objectives and lists no files.
- **`Installed.md`**, at session start: this machine's Claude Code skills (vault-linked, public or broken), user-scope MCP servers (command and args only, never `env` or headers), plugins, hooks, and the `--version` of each `[checks.commands]` entry.

`Installed.md` describes one machine; add it to `[checks] untracked` if more than one machine shares the vault.

### `append_log_line`

The Daily note's `## Log` is the vault's event store, one line per event:

```
- [[Project]] what happened → what it led to (manual) ^id
```

`append_log_line` creates the Daily note from `daily_template` if needed, adds `## Log` if it's missing, and refuses a source not allowed by `[log] sources`. Automated sources (`auto:*`) must pass an `id`, and an id already in that Daily note means the event is already logged, so nothing is written twice. A project name that matches no note is still written, with a warning.

### save_memory requirements

With `[memory] require_sessions`, `save_memory` refuses a memory without `sessions`. With `require_provenance`, it refuses a body with no `(stated YYYY-MM-DD)` or `(adopted YYYY-MM-DD)` tag, so every rule says where it came from. Both default to on and switch off in the interface. A memory past the memory size tier is still written, and the result says by how much.

## Transcript digest

Optional, off by default, Claude-Code-specific. Work already leaves traces: every Claude Code session is a transcript on disk, and every commit is in git. The digest turns both into [Log lines](#append_log_line), so nobody has to ask for "log this".

- **Commits** in allowlisted repos by this machine's git user become one line per project per day, written straight into `## Log` and updated as the day goes on: `- [[Project]] 4 commits → latest: Add export button (auto:git) ^git-20261205-project`. Every local branch counts, including the branches and detached checkouts of linked worktrees, so work shows before it merges. Each commit counts once: it is keyed by author date, subject and diff (`git patch-id`), so a rebased or cherry-picked copy adds nothing, and deleting a merged branch doesn't lower the count. A GitHub squash merge pulled into the main branch adds nothing when every `* ` line in its message (or, for a one-commit squash, its title) is a commit already counted; a squash of work made elsewhere counts. A line is never lowered: a higher count already in the Daily (from another machine, or from before 0.10.0) stays.
- **Sessions** in allowlisted repos become one draft line each, summarised by a headless `claude -p` call, written to the Daily's `## Log (pending)` section: `- [[Project]] Fixed the login redirect → tests pass (auto:session@win) ^6a889e0fe621`. Drafts wait for review with `list_pending` / `resolve_pending` (or `erudition pending`); approving moves a line into `## Log`, discarding deletes it for good. Doing the same by hand in the note counts as well: a line that you moved into `## Log` is approved, one that you deleted is discarded, and one that you reworded is left alone until you decide, also when its session goes on (only of a draft that a version before 0.31.0 wrote does Erudition not know that you reworded it: there the session's new line replaces yours). The heading stays when the last draft is gone, since git merges two machines' notes better with it there. Where a merge still leaves a Log line under it, or a draft whose id is in the Log already, `list_pending`, `recent_log` and the page read the note as it was meant, and the next Log line, draft or decision for that day puts it right on disk.
- A session that **logged itself**, one whose last `append_log_line` call names its project with no prompt, file edit or commit after it, gets no draft: its own lines already cover the work.
- A session **the user never typed in**, where every message was relayed by T3 Code from another thread or a tool, gets no draft either. Its commits still count.

Turn it on in the manifest:

```toml
[automation]
enabled = true
deny_terms = ["ClientCo"]          # words a written line may never contain (client names)
# summarizer = "claude -p --model haiku --no-session-persistence --safe-mode --tools="   (default)
# transcripts_dir = "~/.claude/projects"   (default; a host section may override)
# backfill_days = 2                (first run looks this far back)
# quiet_minutes = 15               (the backfill skips transcripts this fresh: probably still open)

[automation.projects]              # allowlist: folder under projects_root = project note
"my-app" = "MyApp"
"api-server" = "API"
```

Setting `summarizer` replaces the whole command, flags included (its program is a name on the `PATH` or a full path), so a vault that wants the summariser's old environment sets it without `--safe-mode --tools=`. The default prompt and flags were chosen by a private eval of the summariser's drafts. With automation on, `erudition doctor` checks the summarizer against the installed `claude --help`: it fails when the CLI lacks an option the default passes (`--model`, `--no-session-persistence`, `--safe-mode`, `--tools`), because every draft would then fall back to its title, and warns for any other option the help doesn't list (the CLI hides some real ones).

The note interface must allow the sources (`[log] sources = [..., "auto:session@*", "auto:git"]`). Lint knows the section `## Log (pending)` of a Daily by itself. Each host section needs `projects_root`.

**When it runs:** the `session-end` hook digests the session that just ended, then runs the backfill; the vault's `session-start` runs the backfill too and adds a line when drafts are waiting or yesterday's Log is empty. The backfill covers every transcript changed since the last run, which catches sessions whose terminal was killed before `SessionEnd` fired. Everything runs detached, logging to `.erudition/digest.log`. A run that is cut off loses nothing: the next one goes on with what is left, and asks for no summary again that was kept. While git is at work in the vault, or a merge is open there, drafts wait for a later run. By hand:

```
erudition digest --backfill [--dry-run] [--json]
erudition digest --session <id> [--transcript <path>]
erudition pending [list [DAYS] | approve (--all | ID...) | discard (--all | ID...)]
erudition digest --stats [--days N]
```

What a run says of a session that it skipped: `reviewed`, `gone from its note` (the line was deleted there, or on your other machine), `changed by hand` (it waits for you as you wrote it), `waiting for git`, and `waiting for its Daily, which is empty` (as after a write that was cut off).

`--stats` reads `.erudition/verdicts.jsonl`, where every reviewed draft is kept with its verdict (approved, edited or discarded, with the draft and the line it became), and prints discard and edit rates for the last N days (default 30), overall and per project. Personal account only.

**Safety:**

- *Allowlist:* a session or repo not listed under `[automation.projects]` is dropped. Sessions run inside the vault are always dropped.
- *Redaction, twice:* the session record is redacted before the summariser sees it (API keys and tokens, private keys, JWTs, bearer tokens, credentials in URLs, `*_KEY=` / `*_TOKEN=` / `password:` style assignments, email addresses, phone numbers, and `deny_terms`), and the summariser's reply is scanned again; a reply that still matches is not written.
- *Drafts first:* a session line is never written into `## Log` without review.
- *Stop check:* with git sync on, `stop` refuses to commit a Daily note whose newly added automated lines match a redaction rule, and says which file and rule (never the matched text).
- *No recursion:* the default summariser runs in safe mode with no tools (`--safe-mode --tools=`): user, project and plugin customizations (CLAUDE.md, skills, MCP servers, hooks, plugins) don't load, while admin-managed policy settings, the hooks of managed plugins and permissions still apply. Every tool stays disallowed as before, it runs with `ERU_AUTOMATION=1` (the session hooks `session-start`, `stop` and `session-end`, and the digest itself, do nothing under it) and saves no session. The `git-guard` and `ticket-gate` guards are user hooks, so they run only for a custom summarizer without `--safe-mode`; with no tools, nothing they guard can happen. The background digest is handed the vault its hook resolved, and Erudition's per-machine folder `.erudition/` carries its own `.gitignore`, so its state is never committed.
- *State* (`.erudition/digest-state.json`) is per machine and untracked: which sessions were drafted, approved or discarded, and when the last run was. So are `.erudition/git-counted/<day>.json` (the commits counted each day, kept 45 days; a run never reaches further back) and `.erudition/verdicts.jsonl`.

## The page

The notes are written for agents first. `erudition ui` is the page for you: the threads working now and how full each one is, what waits on you, what happened today, each project as a view of its parts, and the notes to search and read. It runs without T3 Code, but only threads bound to a T3 Code thread are listed (see [Home](#home)).

```bash
erudition ui
```

Every view sits in one frame. The rail on the left holds the banner, which leads to Home, "Search notes" (press `/`), ["Add to inbox"](#search-notes-objectives-memories), the places (Home, Memories, Log, Health, Settings) with their counts, each project with its open objectives and what its threads are doing, the machines, and Day or night; under 900 px it folds into a Menu button in the band at the top. The tab's title counts what waits on you, "(3) Erudition", and starts with "Near limit · " while a listed thread is near its limit; a hidden tab keeps the count it had until you come back to it. Every view works from 400 px wide (beside a chat) to a full window, and by keyboard. When the system or Settings asks for reduced motion, nothing moves.

**A page you leave open stays current.** Home, a thread and a project show a new thread, a question, a Log line, a ticked box or a server switched off in a terminal within about two seconds. Once a second the tab asks whether anything changed, and loads only what did; the server keeps what it has read of the vault and reads only the files that changed. Nothing moves while you type, have text selected, hold a button or a key, or have a list open; it is drawn when you let go. If a thread or a project's note goes away while you type about it, your text stays on the page to copy. Memories and an open note follow their files as well. The Log, Health, Settings, search, a project's roadmap and a note you peek at beside another view are read when you open them, and stay as they were until you do so again.

**A page nobody touches gets quiet.** After five minutes without a move of the mouse over it, a click or a key it looks for news every 15 seconds instead of every second, so many open pages cost little. It catches up as soon as you touch it. A sync, an install or a compaction that you began on it, and text you haven't saved, keep it looking each second until they are done. When its login ends, or its thread goes to another account, a quiet page lets go of what it shows within a second, as any other. When you move a single note out of an account's folders, that account's page lets go of it the next time it looks for news, on a quiet page at most some 15 seconds later; a note it peeks at and the hits of a search stay until they are closed. A tab that the browser calls hidden doesn't look for news until you come back to it. It asks only whether its login and its thread still stand, every 5 seconds beside a thread and else every 30; an app that hosts the page, such as T3 Code, can call a page visible that isn't on the screen, and that page gets quiet.

### Home

![Home: the threads working now, the fullest one with its context bar and how it grew, what waits on you, and today's Log lines](https://raw.githubusercontent.com/Ralf090102/Erudition/main/docs/home.png)

The band at the top names the day and counts the threads working, what waits on you, the objectives open and today's Log lines.

- **Working now**: this machine's threads that are working, waiting or lately idle, fullest first. The fullest one leads as the panel, with its share full, its context bar coloured by what fills it, how it grew, and, on a thread of the account whose page it is, Compact. The others are cards, each with its bar. A thread opens its own page. Threads that T3 Code has in one group share one card, with the group's name, how many of its threads are open, and its fullest thread, or the fullest that waits on you when one does. Press it to see them all; the page remembers which groups you left open, and an account sees only its own threads of a group. A group of which one thread is known is an ordinary card with the group's name on it; on a project's page a group counts that project's threads and says, once it is open, how many are in other projects. A thread that works or waits shows a new group within 20 seconds, a quiet one within 70 when its project has something on Home, any other within ten minutes.
- **Waiting on you**: a thread that stopped to ask, a source that couldn't be read, failed checks, an access change to approve, blocked projects, machines that stopped reporting, and draft Log lines from the [transcript digest](#transcript-digest), in that order, five of a kind on Home and every one in the Waiting view. A waiting thread has "Open in T3 Code", which opens the thread so you answer it there; Erudition never answers for you. Its question is shown when the thread's transcript holds it, otherwise "<thread> is waiting on your answer". Drafts can be approved, edited or discarded, one by one or several at once, with a few seconds to undo. Everything else is shown with the command to copy or the note to open; the page never runs it for you. An item about another machine goes away once that machine runs `erudition doctor` on 0.13.0 or newer and the vault syncs; for a machine that was renamed or is gone, remove its `[hosts.<name>]` section from the manifest.
- **Today**: today's `## Log` lines, newest first, with the last few of yesterday's. The Log view holds the last 14 days, with the lines added since your last visit marked.

**Working, waiting and idle.** A thread's state is what T3 Code says of it:

| State | When |
|---|---|
| Working | T3 Code says the thread is in a turn (preparing, queued, starting, running, or waiting inside the turn) |
| Waiting | T3 Code says the thread holds a request open for you: a question or an approval. Waiting outranks working |
| Idle | neither. An idle thread stays on Home until its last turn is older than Idle threads in Settings (2 hours by default; 0 shows only working and waiting threads) |

When T3 Code doesn't answer, a thread whose transcript was written in the last 2 minutes counts as working, and none counts as waiting. The page asks T3 Code in the background, never while it draws a view.

Only sessions bound to a T3 Code thread on this machine are listed, so every row opens. A session that ran outside T3 Code isn't listed, and neither are threads on other machines: how full they are can't be read from here. There is no thread search and no archive; T3 Code has both.

A part your vault isn't set up for says `Off.` and why: Today and the projects need a [note interface](#note-interface), Health needs a [machine manifest](#machine-manifest), and Access needs a second account. Opening the page runs `erudition doctor` in the background when the last result is over a day old.

### The page of a thread

In T3 Code, each new thread you start with Claude Code opens its own page in the thread's browser.

![The page of a thread: how full its context is, Compact and how it grew in one panel, then its story and what fills it in five groups](https://raw.githubusercontent.com/Ralf090102/Erudition/main/docs/thread.png)

From top to bottom (in a window of about 1,400 px or more, the first three share a panel over the whole width, and what fills it, the drafts and the project stand at the right: that column stays in sight while the Story scrolls, and scrolls by itself when it is higher than the window):

- **How full it is**: the share of the point where the thread compacts by itself, in red once it passes Near its limit in Settings (80 % by default), with the tokens used, about how many turns are left (from the fifth step on) and how often it has compacted. Under it the context bar and its legend in five groups, and the hatched part that stays free before it compacts.
- **How it grew**, drawn as a ridge: a drop at each compaction, the largest steps marked with a dot that names the file in its tip (in a full window also beside the dot, with what it added), and a dashed line where it compacts. Each point tells the running total; the picture is also said in words to a screen reader.
- **Compact**, with about how much it would free beside it.
- **What fills it**: the five groups, largest first, each opening on its items. Settings decides which groups start open. "How it got here" in its head swaps the groups for the thread's turns.
- **Story**, newest first: notes read, notes changed with what changed in them, Log lines, compactions. A `.md` file outside the vault that the session read, with a read tool or a shell command, stands there with its folder ("Read plan.md · specs/v20"), and as "Searched" when only a search went through it. A file whose place the command doesn't make clear is its name alone. A note's name opens the note [beside the page](#search-notes-objectives-memories).
- **What a compaction left out**: under a compaction Story says how many notes and files its summary doesn't name. Opened, it lists the 40 largest with their size in tokens (≈) and whether they were read again since. A file counts as named by its name (of two files of one name, the one at the top of the vault or of the session's folder is meant when no folder is said); a note also without `.md` in a link or backticks, or where that name has a digit or hyphen or is all capitals.
- **"Show commands"** adds the shell commands the session ran, each where it belongs in time: its first line, with secrets masked, and "failed" when it did. Those that only look around or do everyday git work wait behind a button at the end of the list ("60 routine commands"), which puts them in their places in muted text. A command that can destroy work, or writes a file through a redirect, is never routine; nor is one that failed, unless it was a search or comparison answering no. A `git checkout` whose result says that files were put back is shown.
- **The project** of the repo, with its objectives, and the drafts waiting.

**What fills it.** The five groups are the same on the bar, the legend and the list, and every share is of one base, the point where the thread compacts:

| Group | What it holds |
|---|---|
| Conversation | your prompts, the replies, the compaction summary |
| Tool results | each tool's results with the file or note they touched, what subagents returned, the hooks' text, images |
| Connected servers | the MCP servers, each with its tools |
| Memory and notes | the CLAUDE.md files, memory files, skills, and vault notes read |
| System | the system prompt and the built-in tools |

"Free before it compacts" is the last row, and a note read more than once says so ("Beds.md read 3 times, ≈9k"). Each step of how it grew tells what it added. Numbers carry a mark for how sure they are:

| Mark | Source |
|---|---|
| none | exact: Claude Code's own count of the context at each answer |
| reported | as Claude Code's `/context` reports it |
| ≈ | Erudition's estimate: an item's characters, scaled so a step's items add up to that step's exact growth |

**How it got here.** The same context by turn, the newest first and open. A turn is what started it (your prompt, another thread's message, a background task's report, the thread's start, a compaction), how many items came in and their tokens (≈); it opens on the items in the order they came in. Under each item stands what brought it in:

| It says | It came in because |
|---|---|
| you, another thread, a background task | it is that message |
| Claude Code, hook: SessionStart | the program or a hook put it there |
| the model; the model, following tidy | the model asked for it, by itself or with that skill loaded |
| ≈ likely from … | the item named was the last one to mention that file before the model opened it |
| hinted by Erudition | Erudition's own [hint](#declared-inputs) had named the file |
| declared: always, declared: when planning, … | the project's note [declares](#declared-inputs) that file or note |

"≈ likely from" is a guess, since a transcript never says why a model opened a file. A shell command that read files lists them. The newest 40 turns show, with at most the 60 largest rows of each. The view is worked out from the transcript each time and stored nowhere.

**Turning parts of it off.** Servers and skills loaded and never used since the last compaction can all be turned off at once ("Turn off the N unused"), and every server and skill in the list has a switch: a server on or off, a skill on, off or name only. A change applies to every thread of that account from its next turn, and only to that account. It is written to the account's own `settings.json` (a server as a `permissions.deny` entry `mcp__<server>`, a skill under `skillOverrides`), which `erudition bootstrap` leaves in place. A toast offers Undo, "Changed here" lists what the page changed with "Turn back on", and the thread's story notes each change. A change's record is kept for 90 days after a newer one replaced it, and Undo never claims a setting you made by hand. What Erudition needs for that account has no switch, nor has what the vault's setup turns off ("Off by your setup") or a server whose name holds `__`, which no deny entry can name alone. A built-in tool, a CLAUDE.md or a single message can't be removed from the page.

**Compact** asks the thread to compact, with your instructions if you give any ("keep the file list"). Beside it is about how much it would free (≈): the Conversation and Tool results groups less what the last compaction kept. It sends `/compact` to the thread through T3 Code, which runs it after any turn in progress. While the thread is asking you a question it refuses, since the question would take the text as its answer. The check and the send are two calls to T3 Code, which has no way to refuse a message while a question is open, so a question asked in the moment between them still gets the text. T3 Code says when that happened, and the page then tells you nothing was compacted. When T3 Code is slow to say it took the message, the page says the compaction may still come and keeps watching for it. Compact is a plain button on purpose: whether compacting now is right is yours to judge.

**How it opens.** The session-start hook gives the agent a login link and asks it to open the link once, before its first answer. An agent told to use no tools or no browser won't. Threads an agent started are skipped when T3 Code says so. A tab you closed stays closed. To get it back, ask the agent to open Erudition.

**Turning it off.** Switch off "Open the page beside every new thread" in Settings, under Home. The setting holds for this account on this machine. Asking for the page still works.

**Without T3 Code**, run `erudition ui`. It has everything but the threads: Home lists none, and there are no pages of single threads.

**Limits.**

- The context figures and the story exist for Claude Code only.
- The items of the set-up groups come from Claude Code's own `/context`, run on a copy of the session that isn't saved; it asks no model. They are missing when `claude` isn't on the `PATH`; the items since the last compaction come from the transcript and show either way.
- How it got here starts at the last compaction, whose summary is its first turn. What a subagent read stays in its own window: under its result stand the most tokens that window held and the files it opened, by a tool or a command. Files that Claude Code loaded for it by itself (a `CLAUDE.md`, a rule) come last, are marked "Claude Code" and don't count as read. A subagent still at work, in the background too, stands in the turn that started it and says "still running"; its numbers follow within some ten seconds (on Windows up to about 25, and on a quiet page up to 15 more). It says "no end known" when nothing told of its end and it has written nothing for half an hour, as after a session that was killed. Subagents from before the last compaction aren't listed; one line says how many they are.
- On a work account's page, a note the account may not read is "a vault note", a file outside its own repos and its Claude folder is "a file", and search patterns, commands' arguments and prompt text aren't shown; only the program a command ran is. In Story, a command is a tool from a fixed list with its subcommand (`git commit`, `uv run pytest`), and everything else about it is left out: a program that isn't on the list is "a script", and a line that can't be read "a command". Such a command is named by its first part that isn't routine. Of a `.md` file outside the vault, Story tells a work account only when it lies, as its path is written and with the links on it followed, in its session's repo, its Claude folder, or a repo of a zone it may read. Of any other it says nothing, not even a count: so too of one whose folder is gone, whose name doesn't say where it lies, or whose path leads through a repo that account may not see.
- Until a thread of that account and model has compacted by itself, the compaction point is the model's window less what Claude Code keeps free.
- Notes a subagent reads or changes, and notes a shell command changes, don't show in the story, nor do the commands a subagent runs.
- A file that a shell command read is listed only when the command and its result leave no doubt: not one that wasn't there, nor one behind `||` or a test, nor one in a folder the command doesn't spell out.
- A thread without a title is called by the first prompt you typed; a message another thread sent names it only when you typed none.

### A project

A project on the rail, on Home or on a thread's page opens as a view of its parts. On top stands one panel. At its left is the first thing that waits on you for this project, with everything you can do about it, or else the objective that is next. At its right are the last 28 days, a bar for each by how much happened. Three columns follow: the facts (State, then Why, then the newest six Decisions with "All N", which loads the older ones when you press it), the work (Objectives, its threads with their bars, its Roadmap) and Activity at full height (its Log lines, objective ticks and dated decisions by day, newest first, with earlier lines 20 at a time). Why, each decision, each entry and each objective are one line until you press them; a decision then shows its why and what it beat, an entry its outcome. An objective whose day has come, or that a thread works on, stands there in full. The band counts open objectives, what waits on you, threads, and when it was last touched. The whole note is one click away ("Open the note"). Objectives can be ticked and added here, and a draft in the panel kept, changed or discarded; nothing else in the view writes.

**Objectives** stand in the groups of the note (`### Now`, `### Later`), six of each at first. Only the box ticks one; a press on its text opens it. A date and a colon at the very start of an objective are its day, as in `- [ ] 2026-12-30: look at the hints`: the row shows it at the right, "due 30 Dec" from that day on, and those with a day come first in their group. Next is the one with the earliest day that has come. If no day has, it is the first without a day, and else the one whose day comes first. It is never one that is in a thread, under another objective, or in Later or Someday.

![A project: what is next and the last 28 days, then State, Why and Decisions, the Objectives in their groups, and Activity](https://raw.githubusercontent.com/Ralf090102/Erudition/main/docs/project.png)

**Roadmap** shows what the project's repo plans, when the note's `repo:` names a [folder under `projects_root`](#rendered-views) that holds a `specs/` folder in the `/ticket` layout. It reads two kinds of file there, each time the view opens, and stores nothing:

- `specs/board.md`: a heading `## vN` for each version, and under it a table with the columns `Ticket` and `Status`; `#`, `Depends on` and `Wave` are used when they are there.
- `specs/vN/plan.md`: `status` and `build` from the frontmatter, the title, the first paragraph under `## Goal`, and the entries under `## Amendments`.

The versions stand on one line, newest first. Those whose plan says `status: building` start open (the newest, when none does), with their goal, their tickets by wave and what was amended; the others open on a click. A row or a version that couldn't be read says so.

**Inputs** holds the note's [declared inputs](#declared-inputs) against what the project's sessions of the last 30 days read (the newest 200 at most). Each target says in how many of the sessions that called for it it was read: every session for `always:`, and for `when` those with a prompt that held one of the words. "Never read" stands there once three sessions called for it and none opened it. Below, "Read often, not declared" lists the notes and Markdown files that three sessions or more read without being told to. Both are hints for you to edit the note by; nothing is changed for you. A `vN` counts any version's file and a spelled-out `v3` only its own. A search in a file counts as reading it; what a failed shell command read isn't counted. Sessions in which only a subagent read a target are counted apart ("by a subagent alone in 2 more"), and "never read" means that no subagent did either. The first look reads the transcripts, which can take some seconds. After that the eight sessions written last are read on from where they ended, another one that changed is read again, and while nothing changed the same answer is given. Nothing is written to disk.

**Links** span the first two columns as a graph: the project in the middle, a node for each note it links to, by kind (note, memory, Daily note, project), and the notes one step further as small dots. A node opens its note beside the page; hover or focus marks its edges and shows its whole title. One Tab stop reaches the graph, and the arrow keys move between its nodes. The layout is computed in the page, the same every time for the same links, and nothing in it moves. The graph shows up to 40 nodes, those with the most links first, and says how many more are not shown. "As a list" shows the same links grouped by kind; under 560 px the list comes first. To a screen reader the graph is one image named with its counts, then the list.

When the view is narrower than 980 px, the columns stack in reading order: the panel, the facts, the work, Activity, then Links.

### Search, notes, objectives, memories

**Add to inbox**, under Search in the rail, takes a line of up to 500 characters. Enter adds it as a note of its own in `00-Inbox/`, named by the time and its first words, once the 6 seconds in which the toast offers Undo have passed. It is a plain markdown note (`type: capture`), read and sorted wherever you sort your inbox today; the page has no inbox view.

**Search** (press `/`) looks through notes, memories and the last year's Log lines as you type, and shows the line that matches. All words must be in the note; each matches from its start, so `organ` finds "organize". You can narrow it to one project. The archive is left out unless you tick "Include archive". A result opens the note beside the page, at the matching line.

**Notes** show text, tables, checkboxes, images, links and the notes that link to them, with a contents list on a long note. What only Obsidian can draw, such as a canvas or a Dataview block, shows as its source with "Open in Obsidian". There is no note editor. A note named in a thread's Story, a project's Links or a search result opens in a panel beside the view, so you keep your place: Escape closes it, and "Open note" goes to the note's own view.

**Objectives** of a project or area note can be ticked, unticked, added, reworded and moved between Now and Later, but not deleted. A ticked one stays in its place, greyed, until you leave the project's page. If someone changed the line in the meantime, the page shows the new text and writes nothing; if another program holds the file, it says so, and nothing was changed.

**Memories** lists the vault's and the ones Claude Code keeps per project in its own folder, grouped by the project their sessions work on; a folder whose sessions work on no project you can see keeps its folder's name (`code-garden` for `-code-garden`). You can correct or delete one. Deleting asks first, and "Deleted in the last 30 days" brings it back, with its line in `MEMORY.md`. At the top is what is **new since you last looked**: memories saved and decisions recorded since you last pressed the button there, "Mark all 33 seen" (before the first time, those of the last 7 days), also counted beside Memories in the rail. Up to 200 of them are listed; what goes beyond is told as a number.

In a window with 1,100 px of room or more, Memories has two halves: the list at the left, and at the right what you chose in it. A decision shows its reason and what it beat, with a button to its note; a memory shows its whole text, to correct or delete it there. The view opens with the newest of what is new. The arrow keys, Home and End move through the list, Tab goes on to what is chosen, and "Next" stands at its end. Reading marks nothing as seen: only the button does. With less room each memory opens in its place. What you chose and the word you narrowed the list by stand in the address, so both are there after a reload or on the way back.

**To tidy**, above the memories and closed at first (a line of the list in the two halves), names memories that nearly repeat each other, side by side, and those older than 60 days that no thread on this machine is known to have opened in the last 60. If this machine keeps its sessions for less than that, it says so and lists none. Nothing is deleted by itself: you edit, delete, or press "Keep", which hides a memory or group for 180 days or until its text changes; "Bring back" shows all kept ones again. A memory counts as opened when a session read, changed or saved it, or was given it by Claude Code. What can't be told counts as opened, but some reads leave no name behind: a search from a folder above, or a script written in one call and run in a later one. So look at a memory before you delete it.

### Settings

![Settings, on its Appearance tab: day or night, the accent, the theme, motion, and a preview](https://raw.githubusercontent.com/Ralf090102/Erudition/main/docs/settings.png)

Six tabs across the full width. A change shows at once and holds for this account on this machine.

| Tab | What it holds |
|---|---|
| Appearance | Day or night (Day, Night or System), the Accent, the Theme, Motion (System, On or Reduced; Reduced also follows the system), and a preview of both appearances |
| Home | Idle threads (0 to 24 hours, 2 by default), Lines in Today (5 to 50, 12 by default), Open the page beside every new thread. Threads on other machines are not shown |
| Context window | Near its limit (50 to 95 %, 80 by default), How What fills it opens (Largest, All or None) |
| Account and access | which account this page is, and what it Reads and Writes. On the personal account's page also what every other account may do, to [change and approve](#access-from-the-page) |
| Machines | each machine, its state (Fine, Failed checks, Silent, Never reported, Report can't be read) and when it last reported; and who may [open this page from another machine](#your-other-machine) |
| About | the running version, what is ready to [install](#upgrading), Look for new versions (daily or off), Health, the fonts and their licences, and Sign out of this page |

### Themes

The page draws one look, Ridge: a near-black ground at night (`#0b0b0c`), warm paper by day (`#f4f1ec`), one red accent (`#d42a20`), and one contrasting panel a view for the thing that leads it. Ridge is the one theme built in. The accent can be set to any colour in Settings; the page derives the rest from it.

Your own themes go in the vault, one JSON file each in `System/erudition-themes/`, so every machine has them, and are listed under Theme in Settings. A theme names a canvas and an accent, and the page derives every other colour:

```json
{"name": "Heather", "canvas": "#f6f4f8", "accent": "#7a4fb0",
 "colors": {"error": "#b3261e"},
 "variants": {"dark": {"canvas": "#141218"}}}
```

`colors` sets single roles, and `variants.light` or `variants.dark` sets them for one appearance. The roles a file may set:

- the ground and text: `canvas`, `surface`, `text`, `textMuted`, `border`, `input`, `rule` (the rulers' line and ticks), `focus`, `error`, `ok` (a working thread's dot);
- the accent: `accent`, `accentForeground`, `accentSurface`, and `accentFill` with `accentFillForeground` (the one filled button);
- the panel: `panel`, `panelText`, `panelMuted`, `panelAccent`;
- the context bar's five groups on the canvas, `contextConversation`, `contextToolResults`, `contextServers`, `contextMemory`, `contextSystem`, and the same five on the panel, `panelContextConversation` to `panelContextSystem`;
- the notes: `codeBackground`, `changeBackground`, `searchMatchBackground`.

The shape is T3 Code's, so a T3 Code theme file mostly works; keys the page doesn't use are left out. Colours are `#rgb` or `#rrggbb`.

A theme changes colours and nothing else. The fonts (Anton, Montserrat and DM Mono, bundled with the package: the page never fetches anything from another host), the rulers between areas, the hatching, the corners and the layout are the same in every theme, and a theme file holds no CSS and can't run or load anything.

Every colour the page derives reads well (WCAG AA) on what it sits on, light and dark, whatever accent you pick, and the bar's five colours stay apart for the common kinds of colour blindness; they never carry meaning alone, since the legend and the labels say the same. A colour your theme sets itself is used as it is, and if it reads badly, Settings says which pair. A file that isn't JSON or is over 64 KB is listed with the reason, and the other themes still load. A work account sees a theme only if it may read that file.

### Coming from 0.17

- **Home lists threads, not sessions.** Recent sessions are gone from Home. It lists this machine's threads that are working, waiting or lately idle, and only those bound to a T3 Code thread; without T3 Code it lists none.
- **One built-in theme.** Ridge replaces the five built-in themes (`erudition`, `paper`, `slate`, `moss`, `dusk`); a page set to one of them shows Ridge. Your own theme files load as before. A file that sets 0.17's `contextSetup` or `contextNotes` sets `contextSystem` or `contextMemory` in their place, and Settings notes it.
- **Settings moved.** The theme, accent and day or night left the foot of Home for Settings → Appearance; "Open this page in every new thread" is now "Open the page beside every new thread" in Settings → Home.
- **A project opens as a view** of its parts, with its links as a graph, instead of the whole note.
- **Compact now** is "Compact", a plain button beside what it would free.

### Who sees what

The [account](#access) that runs the command, or whose session opened the page, gets its own page. The personal one shows the whole vault and every account's threads and memories on this machine. A work account's, headed with its name, shows its zones' notes, projects, Log lines and drafts, its own threads, checks and access, and says nothing of what it leaves out. It changes objectives where the account may `write`, and "Add to inbox" writes to the inbox of the account's own zone (`00-Inbox/<Account>`); an account without one has no such field. It shows the vault's memories the account may read, and changes only those in the account's own Claude folder. Both can be open at once on one server.

**The links graph** of a work account's project holds only notes the account may read: a note it may not read is left out of the nodes, the edges, the dots and every count, so nothing says that a hidden note exists.

**The roadmap** shows on a work account's page only when the repo belongs to a zone that account may read. Any other `repo:` its note names gives no section, whether or not such a folder is there.

**Inputs and How it got here** follow the same rules on a work account's page. Only the account's own sessions are counted, a note it may not read isn't listed or counted, and of a repo its zones don't let it read, Inputs says only what the note itself declares and how many of the account's own sessions read it. How it got here names a file there only in a thread whose own project has that repo, and it reads who or what started a turn, not the text of a prompt. Of the notes and files that a compaction's summary doesn't name, those the account may not know of are neither listed nor counted, and change nothing in the list.

**Who can open it.** The server listens on `127.0.0.1`, so no other computer reaches it, unless you open the page to [your other machines](#your-other-machine). A link works once, within a minute (15 minutes for a thread's), and logs in that browser tab only, for 7 days: a reload keeps it, and so does a restart of the server. Any other tab or browser on the same address is asked to run `erudition ui` again. So another user of the computer who finds the address, a website you have open, or an agent that opens the page in its own tab gets nothing. It doesn't protect against programs running as you. They can read the vault's files without it.

A tab sends its key only to a server that has just proved it knows the login, and a tab that closes or reloads never sends it, so another program that took the address doesn't get it. On disk are only hashes of the keys. What is left open:

- the text (not the key) that a tab sends as it closes, in the seconds before it noticed that the server stopped;
- a hostile program that held the address while no server ran, and whose page was opened there. It can keep a key from the tab's storage, or a script in the browser, until the server is at that address again;
- the value for the goodbye that such a program catches from a tab that closes. With it, it can add a line to the inbox, and approve or discard a draft whose text it knows, for up to 7 days and at that address only.

An agent in a T3 Code thread can read a tab you leave open there, so in a work thread open the work account's page, never the personal one. A terminal you open yourself counts as personal unless it sets `CLAUDE_CONFIG_DIR`.

### Your other machine

You can open the page of one of your machines from another one, say the desktop's from the laptop. It is off until you turn it on. Both machines need:

- Erudition 0.25.0 or newer;
- [Tailscale](https://tailscale.com), signed in as you, with MagicDNS and HTTPS certificates turned on for your tailnet (in its admin console, under DNS);
- the same vault, with a [machine manifest](#machine-manifest) that has `[git_sync] enabled = true` and a `[hosts.<name>]` section for each of the two. The address travels with the vault's sync; without these the page knows of no other machine and shows no switch.

On Linux, Tailscale changes this only for root or a named login, so run `sudo tailscale set --operator=$USER` once on the machine whose page you want to open. Then, on the personal account's page:

1. On the machine whose page you want to open: Settings, Machines, "Open this machine's page from your other machines". The tab then shows its address.
2. There, "Show a code". It is good for one machine and for ten minutes.
3. On the other machine: Settings, Machines, "Enter a code". Type it beside the first machine's name and press Pair. If there is no field yet, the address hasn't come with a sync: press "Look again".

From then on that machine's name in the sidebar is a link. It opens in the same tab, with a strip on top that says whose page it is and leads back; the browser's Back does the same. If it doesn't open, the page says why: the switch is off there, Erudition isn't running there, or the machine can't be reached. To go both ways, do it once in each direction. Each account sees what it sees at that machine's own page. A tab that belongs to a T3 Code thread leads to no other machine.

Everything works there but changing access, installing a version, and opening the page to machines or pairing them: the page says at which machine that is done. "Open in Obsidian" opens the note in the vault you sit at. While the switch is on, that machine's server keeps running without a page. A restart, or Ctrl-C, still ends it: the page then says to start a thread there, or run `erudition ui`.

A pairing ends 30 days after its last use, or when you press Remove at the machine whose page it opens (Settings, Machines, "Paired machines"); the other machine's open tab ends with it. Turning the switch off keeps the pairings and closes the page to all of them.

**What it gives away.** Only devices signed in to your tailnet as you get an answer: nobody you share a machine with, no tagged device, nothing from the internet. The first time also takes the code. After that the pairing is kept in a file on the other machine (`.erudition/ui-paired.json`), and with it whatever runs there under your login can use your personal page as you do, without a code: read every note, approve drafts, change memories, compact a thread. What it changed stays when the pairing is gone. `git-guard` refuses a work account's plain commands on the file (`cat`, `cp`, `grep -r`, a line of Python that opens it), but not every program that can read a file, and never what a script does. So pair a machine only if you'd leave your personal page open on it. If one is lost, press Remove at the machine that it could open, and take it out of your tailnet. Tailscale's HTTPS certificates put your machines' names and your tailnet's name on a public list.

**Closing it by hand,** when the page doesn't start: `tailscale serve status` shows the entry, on a port from 21700 to 21799, and `tailscale serve --https=<that port> off` takes it out. Then delete `.erudition/ui-machines.json` in the vault while no `erudition ui` runs: it says that the switch is on, and the next start would open the page again. That also ends the pairing of every machine that may open this one's page; what this machine may open stays. Leave the other entries: T3 Code has one of its own.

### Opening and stopping

`erudition ui` stays in the terminal. Unless the page is open to your other machines, it ends about 10 seconds after the last page is closed, or after 10 minutes without a sign of one (a crashed or force-quit browser). Ctrl-C ends it at once. A server started for a thread runs in the background and ends 8 hours after its last use, with the same exception. An action whose undo time was still running when the browser was killed isn't saved: a draft is still there next time, a line typed for the inbox is lost. Closing the page the usual way sends both. When a change gets no answer, the page asks once more, and the same server doesn't do it twice; if there is still none, the page says that it may be saved already. Running `erudition ui` again while it runs opens another page on the same server. `--no-open` prints the link instead of opening the browser.

**The address stays.** A vault's page keeps one address, so a tab works again once a server runs: while Erudition doesn't answer, the tab says so and comes back by itself. If it saw an install begin, it says that this is why, for 90 seconds; after those it says that Erudition hasn't come back since, and goes on trying. If another program holds the port by then, the server takes the next free one, and tabs log in again, since a login counts only at the address it was made at. After an update of Erudition, or when an account's access changed, the page reloads by itself, once no text you typed is unsaved.

**Signing out** (Settings, About) first sends the drafts still held. If one gets no answer within 5 seconds or is refused, the page stays and says so; signing out again leaves anyway. The same when the server doesn't take the sign-out itself: the login then ends by itself within 7 days.

### What is stored where

Notes, objectives, Log lines and the vault's memories are markdown in the vault. The page keeps no copy of them. Everything else is in `{vault}/.erudition/`, on this machine only. The folder carries its own `.gitignore`, so it is never committed.

| In `.erudition/` | What it holds |
|---|---|
| `search.db`, `lint.json`, `sessions/` | caches, rebuilt when missing: the search index, the last lint, context sizes |
| `threads/` | which session runs in which T3 Code thread, for 60 days |
| `memory-trash/` | memories deleted in the page, for 30 days; often the only copy left |
| `ui-address.json`, `ui-logins.json` | the page's address and its vault's folder, and the logins of its tabs as hashes of their keys, for 7 days |
| `ui-machines.json`, `ui-paired.json` | whether [your other machines](#your-other-machine) may open this page, and which are paired (hashes of their secrets); and this machine's own secrets for the pages it may open |
| `ui-settings.json` | the page's settings and the groups left open, per account |
| `ui-seen.json`, `ui-seen-<account>.json` | the Log lines your last visit showed, one file per account |
| `ui-marked.json`, `ui-marked-<account>.json` | when you last marked what is new in Memories as seen, one file per account |
| `ui-counts.json`, `ui-counts-<account>.json` | how often you opened the page, searched, and went to Obsidian, per day for 60 days, one file per account; sent nowhere |
| `memory-keep/` | which memories and groups you chose to keep in "To tidy", per account, for 180 days |
| `latest.json`, `upgrade-run.json`, `upgrade.log` | PyPI's newest version when it was last asked, and the last install started from the page |
| `hints/` | which [declared inputs](#declared-inputs) each session was told of, without their text, and how far it knows what came in, for 60 days |
| `arrivals/`, `catch-up.log` | what the last pulls [behind a start](#newer-notes-behind-a-start) brought, and what failed in them |
| `captures/` | which lines from "Add to inbox" were written and where, the last 200 per account, so that none is written twice |
| `sync.json`, `doctor/` | the last sync, the last `doctor` results |
| `digest-state.json`, `git-counted/`, `verdicts.jsonl` | the [digest's](#transcript-digest) state |

## Configuration

| Setting | Env var | `erudition.toml` key | Default |
|---|---|---|---|
| Vault path | `ERUDITION_VAULT_PATH` | `vault_path` | *(required, one or the other)* |
| Auto-commit on write | `ERUDITION_AUTO_COMMIT` | `auto_commit` | `false` |
| Memory taxonomy | — | `[taxonomy.*]` | the four types above |
| Memory folder | `ERUDITION_MEMORY_FOLDER` | `memory_folder` | `Memory` |
| Where memories are copied to | `ERUDITION_LOCAL_MEMORY_DIR` | `local_memory_dir` | Claude Code's memory folder |
| Which sessions the `stop` hook copies them for | `ERUDITION_MEMORY_MIRROR` | `memory_mirror` | `vault` (or `everywhere`) |
| Session-start note (for the optional hook) | `ERUDITION_SESSION_START_NOTE` | `session_start_note` | `Memory/CURRENT.md` |
| Config file location | `ERUDITION_CONFIG` | — | `./erudition.toml` if present, else `~/.config/erudition/erudition.toml` |
| Machine manifest | — | `manifest_path` | `System/machines.toml` |
| Host key | `ERUDITION_HOST` | — | short hostname, lowercased |
| [Account](#access) | `ERUDITION_SCOPE` | — | unset (the account comes from `CLAUDE_CONFIG_DIR`; set, it narrows the personal account to that account) |

An env var always wins over the config file for the setting it covers. Hooks also take the vault from the Claude Code project folder, after `ERUDITION_VAULT_PATH` and before the config file. The `erudition.toml` in the working folder counts for commands and for the personal account's MCP server; the hooks, the digest that a session's end starts and a work account's server read the machine's file only. Full example with every option: [`erudition.example.toml`](https://github.com/Ralf090102/Erudition/blob/main/erudition.example.toml).

## Development

```bash
uv run pytest          # uv installs the dev group by default
# or, with pip 25.1+:
pip install -e . --group dev
pytest
```

**Dependencies.** Dependabot opens PRs for `uv.lock` and for the actions once a week, with versions at least 7 days old. The Dependencies workflow looks at them once a day, and by hand with `gh workflow run dependencies.yml`.

- It merges an update of `uv.lock` when each changed package is a patch or minor update (for 0.x a patch only), PyPI names the same publishing repository for the new version and the one before it, the new version isn't withdrawn, every commit is Dependabot's own, and the required checks are green on that very commit. Anything else gets one comment with the reasons and waits for a person.
- A run merges one PR at most. The next one merges after Dependabot has rebased it.
- An update of an action always waits, since GitHub lets no workflow's own token change a workflow. The comment says whether the new pin is the commit its tag names.
- A merged update releases nothing, and starts no run on `main`: the next merge's run covers it.
- GitHub turns the daily run off after 60 days without activity in the repository. `gh workflow enable dependencies.yml` turns it on again.

**What runs.** A change to `erudition/`, `tests/` or anything else that isn't a text runs the whole suite, once: `main` doesn't test again the files that the merged pull request had tested, and runs only what that left out (Windows with the newest Python). A pull request that changes only texts (`specs/**/*.md` and the `.md` files at the root) runs the tests that read them, `pytest -m texts`. The job `look` of each run says what it runs and why.

**macOS.** A pull request runs on Windows and Linux; a release PR also runs the upgrade between versions on macOS. The Daily Mac workflow runs the whole suite there: right after each release, once a day when `main` changed, and by hand with `gh workflow run daily-mac.yml`. Nothing waits for it. A red run on `main` or on a release opens the issue "The tests are red on macOS" with the names of the failed tests, and the next green one closes it.

## Releasing

For maintainers. A version is published only from a release PR's merge, by CI; nobody pushes a tag.

1. Open a PR from `release/<x>` that sets `__version__` in `erudition/__init__.py` to `<x>`, which must be greater than the current version. The required `release-check` job verifies it, and rejects a `__version__` change on any other branch.
2. Merge it. When Tests passes on `main`, the Release workflow builds the wheel, publishes `<x>` to PyPI with Trusted Publishing (the `pypi` environment allows `main` only) and creates the tag `v<x>` on the merge commit.
3. Open the Release run for **your** merge SHA and read its `decide` line. There are three outcomes:
   - **Released:** `release-check: publish: releasing <x>`, and the run goes green.
   - **Nothing to do:** `release-check: none: no new version (v<x> at <sha>)`, `release-check: none: v<x> already released at this commit`, or, while a release merge just before it is still running, `release-check: none: v<x> is released from <short> (its own Release run publishes it; dispatch there if that run failed)`. An ordinary merge ends here.
   - **Red, with a reason**, for example `release PR #<n> merged but v<x> already exists at <sha>; open a new release PR`. Another release PR took the number, so open a new one with the next version.

Once the tag is made, the run's last job starts the whole suite on macOS on it. If only that job is red, the version is out: rerun the job alone.

Pushing a tag by hand starts nothing.

## Recovery

Every Release step is safe to repeat: files already on PyPI are skipped, and an existing tag at the same commit passes. A rerun finishes only what is missing.

- **A failed or partial Release run.** Rerun it, or run Release with `workflow_dispatch` and the release merge's full 40-character SHA, from `main`. A shortened SHA, or a commit that isn't on `main`, is refused: `release-check: dispatch sha <sha> is not a full commit on main`. So is a commit that isn't a release merge (its merged PR isn't `release/*` and it doesn't change `__version__`), because publishing it would put a later tree under the version: `release-check: dispatch sha <short> is not a release merge (it doesn't change __version__); dispatch on the release merge`. A commit inside a merged PR that isn't its merge (an earlier commit of a rebase-merged PR) is refused too, since that tree lacks the PR's later commits: `release-check: dispatch sha <short> is inside PR #<n>, not its merge; dispatch on <merge short>`.
- **`release-check: dispatch sha <short> publishes nothing: …`** A dispatch publishes only a commit whose own Tests run on `main` was green. The line says what that run came to: red, cancelled, not over yet, or not among the newest hundred runs on `main`. Rerun it (or wait for it): once it is green it starts Release by itself. If its fault is in the code, open a new release PR with the next version.
- **No Release run, or a skipped one, after a release merge.** Tests on that merge failed or was cancelled. Rerun Tests on the merge; when it is green, Release follows.
- **`release-check: none: v<x> is released from <short> (its own Release run publishes it; dispatch there if that run failed)`** (an ordinary merge landed on top of a release merge that isn't tagged yet, while that merge's Tests run was still going or had passed under 10 minutes before, or its own Release run, titled `Release <sha>`, was still going). Nothing to do unless that run then fails; if it does, dispatch Release on `<short>`'s full SHA, not on the later commit.
- **`release-check: v<x> is unpublished and its release merge <short> has no run pending: dispatch Release on <short>`** (the same, but that merge's runs are over: its Tests failed, or its Release run finished without publishing). Rerun its Tests if they failed, else dispatch Release on `<short>`'s full SHA. The sibling `<x> is on PyPI but untagged and its release merge <short> has no run pending: dispatch Release on <short>` has the same fix.
- **`v<x> is unpublished: dispatch Release on the release merge`** (no tag for `<x>`, and no earlier commit on `main` changed `__version__`, so the commit that did wasn't seen as a release merge). Dispatch Release on the release merge. The sibling line `<x> is on PyPI but untagged: dispatch Release on the release merge` has the same fix.
- **`tag v<x> exists but PyPI has no <x>; investigate`.** The Release run tags only after publishing, so this tag was pushed by hand. Check where it points, delete it (`gh api -X DELETE repos/<owner>/<repo>/git/refs/tags/v<x>`), then dispatch Release on the release merge.
- **A bad release.** Yank it on PyPI, then open a new release PR with the next patch version. A version number is never reused. If it is bad on macOS alone, which the run after the release shows, lower the vault's pin instead (edit `pins.toml`), so that no other machine is offered it, take a Mac that installed it back with `erudition upgrade --back`, and fix it in the next version.
- **Rolling a machine back.** `erudition upgrade --back`, or for any other version `erudition upgrade --to <x> --older`; see [Upgrading](#upgrading). While the vault pins a newer version than `--to` installed, doctor's version check fails; lower the pin to clear it.
- **An upgrade that was killed.** Run `erudition upgrade` again: it finishes or undoes what was begun, and starts the page's server again if that run had stopped it.
- **`erudition` isn't there, doesn't start, or says that it is damaged or that no version can run; or every command of a work account is refused because Erudition couldn't check it.** Close every session and run `uv tool install --force --no-cache erudition-mcp`, then `erudition upgrade`, which makes the version in use anew, whatever of it was damaged. `--no-cache` is needed where uv makes hard links, as on Windows: a file that was damaged in place is damaged in uv's cache too, and an install from there brings it back, also with `--reinstall`. `uv cache clean` empties that cache, for every program that uses it.
- **`uv tool upgrade --reinstall erudition-mcp` fails, and uv names `exclude-newer-package` and a date in 1970.** uv's receipt says so where `erudition upgrade` replaced an install from source: uv had to take the wheel that was checked, and no other build of that version. Do what the entry above this one says: that install writes a new receipt.
- **uv's cache is damaged.** `erudition upgrade` notices it: a new version that isn't what was released, or fails a check, is made once more without the cache. That downloads the dependencies again, so it needs the network.
- **An `erudition-mcp.prev` beside the uv tools folder** (`uv tool dir`, one level up) is left from an upgrade by 0.21 or older that was killed. If `erudition-mcp` is missing in the tools folder, or has no `uv-receipt.toml`, delete what is there and rename `erudition-mcp.prev` to `erudition-mcp` in its place.

## Status

Early stage. Config-driven vault path, generalized taxonomy, the write-safety toggle (including dry-run previews), the taxonomy-aware memory tools (`save_memory`, `sync_memory`, `list_memory_types`, `append_to_note`, `str_replace_in_note`), a rebuildable FTS5 search index, and a real, repo-tracked test suite are all done. Since 0.3.0, a vault's machine manifest drives portable hooks, `erudition bootstrap`, and `erudition doctor` on Windows, macOS, and Linux; 0.4.0 added the note interface, lint and rendered views; 0.5.0 added the optional transcript digest; 0.6.0 added scopes, so one vault serves a personal account and work or client accounts; 0.7.0 turns them into [accounts, zones and grants](#access), approved into a lock; 0.8.0 adds grant suggestions for linked notes and `doctor --json`; 0.9.0 publishes each release from a merged release PR and adds `erudition upgrade`. 0.10.0 counts commits on every local branch and worktree once, and keeps each reviewed digest draft with its verdict. 0.11.0 drafts session lines with a prompt chosen by an eval of the summariser, in safe mode. 0.12.0 is a smaller codebase with the same interface: failures that used to be swallowed now surface, and 0.6.x manifests are no longer migrated. 0.13.0 adds [the home screen](#the-page) and stops the memory sync from touching files it didn't write. 0.14.0 gives every account its own home screen and keeps other accounts' conversations, in Claude Code's files and in T3 Code's threads, [out of a work account](#what-it-protects-against-and-what-it-doesnt). 0.15.0 gives each thread [its own page](#the-page-of-a-thread), adds search, reading, objectives and memories to the home screen, and syncs the vault [from sessions in any repo](#syncing-from-other-repos). 0.18.0 redraws [the page](#the-page): Home lists the threads working now with what fills each, a project opens as a view of its parts with its links as a graph, and a Settings view holds the look. 0.19.0 lets you act from it: a line for the inbox, an objective on a project's page, the project's roadmap, a thread's commands, and notes read beside the page. 0.20.0 lets a project's note [declare what a session on it should read](#declared-inputs), names it to the session when a prompt calls for it, and shows whether it was read and how a thread's context came to hold what it holds. 0.21.0 keeps [the page](#the-page) current while it is open, at an address that stays, answers faster, shows in a thread's story which files outside the vault it read, and never starts a program from the folder a session was opened in. 0.22.0 keeps each version in a folder of its own, so that [an upgrade](#upgrading) needs nothing closed and can be taken back, installs from the page what [the vault pins](#the-version-a-vault-wants), and reads a shell command as the shell does before a work account runs it; the page lists memories to tidy, and the notes and files that a compaction's summary left out. 0.23.0 counts what a subagent read apart from the session's own reading, says before an approval what every account gains and loses, and lets a work account lint its own notes. 0.24.0 changes [access](#access) from the page, judges PowerShell commands as it does the shell's, and refuses a commit with a token in it. 0.25.0 puts the threads that T3 Code groups on one card, opens the page from [your other machine](#your-other-machine), refuses a work account's commands also when Erudition itself is broken there, and asks again when an answer is lost, so that nothing is called done that isn't. 0.26.0 lets no session [wait for the network](#syncing-from-other-repos), tells an open one once of the notes that came in, and makes hooks and open tabs cost less. 0.26.1 makes no folder at the old place of [a vault that was moved](#bootstrap-and-doctor), and its page goes on at the new one. 0.26.2 is the first that [waits for no whole run on macOS](#releasing), and mends five small faults of the page and `doctor`. 0.26.3 lets open tabs stay quiet beside T3 Code's threads too. 0.26.4 keeps a day's Log and its [drafts](#transcript-digest) apart when two machines wrote to it between syncs. 0.27.0 shows [an install from the page](#upgrading) step by step, also while the page's server is away for it, and says why one failed. Live on PyPI as `erudition-mcp` since 2026-08-10. Expect breaking changes before a 1.0 release.

## License

MIT. See [LICENSE](https://github.com/Ralf090102/Erudition/blob/main/LICENSE).
