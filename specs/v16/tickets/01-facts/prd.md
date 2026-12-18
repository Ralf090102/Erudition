# 01 facts

Measure what the rest of v16 builds on, against real Claude Code and real T3 Code, before any product code. Throwaway threads on the work account, in a throwaway repo under the projects root; anything temporary is removed after. Results go to `specs/v16/evidence/facts.md`, numbered, each with the command, the Claude Code and T3 Code versions, and the output that shows it.

## Behaviour

1. **`/context` tables.** On three real sessions (a fresh one, one with MCP servers and skills, this kind of long thread), record the exact headings, column names and number spellings (`~120`, `1.1k`, `1m`) of every table after the category table, and whether deferred MCP tools appear in `### MCP Tools`. Record what a session with no MCP server, no memory file or no skill prints (table absent, or empty).
2. **Steps.** On a real long thread since its latest compaction: for each main-line assistant record, the `usage` total; the difference to the previous one; the records in between (tool results by tool, user text, `isMeta` and attachment records, hook output) and their characters. Report how well characters / 4 predicts each step's growth (median and worst ratio), and whether the sum of steps since the compaction matches `/context`'s Messages within 2 %. Name the records that carry the SessionStart `additionalContext`, images and subagent results.
3. **Settings that take effect.** In the throwaway repo's `.claude/settings.local.json`, one at a time: `disabledMcpServers: ["<server>"]`; `enabledMcpServers`; a bare `permissions.deny` `mcp__<server>`; `skillOverrides: {"<skill>": "off"}` and `"name-only"`. For each, run `/context` (T5's command) on (a) a thread already running in T3 Code, after its next turn, (b) the same thread resumed, (c) a new thread. Record whether the server's tools or the skill left the tables and the Tokens line. Record whether `alwaysLoad: false` can be set from any settings file or only in a server's own config.
4. **Compacting from outside.** On a throwaway T3 thread that has had a few turns: send `/compact keep only the file list` as a message through T3 Code (`t3_thread_send`), while idle and once while a turn is running. Record whether the original transcript gets a `compact_boundary`, whether the thread keeps working, and what T3 shows. Do not run `claude -p --resume <id> "/compact"` against a running thread; on a stopped throwaway session only, record what it does to the original transcript.
5. **Required items.** List what `bootstrap` and `doctor` require of a session for each scope (servers, skills, hooks), from `erudition/bootstrap.py` and `erudition/doctor.py`, as the protected list 06 uses.

## Non-goals

Product code. A provider other than Claude Code.

## Files

**May touch:** `specs/v16/evidence/` (new files), the throwaway repo, scratch folders.
**Must not touch:** `erudition/`, `tests/`, the user's real repos' settings, the vault.
