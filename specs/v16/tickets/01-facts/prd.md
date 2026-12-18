# 01 facts

Measure what the rest of v16 builds on, against real Claude Code and real T3 Code, before any product code. Throwaway threads on the work account, in a throwaway repo under the projects root; anything temporary is removed after. Results go to `specs/v16/evidence/facts.md`, numbered, each with the command, the Claude Code and T3 Code versions, and the output that shows it.

## Behaviour

1. **`/context` tables.** On three real sessions (a fresh one, one with MCP servers and skills, this kind of long thread), record the exact headings, column names and number spellings (`~120`, `1.1k`, `1m`) of every table after the category table, and whether deferred MCP tools appear in `### MCP Tools`. Record what a session with no MCP server, no memory file or no skill prints (table absent, or empty).
2. **Steps.** On a real long thread since its latest compaction: for each main-line assistant record, the `usage` total; the difference to the previous one; the records in between (tool results by tool, user text, `isMeta` and attachment records, hook output) and their characters. Report how well characters / 4 predicts each step's growth (median and worst ratio), and whether the sum of steps since the compaction matches `/context`'s Messages within 2 %. Name the records that carry the SessionStart `additionalContext`, images and subagent results.
3. **Settings that take effect.** In a throwaway `CLAUDE_CONFIG_DIR` (a copy of the work account's, never the real one), its user-level `settings.json`, one at a time: `disabledMcpServers: ["<server>"]`; `enabledMcpServers`; a bare `permissions.deny` `mcp__<server>`; `skillOverrides: {"<skill>": "off"}` and `"name-only"`. For each, run `/context` (T5's command) on (a) a thread already running in T3 Code, after its next turn, (b) the same thread resumed, (c) a new thread. Record whether the server's tools or the skill left the tables and the Tokens line. Record whether `alwaysLoad: false` can be set from any settings file or only in a server's own config.
4. **Compacting from outside.** On a throwaway T3 thread that has had a few turns: send `/compact keep only the file list` as a message through T3 Code (`t3_thread_send`), while idle and once while a turn is running. Record whether the original transcript gets a `compact_boundary`, whether the thread keeps working, and what T3 shows. All threads used here are throwaway ones started for this ticket. Do not run `claude -p --resume <id> "/compact"` against a running thread; on a stopped throwaway session only, record what it does to the original transcript.
5. **Required items.** Name the functions in `erudition/bootstrap.py` and `erudition/doctor.py` that say what a scope's sessions require (servers, skills, hooks), so 06 derives its protected list from them at run time; list today's result.
6. **Names.** For each server and skill, how `/context` spells it (Server column, Skill and Source columns, `plugin:skill`) against how the settings keys spell it (`disabledMcpServers` entries, `skillOverrides` keys, `mcp__<server>` deny entries). 02 carries the settings spelling as each item's `key`.
7. **Records.** Whether one answer is several assistant records sharing a `message.id` and one `usage` (parallel tool calls); whether the SessionStart hook's text comes again after a compaction; how a skill run as a slash command shows in the transcript.

## Non-goals

Product code. A provider other than Claude Code.

## Files

**May touch:** `specs/v16/evidence/` (new files), `specs/v16/plan.md` (Amendments only), later tickets' `prd.md`/`eval.md` (only to replace "per 01" with a fact number), the throwaway repo, scratch folders.
**Must not touch:** `erudition/`, `tests/`, the user's real repos' settings, the vault.
