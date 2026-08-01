# Erudition

Portable, typed, git-friendly memory for AI agents.

Claude Code's built-in memory is local-only and opaque. It lives inside Claude Code itself, isn't portable across machines, and isn't something you can casually read, diff, or edit by hand. Erudition is an [MCP](https://modelcontextprotocol.io) server that gives an agent read/write access to a memory store that's none of those things: a plain folder of markdown files, organized around a real taxonomy instead of a junk drawer, editable in whatever notes app you already use, and portable across every machine you own via git.

## What it is

- **An MCP server.** Works with Claude Code, Claude Desktop, or any other MCP-compatible client, exposing four tools: `read_note`, `list_notes`, `search_notes`, `write_note`.
- **A markdown vault, not a database.** Every memory is a `.md` file with YAML frontmatter, in a folder you fully control. No proprietary format, no service to run, no account to create. Obsidian is a good viewer/editor for it, but Erudition doesn't require Obsidian. Any plain-text editor works.
- **A taxonomy, not a junk drawer.** Memories are typed (`user` / `feedback` / `project` / `reference` by default), so an agent (and you) can tell "a fact about how I like to work" apart from "a fact about this specific project" at a glance.

## What it isn't

- Not a hosted product. It runs locally, wherever your agent runs.
- Not a "chat with your notes" RAG plugin. Erudition is about agent *memory* (what an agent should remember across sessions), not general document search.
- Not a replacement for Claude Code (or Claude Code's own memory). It's a layer on top, and it's designed to stay small rather than grow into a competing agent runtime.

## Quickstart

### 1. Install

```bash
git clone https://github.com/Ralf090102/Erudition.git
cd Erudition
pip install -e .
```

This installs the `erudition` command (the PyPI distribution is named `erudition-mcp`; the import path and CLI command stay `erudition`).

### 2. Point it at a vault

Erudition needs to know which folder is your vault:

```bash
export ERUDITION_VAULT_PATH="/path/to/my-notes"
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
        "ERUDITION_VAULT_PATH": "/path/to/my-notes"
      }
    }
  }
}
```

Restart your client. You should see `read_note`, `list_notes`, `search_notes`, and `write_note` available as tools.

## The taxonomy

Erudition's default memory types, and what each is for:

| Type | What goes here |
|---|---|
| `user` | Who the person is: their role, goals, expertise. Lets an agent tailor how it explains things. |
| `feedback` | Corrections and confirmed approaches, like "don't do X, we tried it and it broke Y" or "yes, that approach was right." Stops an agent from repeating a mistake or re-litigating a settled call. |
| `project` | Ongoing context about *why* (decisions, deadlines, stakeholders) that isn't visible in the code or git history alone. |
| `reference` | Pointers to where information actually lives, e.g. "bugs are tracked in Linear project X," not a copy of the bugs themselves. |

This is a starting point, not a fixed schema. Define your own types under `[taxonomy.*]` in `erudition.toml` if your vault needs a different shape. See `erudition.example.toml`.

## Write safety: a permanent design choice, not a limitation

Erudition assumes **one active writer at a time.** Flat markdown files have no locking, so if a human and an agent (or two agent sessions) write to the same note within moments of each other, the later write silently wins. No merge, no conflict marker, no error.

This is deliberate, not an oversight. Closing that gap completely would mean row-level locking, which means becoming a database. That trades away the one thing that makes a markdown vault worth using over a SQLite-backed alternative: you can open, read, and edit every memory in any plain-text editor, no tooling required. Instead, Erudition offers durability without locking: an optional `auto_commit` setting that git-commits every write with a distinct, identifiable message (`erudition: write <path>`). It doesn't prevent a collision, but it means a collision is always recoverable via `git log` / `git diff` instead of silently gone.

If you run more than one agent session against the same vault at the same time, that's exactly the scenario this boundary is about. Treat "one writer at a time" as a real constraint, the same way you would with any file two processes might edit concurrently.

## Configuration

| Setting | Env var | `erudition.toml` key | Default |
|---|---|---|---|
| Vault path | `ERUDITION_VAULT_PATH` | `vault_path` | *(required, one or the other)* |
| Auto-commit on write | `ERUDITION_AUTO_COMMIT` | `auto_commit` | `false` |
| Memory taxonomy | — | `[taxonomy.*]` | the four types above |
| Config file location | `ERUDITION_CONFIG` | — | `./erudition.toml` if present |

An env var always wins over the config file for the setting it covers. Full example with every option: [`erudition.example.toml`](./erudition.example.toml).

## Status

Early stage. Config-driven vault path, generalized taxonomy, and the write-safety toggle are done; this README and PyPI packaging are the current milestone. Taxonomy-aware tools (`save_memory`, `sync_memory`), better search, and test coverage are still ahead. Expect breaking changes before a 1.0 release.

## License

MIT. See [LICENSE](./LICENSE).
