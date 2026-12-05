"""`erudition hook git-guard`: a PreToolUse hook (matcher `Bash`) that blocks
destructive git commands before Claude Code runs them.

It reads each git invocation in the command (global options such as
`-C <path>` and `-c key=val` are skipped, so `git -C repo …` is judged like
`git …`) and blocks:

- `push` that can lose remote history: `--force`, `-f`, `--force-with-lease`,
  `--force-if-includes`, `--mirror`, `--prune`, `--delete`/`-d`, a `+refspec`
  or a `:branch` deletion. A plain push only fast-forwards, so it goes through.
- `reset --hard`, `clean -f…`, `branch -D`, `checkout .`, `restore .`.

Quotes are ignored and every `git` word is checked, so `sh -c "git push -f"`
is caught; the cost is that a commit message quoting a blocked command is
blocked too (write such text with a file tool instead). Started as a port of
mattpocock/skills' git-guardrails-claude-code script, which blocks every push.
"""

from __future__ import annotations

import re

BLOCK = 2
ALLOW = 0

# Global options that take the next word as their value.
_GLOBAL_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env"}
_PUSH_FLAGS = {"-f", "--force", "--mirror", "--prune", "--delete", "-d"}
_SEGMENT_SPLIT = re.compile(r"[;&|\n]+")
_STRIP = re.compile(r"[\"'`()$]")


def check(hook_input: dict) -> tuple[int, str]:
    """(exit code, stderr message) for one PreToolUse call."""
    tool_input = hook_input.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or not command:
        return ALLOW, ""
    reason = dangerous(command)
    if reason:
        return BLOCK, (
            f"BLOCKED: '{command}' matches dangerous pattern '{reason}'. "
            "The user has prevented you from doing this."
        )
    return ALLOW, ""


def dangerous(command: str) -> str | None:
    """The blocked pattern the command matches, e.g. "git push --force", else None."""
    for segment in _SEGMENT_SPLIT.split(_STRIP.sub(" ", command)):
        words = segment.split()
        for i, word in enumerate(words):
            if _is_git(word):
                reason = _judge(words[i + 1 :])
                if reason:
                    return reason
    return None


def _is_git(word: str) -> bool:
    name = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name in ("git", "git.exe")


def _judge(args: list[str]) -> str | None:
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in _GLOBAL_WITH_VALUE else 1
    if i >= len(args):
        return None
    sub, rest = args[i], args[i + 1 :]

    if sub == "push":
        for arg in rest:
            if arg in _PUSH_FLAGS or arg.startswith("--force") or arg.startswith("--delete"):
                return f"git push {arg}"
            if re.fullmatch(r"-[A-Za-z]{2,}", arg) and set(arg[1:]) & {"f", "d"}:
                return f"git push {arg}"
            if arg.startswith("+") or (arg.startswith(":") and len(arg) > 1):
                return f"git push {arg}"
    elif sub == "reset" and "--hard" in rest:
        return "git reset --hard"
    elif sub == "clean":
        for arg in rest:
            if arg == "--force" or re.fullmatch(r"-[A-Za-z]*f[A-Za-z]*", arg):
                return f"git clean {arg}"
    elif sub == "branch":
        for arg in rest:
            if re.fullmatch(r"-[A-Za-z]*D[A-Za-z]*", arg):
                return "git branch -D"
            if arg == "--delete" and ("--force" in rest or "-f" in rest):
                return "git branch --delete --force"
    elif sub in ("checkout", "restore") and "." in rest:
        return f"git {sub} ."
    return None
