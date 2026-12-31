# 12 shorter-claude-md: eval

## Checks

1. **Claude-runs.** `wc -w`: the root's file at most 3,000 words, each of the four others at most 1,500. The new test fails with one word more.
2. **Claude-runs.** Real sessions in a worktree of the branch, started without any other word about it: one that reads a file in `tests/` and one that reads one in `erudition/ui_static/` can say a rule that stands only in that folder's file, and a third that reads neither can't. The same with a subagent.
3. **Claude-runs.** The ledger has as many rows as the old file has paragraphs (counted by a script), and each place that it names exists and holds the rule's key words.
4. **Claude-runs.** A fresh reader gets ten questions made from the old file before the change ("may I rerun a red job?", "how do I add a route?", …), and answers them from the new files alone. All ten agree with the old file; a wrong one means a rule was lost.
5. **Claude-runs.** The built wheel and the page's server hold no `CLAUDE.md`.
6. **Claude-runs.** `Tests` on the pull request is green; a later one that changes `tests/CLAUDE.md` alone runs only the texts.

## Done when

All six are written down, and the objective in the project's note is ticked with the two numbers.
