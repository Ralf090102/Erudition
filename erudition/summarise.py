"""Compress one redacted session record into a Log line's `what → outcome`.

The summariser is a headless Claude Code call (`claude -p`, by default on
Haiku with no session saved), so it uses the login the machine already has
and needs no API key. It runs with every tool disallowed, `ERU_AUTOMATION=1`
(so the vault's own hooks skip it) and one fixed temp folder as its cwd (outside
any allowlisted repo). It only ever sees text the caller already redacted;
its reply is scanned again, and a reply that trips a rule is refused.

The default summarizer runs in safe mode with no tools (`--safe-mode
--tools=`): user, project and plugin customizations (CLAUDE.md, skills, MCP
servers, hooks, plugins) don't load; admin-managed policy settings, the hooks
of managed plugins and permissions still apply. `PROMPT` and those flags are
what a private eval of the summariser measured; change either only from a
new measurement.

When the call fails in any way, a deterministic line stands in: the
session's title, else its first prompt.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from typing import Iterable

from erudition import programs
from erudition.logline import neutralise
from erudition.redact import redact, scan

TIMEOUT_SECONDS = 60
WHAT_LIMIT = 90
OUTCOME_LIMIT = 60
FALLBACK_LIMIT = 80
WORK_DIR_NAME = "erudition-summarise"
_DISALLOWED = ["Bash", "PowerShell", "Edit", "Write", "Read", "Glob", "Grep", "WebFetch", "WebSearch", "NotebookEdit", "Agent"]

PROMPT = """You turn a record of one coding session into one line for a work log.

Reply with exactly one JSON object and nothing else:
{{"what": "...", "outcome": "..."}}

Rules:
- "what": what was done, past tense, one main clause, at most {what} characters, starting with a verb ("Added", "Fixed", "Planned").
- "outcome": the result in one or two short phrases, at most {outcome} characters, or "" when there is none. Text past either limit is cut off.
- Plain text only: no markdown, no backticks, no links, no quotes from files.
- Never include names of people or companies, credentials, email addresses, or anything marked [REDACTED].
- Describe features and decisions. Never write a file name (like name.md) or an internal code or id; say what the item is.

Main work:
- "what" names the session's main piece of work across the whole session, often not the last prompt. If there were several pieces, name the largest one or two.
- Sessions often end with a handoff, a side question or a small add-on: name the work before it first. A handoff is the main work only when it was the whole session.
- Work another thread or an earlier session did, which this session only checked or recorded, is not this session's work.

Only what was done:
- A user prompt or slash command is a request, not evidence. Report work as done only when the commits, the changed files or the agent's replies show it.
- Work handed off, still running, interrupted, or only planned is reported as exactly that ("Planned", "Started", "Handed off").
- Don't overstate or guess delivery: "shipped", "released", "merged", "pushed" or "local" only when the record shows it; otherwise "committed".

Leave out housekeeping:
- Housekeeping is the session's bookkeeping about itself: wrapping up the session, logging to the daily log, updating notes about the session, catching up on context.
- Never put it in "what" or "outcome" unless it was the whole session. When the final reply is a wrap-up, describe the work before it.

The outcome:
- What now works, was found or was decided. Never restate "what"; never bookkeeping ("nothing committed", "left uncommitted", "findings recorded").
- Keep the record's key reference (short sha, PR number, version, test count), never a bare "Committed" or "Five PRs". Counts only as the record shows them.

Project: {project}

Session record:
{record}
"""


@dataclass(frozen=True)
class Summary:
    """`by` is "llm" or "fallback"; `reason` says why the fallback was used."""

    what: str
    outcome: str
    by: str
    reason: str = ""


@dataclass(frozen=True)
class SummaryRefused:
    rules: list[str]


def cut(text: str, limit: int) -> str:
    """`text` (already one line, as `neutralise` leaves it), at most `limit`
    characters, cut at a word with `…`."""
    if len(text) <= limit:
        return text
    head = text[: limit - 1]
    if " " in head:
        head = head.rsplit(" ", 1)[0]
    return head.rstrip(" ,;:-") + "…"


def parse_summarizer(text: str) -> list[str]:
    """Split an `[automation] summarizer` string into words the way the
    summariser runs it. Raises ValueError when it doesn't parse or is empty."""
    argv = shlex.split(text, posix=sys.platform != "win32")
    if sys.platform == "win32":
        argv = [a.strip('"') for a in argv]
    if not argv or not argv[0]:
        raise ValueError("empty summarizer")
    return argv


def is_claude(exe: str) -> bool:
    """True when the executable is Claude Code's `claude` (any folder, any
    extension), which gets the text output and disallowed-tools flags."""
    return os.path.basename(exe).lower().split(".")[0] == "claude"


def _command(summarizer: str) -> list[str] | None:
    try:
        argv = parse_summarizer(summarizer)
    except ValueError:
        return None
    exe = programs.find(argv[0])
    if exe is None:
        return None
    argv[0] = exe
    if is_claude(exe):
        argv += ["--output-format", "text", "--disallowedTools", *_DISALLOWED]
    return argv


def work_dir() -> str:
    """The summariser's one fixed working folder, created if missing."""
    # platform: Claude Code makes a ~/.claude/projects folder per new cwd, so the cwd stays fixed.
    cwd = os.path.join(tempfile.gettempdir(), WORK_DIR_NAME)
    os.makedirs(cwd, exist_ok=True)
    return cwd


def _parse_reply(stdout: str) -> tuple[str, str] | None:
    match = re.search(r"\{[\s\S]*?\}", stdout)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return None
    if not isinstance(data.get("what"), str):
        return None
    outcome: str = data["outcome"] if isinstance(data.get("outcome"), str) else ""
    return data["what"], outcome


def fallback(title: str, first_prompt: str, reason: str, deny_terms: Iterable[str] = ()) -> Summary:
    base = title.strip() or first_prompt.strip() or "Worked in this project"
    text = neutralise(redact(base, deny_terms).text)
    return Summary(cut(text, FALLBACK_LIMIT), "", "fallback", reason)


def summarise(
    record_text: str,
    project: str,
    summarizer: str,
    title: str = "",
    first_prompt: str = "",
    deny_terms: Iterable[str] = (),
    timeout: float = TIMEOUT_SECONDS,
) -> Summary | SummaryRefused:
    """`record_text` must already be redacted."""
    argv = _command(summarizer)
    if argv is None:
        return fallback(title, first_prompt, "summarizer not found", deny_terms)
    prompt = PROMPT.format(what=WHAT_LIMIT, outcome=OUTCOME_LIMIT, project=project, record=record_text)
    env = {**os.environ, "ERU_AUTOMATION": "1"}
    cwd = work_dir()
    try:
        result = run(argv, prompt, timeout, cwd, env)
    except subprocess.TimeoutExpired:
        return fallback(title, first_prompt, "summarizer timed out", deny_terms)
    except OSError as exc:
        return fallback(title, first_prompt, f"summarizer failed to start ({exc.__class__.__name__})", deny_terms)
    if result.returncode != 0:
        return fallback(title, first_prompt, f"summarizer exited {result.returncode}", deny_terms)
    parsed = _parse_reply(result.stdout)
    if parsed is None:
        return fallback(title, first_prompt, "summarizer reply unreadable", deny_terms)
    what, outcome = (neutralise(x) for x in parsed)
    if not what:
        return fallback(title, first_prompt, "summarizer reply empty", deny_terms)
    hits = scan(f"{what}\n{outcome}", deny_terms)
    if hits:
        return SummaryRefused(hits)
    return Summary(cut(what, WHAT_LIMIT), cut(outcome, OUTCOME_LIMIT), "llm")


def run(
    argv: list[str], prompt: str, timeout: float, cwd: str | None, env: dict, grace: float = 0
) -> subprocess.CompletedProcess:
    """Run a command with `prompt` on its stdin; on timeout kill it with every process it started,
    then raise TimeoutExpired. With `grace` they are first asked to end and
    get that many seconds to clean up (not on Windows, which can only kill).
    Killing only the top process (cmd.exe, when
    `claude` is an npm .cmd shim) leaves node running, and a child that keeps
    the output pipe open would stall the wait until it exits on its own."""
    windows = sys.platform == "win32"
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=cwd,
        env=env,
        creationflags=flags,  # platform: CREATE_NO_WINDOW, so no console window opens even without a parent console
        start_new_session=not windows,  # platform: a POSIX process group, killed as one by _kill_tree
    )
    try:
        stdout, stderr = proc.communicate(prompt, timeout=timeout)
    except subprocess.TimeoutExpired:
        if grace and _ended_by_asking(proc, grace):
            raise
        _kill_tree(proc)
        try:
            proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        raise
    return subprocess.CompletedProcess(argv, proc.returncode, stdout, stderr)


_run = run


def _ended_by_asking(proc: subprocess.Popen, grace: float) -> bool:
    if sys.platform == "win32":
        return False
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.communicate(timeout=grace)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return True


def _kill_tree(proc: subprocess.Popen) -> None:
    try:
        if sys.platform == "win32":
            subprocess.run(
                [programs.require("taskkill", programs.of_windows()), "/F", "/T", "/PID", str(proc.pid)],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=15,
                check=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.kill()
    except OSError:
        pass
