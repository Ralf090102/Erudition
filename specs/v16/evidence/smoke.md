# v16 smoke run (2026-12-18, Mac, work account, erudition-mcp 0.17.0 from PyPI)

The PyPI wheel (`uv run --no-project --with erudition-mcp==0.17.0`), real transcripts, real `/context` (T5), the real work account's settings.

1. **Setup items and Messages against `/context`.** `Messages` here is `/context`'s Messages, i.e. the page's Messages plus Vault notes.
   - Long idle thread `bd34ae91…` (72 MB): `context tokens 148200 Messages 115700 steps 115663 -0.03%`
   - This build thread (live, ~338k): `context tokens 338100 Messages 305000 steps 304475 -0.17%`
   - Setup parts with items: `MCP tools` 4 servers, `Memory files` 2, `Skills` 47, the same rows `/context` prints.
2. **The SessionStart hook's text** is an item: `hook items: [('SessionStart', 1912), ('Stop', 55)]` on the long thread, `('SessionStart', 869)` on this one. Repeats there: `Erudition-Decisions.md` and `Erudition.md`, 2 each.
3. **Work page against personal page:** the work side is covered by the canary's planted markers (0 on the work page, 5 of 5 on the personal page) and by 04's run on a real work thread; a work thread refused to attempt personal reads, so the live side-by-side with real personal notes is on the user's checklist.
4. **Turning a server off on the real work account:** `contextsettings.set_server(tuncarp, "claude_ai_Meetings", "off")` wrote `mcp__claude_ai_Meetings` to `~/.claude-work/.claude/settings.json`; a new session's `/context` had 0 `claude_ai_Meetings` rows, and this running thread lost the Meetings tools at its next turn (A1's "from each thread's next turn"). `undo` → the file byte-equal to the copy taken before; a new session had 10 rows again, and this thread got the tools back.
5. **Compact now:** 08's real run on a throwaway T3 thread (`compact_boundary` manual, the remembered word kept).

Release: PR #124 (16 checks) and #125 (19 checks; the macOS 3.15 job needed two reruns for a runner), Release run 50269707019 "releasing 0.17.0" green, tag `v0.17.0` on `299a7e5`, `uv tool run --from erudition-mcp==0.17.0 erudition --version` in a clean home → `erudition 0.17.0`.
