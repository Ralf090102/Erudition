# Erudition

Portable, typed, git-friendly memory for AI agents.

Claude Code's built-in memory is local-only and opaque. It lives inside Claude Code itself, isn't portable across machines, and isn't something you can casually read, diff, or edit by hand. Erudition is an [MCP](https://modelcontextprotocol.io) server that gives an agent read/write access to a memory store that's none of those things: a plain folder of markdown files, organized around a real taxonomy instead of a junk drawer, editable in whatever notes app you already use, and portable across every machine you own via git.

This README covers what Erudition does and how to install it. For the reasoning behind why it's built this way, and just as importantly, why it isn't built several other, more obvious ways, see [WHY.md](./WHY.md).

## What it is

- **An MCP server.** Works with Claude Code, Claude Desktop, or any other MCP-compatible client, exposing fifteen tools (see [Tools](#tools) below).
- **A markdown vault, not a database.** Every memory is a `.md` file with YAML frontmatter, in a folder you fully control. No proprietary format, no service to run, no account to create. Obsidian is a good viewer/editor for it, but Erudition doesn't require Obsidian. Any plain-text editor works.
- **One vault, several Claude accounts.** A personal account sees the whole vault; a work or client account runs in a [scope](#scopes) and sees only its slice: its own notes folders, a few shared files, its own Log lines. Each account keeps the same tools, hooks and skills.
- **A taxonomy, not a junk drawer.** Memories are typed (`user` / `feedback` / `project` / `reference` by default), so an agent (and you) can tell "a fact about how I like to work" apart from "a fact about this specific project" at a glance.

## What it isn't

- Not a hosted product. It runs locally, wherever your agent runs.
- Not a "chat with your notes" RAG plugin. Erudition is about agent *memory* (what an agent should remember across sessions), not general document search.
- Not a replacement for Claude Code (or Claude Code's own memory). It's a layer on top, and it's designed to stay small rather than grow into a competing agent runtime.

## Quickstart

### 1. Install

```bash
pip install erudition-mcp
```

Or, for local development:

```bash
git clone https://github.com/Ralf090102/Erudition.git
cd Erudition
pip install -e .
```

Either way, this installs the `erudition` command (the PyPI distribution is named `erudition-mcp`; the import path and CLI command stay `erudition`).

**Upgrading on Windows.** Every open Claude Code session runs `erudition`, and Windows locks a running `.exe`, so close all Claude sessions first, then `uv tool install --force erudition-mcp==X`. If an upgrade was interrupted halfway and `erudition` no longer starts, install straight into the tool's own environment:

```powershell
uv pip install --python "$(uv tool dir)\erudition-mcp\Scripts\python.exe" erudition-mcp==X
```

### 2. Point it at a vault

Erudition needs to know which folder is your vault:

```bash
export ERUDITION_VAULT_PATH="/path/to/my-vault"
```

That's a complete, valid setup on its own. If you want the auto-commit toggle or a custom taxonomy, write an `erudition.toml` instead (or alongside). Copy [`erudition.example.toml`](./erudition.example.toml) and see the [Configuration](#configuration) table below for every option.

### 3. Connect it to your MCP client

For Claude Code, add it to your MCP server config:

```json
{
  "mcpServers": {
    "erudition": {
      "command": "erudition",
      "env": {
        "ERUDITION_VAULT_PATH": "/path/to/my-vault"
      }
    }
  }
}
```

Restart your client. You should see all fifteen tools below available.

Erudition keeps a small search index at `{vault}/.erudition/`. It's a rebuildable cache, not real content, so add `.erudition/` to the vault's own `.gitignore`.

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
| `scope_info()` | Which part of the vault this session sees: `personal (full vault)`, or a scope's folders, shared entries and projects. |
| `sync_memory()` | Mirror the vault's memory folder out to a configured local memory directory. |
| `rebuild_search_index()` | Force a full rebuild of the search index from scratch. Rarely needed, since `search_notes` already self-heals from a cheap per-search staleness check; mostly a manual escape hatch for recovery or peace of mind after a large batch of external edits. |

## Scopes

Two Claude accounts often share one machine, a personal one and one for an employer or a client, while the second brain stays one vault. A scope gives the second account the same tools, hooks and skills on its own slice of that vault, and keeps everything else out of its sessions.

A scope is declared in the [machine manifest](#machine-manifest). The `[scopes]` table holds the defaults every scope gets, and each `[scopes.<name>]` table adds one scope:

```toml
[scopes]
shared = ["Memory/writing.md", "Templates"]    # read-only in every scope
skills = ["tdd", "ticket"]                     # folders of [bootstrap] skills_dir to link into the scope
claude_md = "System/Claude/CLAUDE.scope.md"    # template for the scope's CLAUDE.md

[scopes.acme]
notes = ["01-Projects/Acme", "00-Inbox/Acme"]  # read-write
config_dir = "~/.claude-acme/.claude"          # the account's CLAUDE_CONFIG_DIR
```

A scope table can also set its own `shared`, `skills` and `claude_md`, which replace the defaults for that scope. A machine whose config folder lives elsewhere sets `scope_config_dir = { acme = "D:/claude-acme/.claude" }` in its `[hosts.<name>]` section. The scope's projects are not listed anywhere: they are the `type: project` notes in its `notes` folders, one or two levels below the projects folder (`01-Projects/Acme/Acme.md`, `01-Projects/Acme/Client-App/Client-App.md`).

Setting `ERUDITION_SCOPE=acme` (bootstrap puts it in the scope's MCP entry) switches the server to scope mode:

| Tool | In scope mode |
|---|---|
| `read_note` | only paths under the scope's `notes` folders or `shared` entries, checked as written and with links followed; anything else is refused without saying whether it exists |
| `list_notes`, `search_notes` | only notes the scope can read; a folder outside the scope is refused, and hits are filtered before any line is read for a snippet |
| `write_note`, `append_to_note`, `str_replace_in_note` | only under the scope's `notes` folders; `shared` entries are read-only |
| `append_log_line` | only for the scope's projects |
| `list_pending`, `resolve_pending`, `recent_log` | only Log lines about the scope's projects; `["all"]` means all of the scope's lines |
| `rebuild_search_index` | allowed; reports the scope's note count |
| `save_memory`, `sync_memory`, `list_memory_types` | refused: memory tools are personal-only |
| `scope_info` | the scope's folders, shared entries and projects |

The hooks take `--scope <name>` (bootstrap writes them that way):

- `session-start` injects a short brief instead of `CURRENT.md`: the project mapped to the current repo (`[automation.projects]`), else the scope's top project, with its open `### Now` objectives, its last Decisions, the repo's next ready ticket and the scope's recent Log lines. It renders nothing.
- `stop` lints only the scope's notes, against a baseline of their own, and commits and pushes the vault. It never mirrors the memory folder or renders the Dashboard. A sync problem shows as a fixed sentence ("open a personal session"); the details go to stderr.
- `session-end` digests the session from the scope's own transcripts folder, and only sessions in the scope's projects. The summarizer runs on the personal login.
- `ticket-gate` is off; `git-guard` stays on.

**The account decides.** Claude Code runs a repo's project hooks beside the account's user hooks, so a work session opened in the vault itself also runs the vault's own unscoped `session-start` and `stop`. Every hook therefore checks which account it runs under: the scope whose `config_dir` matches `CLAUDE_CONFIG_DIR` (or holds the session transcript). In a scope's account an unscoped hook, or one for another scope, does nothing; `--scope` can narrow the personal account to a scope, never widen a scope's account. A `CLAUDE_CONFIG_DIR` that is neither `~/.claude` nor any scope's runs no unscoped hook either, and `stop` never mirrors the memory folder into any config folder but the personal one. `erudition doctor --scope <name>` warns about unscoped hooks in the vault's own `.claude/settings.json`.

**What it protects against, and what it doesn't.** A scope stops accidental exposure: personal notes reaching a work account through a tool result, a hook's injected context, a status line or a linked skill. The scope's settings also deny Claude Code's own Read and Edit tools on the vault folder. It does not stop a shell command that reads the files directly, or someone with admin rights on the machine. For that, use a separate OS user. `tests/test_canary.py` plants marker strings in every personal place and checks that no tool, hook or command in scope mode ever prints one.

**Onboarding** a new employer or client takes one command in the vault and one bootstrap per machine:

```console
$ erudition scope add Acme
$ erudition bootstrap --scope acme
```

`scope add` appends the `[scopes.acme]` block above to the manifest (comments and all else unchanged), creates `01-Projects/Acme/Acme.md` from the Project template and an `00-Inbox/Acme/` folder. `bootstrap --scope` fills the scope's config folder: its `CLAUDE.md` from the template (placeholders `{scope}`, `{Scope}`, `{notes}`, `{shared}`, `{projects}`, `{vault}`), the scope's skills linked from the vault, the scope's settings and hooks, and the MCP server with `ERUDITION_SCOPE`. Then log in once with `CLAUDE_CONFIG_DIR=~/.claude-acme/.claude claude` and `/login`, and point your client at that folder (in T3 Code: a provider with driver Claude and that `CLAUDE_CONFIG_DIR`).

**Checking** what a scope can see, without printing any note's contents:

```console
$ erudition scope show acme
Scope acme
Notes (read-write):
  01-Projects/Acme (1 notes)
  00-Inbox/Acme (0 notes)
Shared (read-only):
  Memory/writing.md (1 notes)
  Templates (2 notes)
Projects: Acme
$ erudition doctor --scope acme
```

**Offboarding:** take the record with you, then archive the notes and remove the account's config folder:

```console
$ erudition scope export acme --out ~/acme-export
```

`scope export` copies the scope's notes folders and writes its Log lines and a README into a folder outside the vault. Then move `01-Projects/Acme` to the archive, drop the `[scopes.acme]` block and delete `~/.claude-acme`.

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

The frontmatter gets `sessions` (when given) and `updated: <today>`. A vault with a note interface can make both `sessions` and the provenance tag mandatory; see [save_memory requirements](#save_memory-requirements).

If your agent also keeps its own local memory folder (Claude Code does), `sync_memory()` mirrors everything under the vault's memory folder out to it, so writing a memory once in the vault doesn't also require a manual second write elsewhere. Configure the destination via `local_memory_dir` (see Configuration below). `sync_memory()` errors clearly if it isn't set, rather than silently doing nothing.

## Write safety: a permanent design choice, not a limitation

Erudition's own writers (every MCP write tool, the Log and pending-line writers, the digest) take one per-vault lock file, `.erudition/log.lock`, from reading a note through writing it, so two Erudition sessions on one machine never lose each other's update. A writer that can't get the lock within 10 seconds writes nothing and says so. Anything else that edits the vault, a human in Obsidian or obsidian-git, doesn't take that lock: if it writes the same note within moments of an Erudition write, the later write silently wins. No merge, no conflict marker, no error.

This is deliberate, not an oversight. Closing that gap for every editor would mean row-level locking, which means becoming a database. That trades away the one thing that makes a markdown vault worth using over a SQLite-backed alternative: you can open, read, and edit every memory in any plain-text editor, no tooling required. Instead, Erudition offers durability without locking: an optional `auto_commit` setting that git-commits every write with a distinct, identifiable message (`erudition: write <path>`). It doesn't prevent a collision, but it means a collision is always recoverable via `git log` / `git diff` instead of silently gone.

If you run more than one agent session against the same vault at the same time, that's exactly the scenario this boundary is about. Treat "one writer at a time" as a real constraint, the same way you would with any file two processes might edit concurrently.

Separately from durability, `write_note`, `append_to_note`, and `save_memory` all accept `dry_run=True`: nothing gets written, and you get back a preview instead, either the full content for a brand-new note, or a unified diff against what's already there for an overwrite. Useful for checking what a change would actually do before committing to it, especially with `overwrite=True`.

## Hooks

Claude-Code-specific and optional: a companion to the MCP server, not a change to it. If you don't use Claude Code, skip this section.

Two problems this solves: remembering to read a "where we left off" note at the start of every session, and remembering to call `sync_memory()` after making changes. Claude Code's own hook system (separate from MCP) covers both: `SessionStart` injects context when a session begins, and `Stop` runs after every turn. The hooks are subcommands of the `erudition` command, so the same settings work on every OS. Add this to `~/.claude/settings.json` (or let `erudition bootstrap` merge it in, see below):

```json
{
  "hooks": {
    "SessionStart": [
      { "matcher": "*", "hooks": [{ "type": "command", "command": "erudition hook session-start" }] }
    ],
    "Stop": [
      { "hooks": [{ "type": "command", "command": "erudition hook stop" }] }
    ],
    "SessionEnd": [
      { "hooks": [{ "type": "command", "command": "erudition hook session-end" }] }
    ],
    "PreToolUse": [
      { "matcher": "Bash", "hooks": [{ "type": "command", "command": "erudition hook git-guard" }] },
      { "matcher": "Edit|Write|NotebookEdit", "hooks": [{ "type": "command", "command": "erudition hook ticket-gate" }] }
    ]
  }
}
```

- `session-start` injects the note at `session_start_note` (default `Memory/CURRENT.md`) as session context, and warns when the installed Erudition differs from the version the vault pins. With a [note interface](#note-interface), it first renders `CURRENT.md`, `Dashboard.md` and `Installed.md`, and injects the fresh `CURRENT.md` instead.
- `stop` mirrors the vault's memory folder into the `memory` folder next to the session transcript, which is where Claude Code reads memory from. With a note interface, it also lints the vault (showing only findings that are new in files that changed) and re-renders `Dashboard.md` when a note changed.
- `session-end` starts the [transcript digest](#transcript-digest) for the session that just ended, in the background, when the vault turns it on. It belongs in the user-level settings, since work happens in every repo; it reads the vault from the user-level config, not the project folder.
- `git-guard` blocks git commands that destroy work: force pushes (`--force`, `-f`, `--force-with-lease`, `+refspec`), remote branch deletes, `--mirror` and `--prune` pushes, hard resets, `clean -f`, forced branch deletes, and `checkout .` / `restore .`. A plain push only fast-forwards, so it goes through. Global options such as `git -C <path>` don't hide a command.
- `ticket-gate` holds code edits in a project until its version plan (`specs/vN/plan.md`) says `status: building`.

Hooks find the vault from the project folder, so a vault opened as a Claude Code project needs no environment variables. When the manifest turns on `[git_sync]`, `session-start` also pulls the vault and `stop` commits and pushes it (both skip while conflict markers exist). Hooks never block a session: a problem goes to stderr and the session carries on.

## Machine manifest

A vault can carry `System/machines.toml`, which describes the Claude Code setup it expects on every machine that uses it. Every part is optional; a vault without one gets defaults and nothing enabled.

```toml
erudition_version = "0.4.0"        # the version hooks and doctor expect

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

[git_sync]
enabled = false                     # pull at session start, commit and push at Stop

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

The host key is the machine's hostname up to its first dot, lowercased; set `ERUDITION_HOST` to override it. A vault-relative path other than `System/machines.toml` goes in `manifest_path` in the config file.

## Bootstrap and doctor

`erudition bootstrap` turns a fresh clone of a vault into a working setup on the current machine:

```bash
cd path/to/my-vault
erudition bootstrap --dry-run   # show the plan, change nothing
erudition bootstrap
erudition doctor
```

Bootstrap checks the commands under `[checks.commands]` and adds a `[hosts.<this machine>]` section if there isn't one, asking for each value the other hosts define (with another host's value as an example). On a machine that already has a section, it asks only for the values the settings fragment needs and the section lacks, and writes them in. It points `~/.config/erudition/erudition.toml` at the vault and registers the MCP server. When `[bootstrap]` asks for them, it also:
- writes `~/.claude/CLAUDE.md` as an import of the vault's copy
- links each vault skill folder into `~/.claude/skills/` (a junction on Windows, a symlink elsewhere)
- merges the settings fragment into `~/.claude/settings.json` (placeholders: `{vault_path}`, `{home}`, `{vault_rule}`, and any key of the host's section; objects merge, lists union). `{vault_rule}` is the vault in Claude Code's permission-rule form, e.g. `Read({vault_rule}/**)`: `//d/Notes/vault` on Windows, `//Users/me/vault` on macOS, `//home/me/vault` on Linux. A host can still set its own.

Every file it replaces is backed up first, and running it again on a set-up machine changes nothing. It never installs system packages; it prints where to get them. `--yes` never prompts; `--home <dir>` sets up a different home folder.

`erudition doctor` checks the same things without changing anything and prints one line per check: `✅` fine, `⚠️` works but has drifted, `❌ <problem> → <fix>`. It exits 1 if anything is `❌`. Run it after bootstrap, after pulling manifest changes, or whenever a session behaves oddly.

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
paths = ["Inbox/", "Templates/"]    # never linted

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

### `erudition lint`

```bash
erudition lint                  # the whole vault
erudition lint Notes/ a.md      # report on these paths only
```

Reports, never fixes. One line per finding, `level path: rule message`; exits 1 when there is an error.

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

The Stop hook runs the same checks when anything changed, keeps the result in `.erudition/lint.json`, and only speaks up about findings that are new in files that changed.

### Rendered views

Three files are rendered, never edited by hand (each is overwritten on the next render), so the vault only tracks what people write:

- **`CURRENT.md`**, at session start: open threads, projects in progress (blocked first), areas, the last 7 days of Log lines, and a lint count. If a render fails, the last one is injected with a warning.
- **`Dashboard.md`**, at session start and at Stop when a note changed: one row per project and area (status, next step, open and recently done objectives, milestones, blocker, last activity), plus each project repo's most-changed files over 30 days. A project with `repo:` pointing at a `/ticket`-style repo takes its open count and next step from that repo's `specs/board.md`.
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

- **Commits** in allowlisted repos by this machine's git user become one line per project per day, written straight into `## Log` and updated as the day goes on: `- [[Project]] 4 commits → latest: Add export button (auto:git) ^git-20261205-project`.
- **Sessions** in allowlisted repos become one draft line each, summarised by a headless `claude -p` call, written to the Daily's `## Log (pending)` section: `- [[Project]] Fixed the login redirect → tests pass (auto:session@win) ^6a889e0fe621`. Drafts wait for review with `list_pending` / `resolve_pending` (or `erudition pending`); approving moves a line into `## Log`, discarding deletes it for good.

Turn it on in the manifest:

```toml
[automation]
enabled = true
deny_terms = ["ClientCo"]          # words a written line may never contain (client names)
# summarizer = "claude -p --model haiku --no-session-persistence"   (default)
# transcripts_dir = "~/.claude/projects"                            (default; a host section may override)
# backfill_days = 2                (first run looks this far back)
# quiet_minutes = 15               (the backfill skips transcripts this fresh: probably still open)

[automation.projects]              # allowlist: folder under projects_root = project note
"my-app" = "MyApp"
"api-server" = "API"
```

The note interface must allow the sources (`[log] sources = [..., "auto:session@*", "auto:git"]`) and can list `"Log (pending)"` in the daily type's `optional_sections`. Each host section needs `projects_root`.

**When it runs:** the `session-end` hook digests the session that just ended, then runs the backfill; the vault's `session-start` runs the backfill too and adds a line when drafts are waiting or yesterday's Log is empty. The backfill covers every transcript changed since the last run, which catches sessions whose terminal was killed before `SessionEnd` fired. Everything runs detached, logging to `.erudition/digest.log`. By hand:

```
erudition digest --backfill [--dry-run] [--json]
erudition digest --session <id> [--transcript <path>]
erudition pending [list [DAYS] | approve (--all | ID...) | discard (--all | ID...)]
```

**Safety:**

- *Allowlist:* a session or repo not listed under `[automation.projects]` is dropped. Sessions run inside the vault are always dropped.
- *Redaction, twice:* the session record is redacted before the summariser sees it (API keys and tokens, private keys, JWTs, bearer tokens, credentials in URLs, `*_KEY=` / `*_TOKEN=` / `password:` style assignments, email addresses, phone numbers, and `deny_terms`), and the summariser's reply is scanned again; a reply that still matches is not written.
- *Drafts first:* a session line is never written into `## Log` without review.
- *Stop check:* with git sync on, `stop` refuses to commit a Daily note whose newly added automated lines match a redaction rule, and says which file and rule (never the matched text).
- *No recursion:* the summariser runs with every tool disallowed, `ERU_AUTOMATION=1` (the session hooks `session-start`, `stop` and `session-end`, and the digest itself, do nothing under it; the `git-guard` and `ticket-gate` guards stay on), and no saved session. The background digest is handed the vault its hook resolved, and Erudition's per-machine folder `.erudition/` carries its own `.gitignore`, so its state is never committed.
- *State* (`.erudition/digest-state.json`) is per machine and untracked: which sessions were drafted, approved or discarded, and when the last run was.

## Configuration

| Setting | Env var | `erudition.toml` key | Default |
|---|---|---|---|
| Vault path | `ERUDITION_VAULT_PATH` | `vault_path` | *(required, one or the other)* |
| Auto-commit on write | `ERUDITION_AUTO_COMMIT` | `auto_commit` | `false` |
| Memory taxonomy | — | `[taxonomy.*]` | the four types above |
| Memory folder | `ERUDITION_MEMORY_FOLDER` | `memory_folder` | `Memory` |
| Local memory mirror (for `sync_memory`) | `ERUDITION_LOCAL_MEMORY_DIR` | `local_memory_dir` | unset |
| Session-start note (for the optional hook) | `ERUDITION_SESSION_START_NOTE` | `session_start_note` | `Memory/CURRENT.md` |
| Config file location | `ERUDITION_CONFIG` | — | `./erudition.toml` if present, else `~/.config/erudition/erudition.toml` |
| Machine manifest | — | `manifest_path` | `System/machines.toml` |
| Host key | `ERUDITION_HOST` | — | short hostname, lowercased |
| [Scope](#scopes) | `ERUDITION_SCOPE` | — | unset (personal mode, the whole vault) |

An env var always wins over the config file for the setting it covers. Hooks also take the vault from the Claude Code project folder, after `ERUDITION_VAULT_PATH` and before the config file. Full example with every option: [`erudition.example.toml`](./erudition.example.toml).

## Development

```bash
uv run pytest          # uv installs the dev group by default
# or, with pip 25.1+:
pip install -e . --group dev
pytest
```

## Status

Early stage. Config-driven vault path, generalized taxonomy, the write-safety toggle (including dry-run previews), the taxonomy-aware memory tools (`save_memory`, `sync_memory`, `list_memory_types`, `append_to_note`, `str_replace_in_note`), a rebuildable FTS5 search index, and a real, repo-tracked test suite are all done. Since 0.3.0, a vault's machine manifest drives portable hooks, `erudition bootstrap`, and `erudition doctor` on Windows, macOS, and Linux; 0.4.0 added the note interface, lint and rendered views; 0.5.0 added the optional transcript digest; 0.6.0 adds [scopes](#scopes), so one vault serves a personal account and scoped work or client accounts. Live on PyPI as `erudition-mcp` since 2026-08-10. Expect breaking changes before a 1.0 release.

## License

MIT. See [LICENSE](./LICENSE).
