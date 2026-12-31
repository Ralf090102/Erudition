# Claude Code's own memory, looked up on 2026-12-31

**Answer: found nothing from 2026-12-07 to today that replaces a part of Erudition.** Claude Code
keeps typed memory in plain markdown on one machine. The one memory of Claude Code that was found to
reach a second machine is that of Claude Code Projects, which is kept for cloud sessions of one
claude.ai user and was announced on 2026-09-17, before the last look. Next look due: 2027-03-31.

## Check 1: what Anthropic's own pages say

Every link below was read on 2026-12-31. Only Anthropic's pages were used (code.claude.com,
claude.com, support.claude.com, platform.claude.com, anthropic.com, the Claude Code repository on
GitHub). "Not found" means: not on the pages linked in this file. It doesn't mean that there is no
such thing. No request named a person, a project or an address of ours. Nothing was run, so nothing
here is checked against Claude Code's behavior.

### Auto memory (Claude Code on your machine)

- Claude writes its own notes of four types, `user`, `feedback`, `project` and `reference`, named
  in each file's frontmatter ([memory](https://code.claude.com/docs/en/memory)). Those are the
  names of Erudition's default types.
- They are plain markdown: an index `MEMORY.md` and one file for each memory, under
  `~/.claude/projects/<project>/memory/`, one folder for each git repository, shared by its
  worktrees. The first 200 lines or 25 KB of the index load as a session starts; the other files are
  read when needed. A person can edit and delete them
  ([memory](https://code.claude.com/docs/en/memory)). Session files are plain text on disk
  ([the `.claude` folder](https://code.claude.com/docs/en/claude-directory)), so another program on
  the machine can read them.
- The folder can be moved with `autoMemoryDirectory`, an absolute path or one from `~/`
  ([settings reference](https://code.claude.com/docs/en/settings-reference)).
- It leaves the machine: not found. The memory page describes no sync. A person could point
  `autoMemoryDirectory` at a folder that they sync themselves; no page read here offers that as a
  way to share memory.

### Instructions and other memory in files

- `CLAUDE.md` and rules are written by people. A project's file is shared through git, a user's
  stays on the machine; a rule can be bound to paths, and a file can import others
  ([memory](https://code.claude.com/docs/en/memory)).
- A subagent can keep memory of its own, per user (`~/.claude/agent-memory/`), per project
  (`.claude/agent-memory/`, which can be committed) or local
  ([subagents](https://code.claude.com/docs/en/sub-agents)). The `project` scope moves by git, for
  that one subagent's notes.
- A cloud session starts from a fresh clone; your `~/.claude/CLAUDE.md`, user skills and local MCP
  servers don't come along ([cloud environments](https://code.claude.com/docs/en/cloud-environments)).

### Claude Code Projects: project memory (public beta)

- Cloud sessions of a project share notes "stored as files", with an index `MEMORY.md` that each
  cloud thread reads as it starts. They are read and deleted in Project settings
  ([projects](https://code.claude.com/docs/en/claude-projects)).
- "Project memory is separate from the auto memory of your local sessions." A thread that runs on
  your own computer through Remote Control starts without the project's memory files
  ([projects](https://code.claude.com/docs/en/claude-projects)).
- "A project belongs to one user." Its repositories must be on github.com
  ([projects](https://code.claude.com/docs/en/claude-projects)). Claude in your other projects can
  read a project that you open to them, in some cases its memory too (same page).
- Another program reads it: not found. No export of the memory files is on the projects page. The
  article on [moving an account](https://support.claude.com/en/articles/9267400-move-your-personal-claude-account-to-a-team-or-enterprise-organization)
  says that most projects move with their memory, and doesn't say whether a data download holds it.
- Announced on 2026-09-17 ([changelog entry](https://claude.com/changelog/claude-code-projects-redesigned-beta),
  [article](https://claude.com/resources/articles/projects-redesigned)); new projects are private to
  who made them ([help article](https://support.claude.com/en/articles/18672918-turn-on-the-new-version-of-projects-for-your-team-or-enterprise-organization)).

### Memory outside Claude Code

- claude.ai chat and Cowork in the cloud share one memory of the account; "Cowork sessions that run
  locally" don't use it ([help article](https://support.claude.com/en/articles/11817273-use-claude-s-chat-search-and-memory-to-build-on-previous-context)).
  It syncs across a person's signed-in devices ([download page](https://claude.com/download)) and
  can be exported as a `.zip` of markdown files
  ([help article](https://support.claude.com/en/articles/12123587-import-and-export-your-memory-from-claude)).
  That Claude Code reads or writes it: not found on these pages. The moving article lists "Claude
  Code's memory" apart, under what doesn't move from a personal account
  ([moving an account](https://support.claude.com/en/articles/9267400-move-your-personal-claude-account-to-a-team-or-enterprise-organization)).
- Claude Tag (Claude in Slack) keeps memory for each channel on Anthropic's side
  ([memory](https://claude.com/docs/claude-tag/users/memory),
  [data](https://claude.com/docs/claude-tag/concepts/data-lifecycle)).
- The API has a memory tool whose files the calling program stores
  ([memory tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool)) and
  memory stores for Managed Agents ([memory](https://platform.claude.com/docs/en/managed-agents/memory)).
  Both are for programs that call the API.
- Skills and plugins of a claude.ai account reach Claude Code
  ([skills](https://code.claude.com/docs/en/skills)). They aren't memory.

### What changed in Claude Code since the last look

The last look was on 2026-12-07 at 2.1.337. The newest version today is 2.1.358 (2026-12-24). Dates
are from the [changelog page](https://code.claude.com/docs/en/changelog), the entries from
[CHANGELOG.md](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md), read from 2.1.337
(2026-12-04) on. None of the entries on memory says that it moves between machines or accounts.

| Version | Date | On memory |
| --- | --- | --- |
| 2.1.339 | 12-07 | Windows: worktrees share auto memory in VS Code |
| 2.1.345 | 12-10 | auto memory may act again on a remembered go-ahead |
| 2.1.347 | 12-14 | no longer overwrites memories that it hadn't read; breaking: with `CLAUDE_CONFIG_DIR` set, `~/.claude` instructions stop loading |
| 2.1.348 | 12-15 | `MEMORY.md` is no longer presented as instructions to follow exactly |
| 2.1.352 | 12-17 | fixes to purge, and to saving with auto memory off |
| 2.1.353 | 12-18 | fixes to purge and to a subagent's memory folder |
| 2.1.354 | 12-21 | a warning when `MEMORY.md` is over its load limit; `/doctor prompt-audit` checks saved memories |

Announcements since 2026-12-07: looked through [claude.com/changelog](https://claude.com/changelog),
[also shipped 12-07](https://claude.com/changelog/also-shipped-december-7-2026),
[also shipped 12-14](https://claude.com/changelog/also-shipped-december-14-2026) and
[anthropic.com/news](https://www.anthropic.com/news). Found nothing about Claude Code's memory
moving between machines or accounts.

### Against each part of Erudition

What Erudition's parts are: [README](../../../README.md) and [WHY](../../../WHY.md).

- **Typed notes in a plain folder:** auto memory does this for Claude's own notes, with the same
  four type names, one folder for each repository; types of your own, required fields and a vault of
  other notes beside them were not found ([memory](https://code.claude.com/docs/en/memory)).
- **Moving between machines by git:** not found for auto memory; a project's `CLAUDE.md` and a
  subagent's `project` memory go with the repository
  ([subagents](https://code.claude.com/docs/en/sub-agents)), and Projects' memory reaches cloud
  sessions without git ([projects](https://code.claude.com/docs/en/claude-projects)).
- **Between accounts and programs:** not found; local memory is plain markdown that another program
  on the machine can read ([memory](https://code.claude.com/docs/en/memory)), and no page read here
  shares it between two accounts.
- **Several accounts with their own rights:** not found; a project belongs to one user
  ([projects](https://code.claude.com/docs/en/claude-projects)), and a second config folder gives a
  second memory, not rights on one ([memory](https://code.claude.com/docs/en/memory)).
- **Search:** not found for auto memory, which loads its index and opens files as needed
  ([memory](https://code.claude.com/docs/en/memory)); claude.ai searches past chats
  ([help article](https://support.claude.com/en/articles/11817273-use-claude-s-chat-search-and-memory-to-build-on-previous-context)).
- **Hooks that load what a project declares:** `CLAUDE.md`, imports and rules bound to paths load by
  folder and file ([memory](https://code.claude.com/docs/en/memory)), and hooks of your own can add
  context ([hooks](https://code.claude.com/docs/en/hooks)), which is what Erudition uses; loading
  files that a project note names for words in a prompt was not found as a feature of its own.

### Recommendation

Change nothing. Set 2026-12-31 as the day of the look in the project's note, next due 2027-03-31.
What to watch then: whether Projects' memory reaches local sessions, can be exported, or can be
shared between users, since each of those would touch a part of Erudition.
