"""`erudition hook git-guard`: a PreToolUse hook (matcher `Bash`) that blocks
destructive git commands before Claude Code runs them.

A port of mattpocock/skills' git-guardrails-claude-code bash script, so it runs
on any OS without Git Bash, jq, or node. Same patterns, same order, same
message. It matches the whole command text, so a heredoc whose content merely
mentions a blocked phrase is blocked too; that's the original's behavior, kept
on purpose (write such content with a file tool instead).
"""

from __future__ import annotations

import re

DANGEROUS_PATTERNS = (
    "git push",
    "git reset --hard",
    "git clean -fd",
    "git clean -f",
    "git branch -D",
    r"git checkout \.",
    r"git restore \.",
    "push --force",
    "reset --hard",
)

BLOCK = 2
ALLOW = 0


def check(hook_input: dict) -> tuple[int, str]:
    """(exit code, stderr message) for one PreToolUse call."""
    tool_input = hook_input.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or not command:
        return ALLOW, ""
    for pattern in DANGEROUS_PATTERNS:
        if re.search(pattern, command):
            return BLOCK, (
                f"BLOCKED: '{command}' matches dangerous pattern '{pattern}'. "
                "The user has prevented you from doing this."
            )
    return ALLOW, ""
