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

Open, for ticket 01: which output key counts; a truncated item read by `itemId` in the `messages` view; Windows for 3, 7, 8 and 9.
