# Facts checked while planning (2026-12-17, Mac)

Claude Code 2.1.351; T3 Code source at `984fa449` (public repo), the installed app for live calls.

1. **T3 Code's browser tabs share a login.** Sample vault (`tests/ui_world.py`) in a temp home. An agent opened the login link with `preview_open`; a second tab on the same address, opened without a link, was logged in too. A tab with the `incognito` profile got "This link has been used or has expired."
2. **A page the person opens in a thread is listed to that thread's agent** by `preview_status` (address and title), and `preview_snapshot` accepts any tab of the thread.
3. **A `PostToolUse` hook can rewrite an MCP tool's answer.** A toy MCP server returned two records; a hook dropped one. With the hook the model printed `APPLE-11`; without it, `APPLE-11` and `BANANA-22`. The hook returned both `updatedMCPToolOutput` and `updatedToolOutput`; which one counts wasn't separated. `tool_response` arrives as a list of `{"type": "text", "text": "<JSON>"}` blocks.
4. **`t3_thread_read` names the account and the project:** `thread.providerInstanceId`, `thread.projectId`. Every item has a `type`: `user_message` and `assistant_message` are the conversation; `command_execution`, `dynamic_tool` and others are tool calls and output. `sourceThreadId` differs from the thread's id for items inherited from another thread.
5. **`t3_thread_search` returns `matches[]`** of `threadId, projectId, title, link, source (title|user|assistant), snippet, messageCreatedAt`: messages only, no tool output, no account.
6. **`t3_thread_wait` can return `output`,** what a run submitted against a schema. No account and no project in its answer.
7. **T3 Code's `settings.json`** holds `providerInstances.<id>.config.homePath`, the account's Claude config folder; an instance without it uses the default folder.
8. **A thread's own shell** has `T3CODE_THREAD_ID` and `T3CODE_CLI_PATH`. `t3 thread show <id> --json` answers in 0.25 s with the thread's `projectId`. The `t3` command has no project list. `t3_project_read` gives a project's folder.
9. **Deny rules take effect in a running session,** and refuse a file that doesn't exist as "in a directory that is denied by your permission settings".
10. **The work account's deny rules before the stopgap:** the vault and one repo. Nothing on `~/.claude/projects` or T3 Code's data folder.

## Ticket 01 (2026-12-17, Mac)

A toy MCP server named `t3-code`, one hook per mode, `claude -p --model haiku` each time. `APPLE-11` is the open record, `BANANA-22` the closed one.

| Hook | Model saw | Session transcript |
|---|---|---|
| none | both | both |
| `updatedMCPToolOutput` | APPLE-11 | APPLE-11 only |
| `updatedToolOutput` | APPLE-11 | APPLE-11 only |
| both keys | APPLE-11 | APPLE-11 only |
| a plain string as the new answer | that string | neither |
| exits 1 | **both** | both |
| prints invalid JSON | **both** | both |
| runs past its timeout | **both** | both |
| any, with a 2 MB answer | "saved to a file" | the file holds **both** |

11. **Either key works,** with a string or the original shape.
12. **A hook that fails lets the raw answer through,** so the filter catches everything itself and must be fast.
13. **An oversized answer is saved raw before the hook runs.** The hook gets only the text `Error: result (N characters) exceeds maximum allowed tokens. Output has been saved to <path>…`. So that text is not a harmless error: the filter has to clean the named file.
14. **The transcript keeps the rewritten answer,** so the digest never reads the raw one.
15. **`tool_response` comes in two shapes:** a JSON string when the tool declares structured output (T3 Code's tools do, read from this thread's transcript), a list of text blocks otherwise (fact 3).
16. **`t3_thread_read` with an `itemId` returns a tool's output even in the `messages` view,** with its `type`, and with `recentRuns` empty.
17. `t3 thread show --json --messages 0` gives `thread` only, no `recentRuns`. An unknown id: exit 1 and a sentence, no JSON.
18. **A hook's environment** holds `T3CODE_THREAD_ID` and `T3CODE_CLI_PATH`.
19. **T3 Code's folders** (names only): `~/.t3/userdata/` holds the databases, `logs/` (with `provider/` and `terminals/`), `attachments/`, `browser-artifacts/`, `secrets/`; worktrees are in `~/.t3/worktrees/`, not under `userdata/`. `T3CODE_HOME` moves `~/.t3`.
20. **Claude's config folder:** conversation text is in `projects/` and `history.jsonl`, and by its docs in `file-history/`, `plans/`, `tasks/`, `todos/`, `paste-cache/`, `image-cache/` and `debug/`. `sessions/` holds keys of running processes, no text.
21. **An isolated test session that keeps its login:** `claude -p "<prompt>" --setting-sources "" --strict-mcp-config --mcp-config <file> --settings <file>`. The prompt goes before `--allowedTools`, which takes several values.

Windows: repeated in 09.
